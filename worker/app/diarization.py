import threading
from dataclasses import dataclass

import numpy as np

from . import config

_pipeline = None
_lock = threading.Lock()


@dataclass
class Segment:
    start: float
    end: float
    speaker: int

    @property
    def duration(self) -> float:
        return self.end - self.start


def _get_pipeline():
    global _pipeline
    with _lock:
        if _pipeline is None:
            from pyannote.audio import Pipeline
            if not config.HF_TOKEN:
                raise RuntimeError("HF_TOKEN is not set (needed for pyannote)")
            _pipeline = Pipeline.from_pretrained(config.DIARIZATION_MODEL,
                                                 use_auth_token=config.HF_TOKEN)
            # default batch sizes are tiny; bigger batches are much faster on CPU
            _pipeline.segmentation_batch_size = 32
            _pipeline.embedding_batch_size = 32
            # PyAnnote slides a 10 s window with a 1 s step -> ~10 passes over every second
            # of audio (and as many speaker embeddings). A bigger step is several times faster
            # on CPU and still more than precise enough for subtitles.
            if hasattr(_pipeline, "_segmentation") and hasattr(_pipeline._segmentation, "step"):
                _pipeline._segmentation.step = config.DIARIZATION_STEP_SEC
    return _pipeline


def diarize(audio: np.ndarray, sample_rate: int) -> list[tuple[float, float, str]]:
    import torch
    pipeline = _get_pipeline()
    waveform = torch.from_numpy(audio).unsqueeze(0)
    with _lock:
        result = pipeline({"waveform": waveform, "sample_rate": sample_rate},
                          min_speakers=1, max_speakers=config.MAX_SPEAKERS)
    return [(turn.start, turn.end, label)
            for turn, _, label in result.itertracks(yield_label=True)]


def _quietest_point(audio: np.ndarray | None, sample_rate: int, lo: float, hi: float) -> float:
    """Time in [lo, hi] with the lowest energy (a pause between words). Middle if no audio."""
    if audio is None or hi - lo < 0.1:
        return (lo + hi) / 2
    frame = int(0.05 * sample_rate)  # 50 ms windows
    start, end = int(lo * sample_rate), int(hi * sample_rate)
    window = audio[start:end]
    n = len(window) // frame
    if n == 0:
        return (lo + hi) / 2
    energy = np.sqrt((window[:n * frame].reshape(n, frame) ** 2).mean(axis=1))
    return lo + (int(np.argmin(energy)) + 0.5) * frame / sample_rate


def _resolve_overlaps(segments: list[Segment], audio, sample_rate) -> list[Segment]:
    """PyAnnote marks overlapping speech for both speakers. Transcribing both would
    duplicate the text, so: a segment fully inside another is dropped (short interjection),
    a partial overlap is cut at the quietest point inside the overlapping part."""
    result: list[Segment] = []
    for seg in sorted(segments, key=lambda s: (s.start, -s.end)):
        if result and seg.start < result[-1].end:
            prev = result[-1]
            if seg.end <= prev.end:
                continue
            cut = _quietest_point(audio, sample_rate, seg.start, prev.end)
            prev.end = cut
            seg.start = cut
        result.append(seg)
    return [s for s in result if s.duration > 0]


def _split_long(seg: Segment, audio, sample_rate) -> list[Segment]:
    """Split segments longer than MAX_SEGMENT_SEC at pauses, never in the middle of a word."""
    parts, cur = [], seg.start
    while seg.end - cur > config.MAX_SEGMENT_SEC:
        hi = cur + config.MAX_SEGMENT_SEC
        cut = _quietest_point(audio, sample_rate, hi - 5.0, hi)
        parts.append(Segment(cur, cut, seg.speaker))
        cur = cut
    parts.append(Segment(cur, seg.end, seg.speaker))
    return parts


def build_segments(turns: list[tuple[float, float, str]], audio_duration: float,
                   audio: np.ndarray | None = None, sample_rate: int = 16000) -> list[Segment]:
    """Speaker labels -> 1/2 by order of appearance, merge, resolve overlaps, drop tiny, split long."""
    if not turns:
        turns = [(0.0, audio_duration, "SPEAKER_00")]

    turns = sorted(turns, key=lambda t: t[0])
    label_map: dict[str, int] = {}
    for _, _, label in turns:
        if label not in label_map:
            label_map[label] = min(len(label_map) + 1, config.MAX_SPEAKERS)

    merged: list[Segment] = []
    for start, end, label in turns:
        spk = label_map[label]
        if merged and merged[-1].speaker == spk and start - merged[-1].end <= config.MERGE_GAP_SEC:
            merged[-1].end = max(merged[-1].end, end)
        else:
            merged.append(Segment(start, end, spk))

    merged = _resolve_overlaps(merged, audio, sample_rate)
    merged = [s for s in merged if s.duration >= config.MIN_SEGMENT_SEC]

    result: list[Segment] = []
    for s in merged:
        result.extend(_split_long(s, audio, sample_rate))
    return result
