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
            # of audio (and as many speaker embeddings). A bigger step is faster on CPU, but
            # with 2.5 s two speakers were merged into one (see config.DIARIZATION_STEP_SEC).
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


# ---------------- word-level path (subtitles from Whisper word timestamps) ----------------

def label_turns(turns: list[tuple[float, float, str]]) -> list[tuple[float, float, int]]:
    """PyAnnote labels -> 1/2 by order of appearance (same mapping as build_segments)."""
    turns = sorted(turns, key=lambda t: t[0])
    label_map: dict[str, int] = {}
    for _, _, label in turns:
        if label not in label_map:
            label_map[label] = min(len(label_map) + 1, config.MAX_SPEAKERS)
    return [(s, e, label_map[label]) for s, e, label in turns]


def speech_windows(turns: list[tuple[float, float, str]], audio_duration: float,
                   audio: np.ndarray | None = None, sample_rate: int = 16000) -> list[Segment]:
    """Audio to transcribe: all speech regardless of speaker, so a word is never cut at a
    speaker change. Turns closer than SPEECH_GAP_SEC are joined; long windows are split at
    the quietest point. Nothing is dropped for being short."""
    spans = sorted((s, e) for s, e, _ in turns) or [(0.0, audio_duration)]
    merged: list[list[float]] = []
    for s, e in spans:
        if merged and s - merged[-1][1] <= config.SPEECH_GAP_SEC:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    windows: list[Segment] = []
    for s, e in merged:
        windows.extend(_split_long(Segment(s, min(e, audio_duration), 0), audio, sample_rate))
    return [w for w in windows if w.duration > 0]


def _credit(turns: list[tuple[float, float, int]], lo: float, hi: float) -> dict[int, float]:
    """Seconds of [lo, hi] per speaker. Where two turns overlap and one lies inside the other,
    the inner one (an interjection) gets the time; otherwise both get it."""
    points = sorted({lo, hi} | {x for s, e, _ in turns for x in (s, e) if lo < x < hi})
    credit: dict[int, float] = {}
    for a, b in zip(points, points[1:]):
        mid = (a + b) / 2
        cover = [t for t in turns if t[0] <= mid < t[1]]
        inner = [t for t in cover
                 if any(o is not t and o[0] <= t[0] and t[1] <= o[1] for o in cover)]
        for _, _, spk in inner or cover:
            credit[spk] = credit.get(spk, 0.0) + b - a
    return credit


def phrases(words) -> list[list[int]]:
    """Indices of words grouped into phrases: a phrase ends at . ? ! or a pause."""
    groups: list[list[int]] = []
    for i, w in enumerate(words):
        if groups:
            prev = words[groups[-1][-1]]
            if prev.text.rstrip()[-1:] in ".?!…" or w.start - prev.end > config.PHRASE_GAP_SEC:
                groups.append([i])
                continue
            groups[-1].append(i)
        else:
            groups.append([i])
    return groups


def _word_speaker(labelled, word) -> int | None:
    """PyAnnote's speaker for one word (inner turn wins in an overlap); None if no turn there."""
    credit = _credit(labelled, word.start, max(word.end, word.start + 0.05))
    return max(credit, key=lambda k: (credit[k], -k)) if credit else None


def assign_speakers(words, turns: list[tuple[float, float, str]]) -> list[int]:
    """Speaker (1/2) for every word (objects with .start, .end, .text), from the raw PyAnnote
    turns. PyAnnote boundaries are only accurate to a few tenths of a second, so first every
    phrase gets the speaker that covers most of it (no turn there -> nearest one). Then a run of
    words inside the phrase that PyAnnote gives to the other speaker is split off when it is
    long enough (SPEAKER_SPLIT_MIN_SEC and SPEAKER_SPLIT_MIN_WORDS); short bits stay."""
    labelled = label_turns(turns)
    if not labelled:
        return [1] * len(words)
    speakers = [1] * len(words)
    for group in phrases(words):
        lo, hi = words[group[0]].start, words[group[-1]].end
        if hi - lo < 0.1:
            mid = (lo + hi) / 2
            lo, hi = mid - 0.05, mid + 0.05
        credit = _credit(labelled, lo, hi)
        if credit:
            spk = max(credit, key=lambda k: (credit[k], -k))
        else:
            mid = (lo + hi) / 2
            spk = min(labelled, key=lambda t: max(t[0] - mid, mid - t[1], 0.0))[2]
        own = [_word_speaker(labelled, words[i]) for i in group]
        k = 0
        while k < len(group):
            if own[k] is None or own[k] == spk:
                speakers[group[k]] = spk
                k += 1
                continue
            other, end = own[k], k
            while end < len(group) and own[end] == other:
                end += 1
            run = group[k:end]
            long_enough = (len(run) >= config.SPEAKER_SPLIT_MIN_WORDS and
                           words[run[-1]].end - words[run[0]].start >= config.SPEAKER_SPLIT_MIN_SEC)
            for i in run:
                speakers[i] = other if long_enough else spk
            k = end
    return speakers
