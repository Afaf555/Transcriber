import threading
import time

import numpy as np

from . import config
from .audio import SAMPLE_RATE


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
            return self._transcribe(audio).strip()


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


class MoonshineModel(AsrModel):
    def __init__(self, name: str, repo: str):
        super().__init__()
        self.name = name
        self.repo = repo

    def _load(self):
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
        self.processor = AutoProcessor.from_pretrained(self.repo)
        self.model = AutoModelForSpeechSeq2Seq.from_pretrained(self.repo)
        self.model.eval()

    def _transcribe(self, audio):
        inputs = self.processor(audio, sampling_rate=SAMPLE_RATE, return_tensors="pt")
        seconds = len(audio) / SAMPLE_RATE
        max_tokens = min(192, max(16, int(seconds * 13)))
        ids = self.model.generate(**inputs, max_new_tokens=max_tokens)
        return self.processor.batch_decode(ids, skip_special_tokens=True)[0]


MODELS: list[AsrModel] = [
    WhisperLoraModel(),
    MoonshineModel("moonshine-base-mk", config.MOONSHINE_BASE),
    MoonshineModel("moonshine-tiny-mk", config.MOONSHINE_TINY),
]


def transcribe_segments(model: AsrModel, audio: np.ndarray, segments,
                        on_progress=None) -> tuple[list[str], float]:
    model.ensure_loaded()
    texts = []
    elapsed = 0.0
    for i, seg in enumerate(segments):
        chunk = audio[int(seg.start * SAMPLE_RATE):int(seg.end * SAMPLE_RATE)]
        started = time.perf_counter()
        texts.append(model.transcribe(chunk) if len(chunk) > 0 else "")
        elapsed += time.perf_counter() - started
        if on_progress:
            on_progress(i + 1, len(segments))
    return texts, elapsed
