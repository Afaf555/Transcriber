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


def _resolve_overlaps(segments: list[Segment]) -> list[Segment]:
    """PyAnnote marks overlapping speech for both speakers. Transcribing both would
    duplicate the text, so: a segment fully inside another is dropped (short interjection),
    a partial overlap cuts the previous segment where the next speaker starts."""
    result: list[Segment] = []
    for seg in sorted(segments, key=lambda s: (s.start, -s.end)):
        if result and seg.start < result[-1].end:
            prev = result[-1]
            if seg.end <= prev.end:
                continue
            prev.end = seg.start
        result.append(seg)
    return [s for s in result if s.duration > 0]


def build_segments(turns: list[tuple[float, float, str]], audio_duration: float) -> list[Segment]:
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

    merged = _resolve_overlaps(merged)
    merged = [s for s in merged if s.duration >= config.MIN_SEGMENT_SEC]

    result: list[Segment] = []
    for s in merged:
        if s.duration <= config.MAX_SEGMENT_SEC:
            result.append(s)
            continue
        parts = int(np.ceil(s.duration / config.MAX_SEGMENT_SEC))
        step = s.duration / parts
        for i in range(parts):
            result.append(Segment(s.start + i * step, s.start + (i + 1) * step, s.speaker))
    return result
