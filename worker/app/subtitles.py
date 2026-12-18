import math
import subprocess

from . import config

MAX_CHARS_PER_CUE = 42
MAX_CHARS_PER_LINE = 22

SPEAKER_COLOURS = {1: "&H00FFFFFF", 2: "&H0000FFFF"}


def _ts(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _split_cues(text: str) -> list[str]:
    words = text.split()
    if not words:
        return []
    count = math.ceil(len(text) / MAX_CHARS_PER_CUE)
    target = len(text) / count
    cues, current = [], []
    for word in words:
        if current and len(cues) < count - 1 and len(" ".join(current + [word])) > target * 1.1:
            cues.append(" ".join(current))
            current = []
        current.append(word)
    cues.append(" ".join(current))
    return cues


def _wrap(cue: str) -> str:
    if len(cue) <= MAX_CHARS_PER_LINE:
        return cue
    words = cue.split()
    best, best_diff = 1, 10 ** 9
    for i in range(1, len(words)):
        diff = abs(len(" ".join(words[:i])) - len(" ".join(words[i:])))
        if diff < best_diff:
            best, best_diff = i, diff
    return " ".join(words[:best]) + r"\N" + " ".join(words[best:])


def _escape(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def build_events(segments, texts: list[str]) -> list[dict]:
    events = []
    for seg, text in zip(segments, texts):
        cues = _split_cues(text.strip())
        if not cues:
            continue
        total = sum(len(c) for c in cues)
        t = seg.start
        for cue in cues:
            dur = seg.duration * len(cue) / total
            events.append({"start": t, "end": t + dur, "speaker": seg.speaker, "text": cue})
            t += dur
    return events


def _balanced_cues(run: list) -> list[list]:
    """Split one speaker's continuous speech into the fewest subtitles of at most
    MAX_CHARS_PER_CUE characters, with lengths as even as possible (so no single word is left
    alone in a subtitle that only flashes). A word longer than the limit gets its own subtitle."""
    lens = [len(w.text) for w in run]
    n = len(run)

    def length(i, j):  # characters of words i..j-1 joined with spaces
        return sum(lens[i:j]) + (j - i - 1)

    k = max(1, math.ceil(length(0, n) / MAX_CHARS_PER_CUE))
    while True:
        # best[c][j]: smallest possible longest subtitle when words 0..j-1 form c subtitles
        inf = float("inf")
        best = [[inf] * (n + 1) for _ in range(k + 1)]
        cut = [[0] * (n + 1) for _ in range(k + 1)]
        best[0][0] = 0
        for c in range(1, k + 1):
            for j in range(1, n + 1):
                for i in range(c - 1, j):
                    v = max(best[c - 1][i], length(i, j))
                    if v < best[c][j]:
                        best[c][j], cut[c][j] = v, i
        if best[k][n] <= MAX_CHARS_PER_CUE or k >= n:
            break
        k += 1
    bounds, j = [], n
    for c in range(k, 0, -1):
        i = cut[c][j]
        bounds.append((i, j))
        j = i
    return [run[i:j] for i, j in reversed(bounds)]


def build_events_from_words(words) -> list[dict]:
    """Subtitles from timed words (with .speaker). A new subtitle starts when the speaker
    changes or after a pause; longer speech is split evenly. A subtitle is shown from its
    first word until its last word + SUBTITLE_END_PAD_SEC, never into the next subtitle."""
    runs: list[list] = []
    for w in words:
        if runs and w.speaker == runs[-1][-1].speaker and w.start - runs[-1][-1].end <= config.CUE_GAP_SEC:
            runs[-1].append(w)
        else:
            runs.append([w])
    cues = [cue for run in runs for cue in _balanced_cues(run)]

    events = []
    for i, cue in enumerate(cues):
        start = cue[0].start
        end = max(cue[-1].end + config.SUBTITLE_END_PAD_SEC, start + config.MIN_CUE_SEC)
        if i + 1 < len(cues):
            end = min(end, cues[i + 1][0].start)
        events.append({"start": start, "end": max(end, start), "speaker": cue[0].speaker,
                       "text": " ".join(w.text for w in cue)})
    return events


def transcript_lines(events: list[dict], max_gap: float = 1.5) -> list[dict]:
    """Subtitles joined into readable lines: same speaker, short pause."""
    lines: list[dict] = []
    for e in events:
        if lines and lines[-1]["speaker"] == e["speaker"] and e["start"] - lines[-1]["end"] <= max_gap:
            lines[-1]["end"] = e["end"]
            lines[-1]["text"] += " " + e["text"]
        else:
            lines.append(dict(e))
    return [{"start": round(l["start"], 2), "end": round(l["end"], 2),
             "speaker": l["speaker"], "text": l["text"]} for l in lines]


def write_ass(events: list[dict], width: int, height: int, path: str) -> None:
    font_size = round(min(width, height) * 0.075)
    outline = max(2, round(font_size * 0.08))
    margin_v = round(height * 0.2)
    styles = "\n".join(
        f"Style: Speaker{spk},DejaVu Sans,{font_size},{colour},&H000000FF,&H00000000,"
        f"&H80000000,-1,0,0,0,100,100,0,0,1,{outline},1,2,40,40,{margin_v},1"
        for spk, colour in SPEAKER_COLOURS.items()
    )
    dialogue = "\n".join(
        f"Dialogue: 0,{_ts(e['start'])},{_ts(e['end'])},Speaker{e['speaker']},,0,0,0,,"
        f"{_wrap(_escape(e['text']))}"
        for e in events
    )
    content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{styles}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
{dialogue}
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def burn(video_path: str, ass_path: str, out_path: str) -> None:
    escaped = ass_path.replace("\\", "/").replace(":", r"\:")
    subprocess.run(
        ["ffmpeg", "-y", "-i", video_path, "-vf", f"ass='{escaped}'",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-c:a", "copy", "-movflags", "+faststart", out_path],
        check=True, capture_output=True,
    )
