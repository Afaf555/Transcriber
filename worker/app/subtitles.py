import math
import subprocess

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
