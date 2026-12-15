import json
import subprocess

import numpy as np

SAMPLE_RATE = 16000


def extract_audio(video_path: str, flac_path: str) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-i", video_path, "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
         "-c:a", "flac", flac_path],
        check=True, capture_output=True,
    )


def load_audio(flac_path: str) -> np.ndarray:
    import soundfile as sf
    audio, sr = sf.read(flac_path, dtype="float32")
    if sr != SAMPLE_RATE:
        raise ValueError(f"Expected {SAMPLE_RATE} Hz, got {sr}")
    return audio


def probe_video(video_path: str) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height:stream_side_data=rotation:format=duration",
         "-of", "json", video_path],
        check=True, capture_output=True, text=True,
    ).stdout
    info = json.loads(out)
    stream = info["streams"][0]
    width, height = stream["width"], stream["height"]
    for sd in stream.get("side_data_list", []):
        if abs(int(sd.get("rotation", 0))) in (90, 270):
            width, height = height, width
    return {"width": width, "height": height, "duration": float(info["format"]["duration"])}
