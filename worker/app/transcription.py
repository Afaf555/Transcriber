import re
import threading
import time

import numpy as np

from . import config
from .audio import SAMPLE_RATE


# Keep only Cyrillic/Latin letters, digits and basic punctuation; drops e.g. Thai 'เฮ'
# or '。' that the models invent on noise
_FOREIGN = re.compile(r"[^0-9A-Za-zÀ-ɏЀ-ӿ\s.,!?;:'\"()%–-]")


def _collapse(words: list[str], n: int) -> list[str]:
    """Keep at most 2 consecutive repeats of any n-word phrase."""
    out, i = [], 0
    while i < len(words):
        chunk = words[i:i + n]
        key = [w.lower().strip(".,!?") for w in chunk]
        reps = 1
        while len(chunk) == n and [w.lower().strip(".,!?") for w in
                                   words[i + reps * n:i + (reps + 1) * n]] == key:
            reps += 1
        if reps > 2:
            out.extend(chunk * 2)
            i += n * reps
        else:
            out.append(words[i])
            i += 1
    return out


def clean_text(text: str) -> str:
    words = _FOREIGN.sub(" ", text).split()
    for n in (3, 2, 1):
        words = _collapse(words, n)
    return re.sub(r"\s+([.,!?;:])", r"\1", " ".join(words)).strip()


class AsrModel:
    name: str = ""

    def __init__(self):
        self._load_lock = threading.Lock()
        self._run_lock = threading.Lock()
        self._loaded = False

    def _load(self):
        raise NotImplementedError

    def _transcribe(self, audio: np.ndarray) -> str:
        raise NotImplementedError

    def ensure_loaded(self):
        with self._load_lock:
            if not self._loaded:
                self._load()
                self._loaded = True

    def transcribe(self, audio: np.ndarray) -> str:
        self.ensure_loaded()
        import torch
        with self._run_lock, torch.inference_mode():
            return clean_text(self._transcribe(audio))


class WhisperLoraModel(AsrModel):
    name = "whisper-large-v3-turbo-mk"

    def _load(self):
        import torch
        from peft import PeftModel
        from transformers import WhisperForConditionalGeneration, WhisperProcessor
        self.processor = WhisperProcessor.from_pretrained(config.WHISPER_BASE)
        base = WhisperForConditionalGeneration.from_pretrained(
            config.WHISPER_BASE, torch_dtype=torch.float32)
        self.model = PeftModel.from_pretrained(base, config.WHISPER_LORA).merge_and_unload()
        self.model.eval()

    def _transcribe(self, audio):
        features = self.processor(audio, sampling_rate=SAMPLE_RATE,
                                  return_tensors="pt").input_features
        ids = self.model.generate(features, language="mk", task="transcribe",
                                  num_beams=config.WHISPER_NUM_BEAMS)
        return self.processor.batch_decode(ids, skip_special_tokens=True)[0]

    def transcribe_batch(self, chunks: list[np.ndarray]) -> list[str]:
        """Whisper pads every input to 30 s, so short segments cost as much as long ones.
        Running several in one generate() call uses the CPU much better than one by one."""
        import torch
        self.ensure_loaded()
        features = self.processor(chunks, sampling_rate=SAMPLE_RATE,
                                  return_tensors="pt").input_features
        with self._run_lock, torch.inference_mode():
            ids = self.model.generate(features, language="mk", task="transcribe",
                                      num_beams=config.WHISPER_NUM_BEAMS)
        return [clean_text(t) for t in self.processor.batch_decode(ids, skip_special_tokens=True)]


class MoonshineModel(AsrModel):
    def __init__(self, name: str, repo: str, base_repo: str):
        super().__init__()
        self.name = name
        self.repo = repo
        # The Vezilka repos have no preprocessor_config.json -> the feature extractor
        # comes from the original UsefulSensors model (same audio front-end)
        self.base_repo = base_repo

    def _load(self):
        from huggingface_hub import hf_hub_download
        from transformers import AutoFeatureExtractor, AutoModelForSpeechSeq2Seq, PreTrainedTokenizerFast
        self.feature_extractor = AutoFeatureExtractor.from_pretrained(self.base_repo)
        # tokenizer_config.json names a Transformers v5 class (TokenizersBackend),
        # so the tokenizer is built directly from tokenizer.json
        self.tokenizer = PreTrainedTokenizerFast(
            tokenizer_file=hf_hub_download(self.repo, "tokenizer.json"))
        self.model = AutoModelForSpeechSeq2Seq.from_pretrained(self.repo)
        self.model.eval()

    def _transcribe(self, audio):
        inputs = self.feature_extractor(audio, sampling_rate=SAMPLE_RATE, return_tensors="pt")
        seconds = len(audio) / SAMPLE_RATE
        # Decoder has 194 positions -> never ask for more than 192 tokens
        max_tokens = min(192, max(16, int(seconds * 13)))
        ids = self.model.generate(**inputs, max_new_tokens=max_tokens)
        return self.tokenizer.batch_decode(ids, skip_special_tokens=True)[0]


MODELS: list[AsrModel] = [
    WhisperLoraModel(),
    MoonshineModel("moonshine-base-mk", config.MOONSHINE_BASE, "UsefulSensors/moonshine-base"),
    MoonshineModel("moonshine-tiny-mk", config.MOONSHINE_TINY, "UsefulSensors/moonshine-tiny"),
]


def _chunks(audio: np.ndarray, segments) -> list[np.ndarray]:
    """Audio per segment, padded only into real gaps (never into the neighbour segment,
    otherwise the same word ends up in both subtitles)."""
    out = []
    for i, seg in enumerate(segments):
        prev_end = segments[i - 1].end if i > 0 else 0.0
        next_start = segments[i + 1].start if i + 1 < len(segments) else seg.end + 1.0
        pad_before = min(config.SEGMENT_PAD_SEC, max(0.0, (seg.start - prev_end) / 2))
        pad_after = min(config.SEGMENT_PAD_SEC, max(0.0, (next_start - seg.end) / 2))
        start = max(0.0, seg.start - pad_before)
        end = seg.end + pad_after
        out.append(audio[int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)])
    return out


def transcribe_segments(model: AsrModel, audio: np.ndarray, segments,
                        on_progress=None) -> tuple[list[str], float]:
    """Returns text per segment and pure inference time in seconds (loading excluded)."""
    model.ensure_loaded()
    chunks = _chunks(audio, segments)
    texts: list[str] = []
    elapsed = 0.0
    step = config.WHISPER_BATCH_SIZE if hasattr(model, "transcribe_batch") else 1
    for i in range(0, len(chunks), step):
        batch = chunks[i:i + step]
        started = time.perf_counter()
        if step > 1:
            texts.extend(model.transcribe_batch(batch))
        else:
            texts.append(model.transcribe(batch[0]) if len(batch[0]) > 0 else "")
        elapsed += time.perf_counter() - started
        if on_progress:
            on_progress(len(texts), len(segments))
    return texts, elapsed
