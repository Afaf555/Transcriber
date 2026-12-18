"""Zaednichki funkcii (samo standardna biblioteka, za da raboti i na Mac i vo kontejnerot)."""
import csv
import os

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
# podatocite; mozhe da se smeni so BENCHMARK_ROOT (npr. za proba vo druga papka)
ROOT = os.environ.get("BENCHMARK_ROOT", CODE_DIR)
VIDEOS_CSV = os.path.join(ROOT, "videos.csv")

MODEL_NAMES = ["whisper-large-v3-turbo-mk", "moonshine-base-mk", "moonshine-tiny-mk"]
CC_NOTE = "CC: avtomatski, neproveren"


def parse_time(value: str) -> float:
    """'10:27.8' ili '1:00:38.6' -> sekundi."""
    seconds = 0.0
    for part in value.strip().split(":"):
        seconds = seconds * 60 + float(part)
    return round(seconds, 1)


def read_videos(path: str = VIDEOS_CSV) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["start"] = parse_time(row["start"])
        row["end"] = parse_time(row["end"])
    return rows


def clip_duration(video: dict) -> float:
    return round(video["end"] - video["start"], 1)
