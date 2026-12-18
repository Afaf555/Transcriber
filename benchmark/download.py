"""Simnuva zvuk (16 kHz mono) i mk-orig CC samo za delot start-end od videos.csv.

Pushta se na Mac: treba yt-dlp i ffmpeg.
    python download.py            # site videa
    python download.py 01 03      # samo navedenite
Zvukot -> audio/{id}.flac, CC -> references/{id}.txt (postoechki CC ne se prepishuva).
"""
import json
import os
import subprocess
import sys
import tempfile

from common import ROOT, clip_duration, read_videos

AUDIO_DIR = os.path.join(ROOT, "audio")
REF_DIR = os.path.join(ROOT, "references")


def cc_words_timed(json3: dict, start: float, end: float) -> list[tuple[float, str]]:
    """(vreme od pochetokot na delot vo s, zbor) za zborovite chie vreme e vo [start, end),
    bez duplikati i bez >>."""
    seen = set()
    words = []
    for event in json3.get("events", []):
        t0 = event.get("tStartMs", 0)
        for seg in event.get("segs", []):
            ms = t0 + seg.get("tOffsetMs", 0)
            text = seg.get("utf8", "").replace(">>", " ").strip()
            if not text or not (start * 1000 <= ms < end * 1000):
                continue
            for i, word in enumerate(text.split()):
                key = (ms, i, word)
                if key in seen:
                    continue
                seen.add(key)
                words.append((ms, i, word))
    words.sort()
    # isti zbor povtoren vednash po sebe vo isto vreme (titlovi shto se lizgaat)
    out = []
    for ms, _, word in words:
        if out and out[-1] == (ms, word):
            continue
        out.append((ms, word))
    return [(round(ms / 1000 - start, 3), w) for ms, w in out]


def cc_words(json3: dict, start: float, end: float) -> list[str]:
    return [w for _, w in cc_words_timed(json3, start, end)]


def fetch_json3(url: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            ["yt-dlp", "--skip-download", "--write-auto-subs", "--sub-langs", "mk-orig",
             "--sub-format", "json3", "-o", os.path.join(tmp, "cc.%(ext)s"), url],
            check=True, capture_output=True)
        files = [f for f in os.listdir(tmp) if f.endswith(".json3")]
        if not files:
            raise RuntimeError(f"Nema mk-orig CC za {url}")
        with open(os.path.join(tmp, files[0]), encoding="utf-8") as f:
            return json.load(f)


def download_cc(video: dict) -> None:
    """references/{id}.txt (tekstot, ne se prepishuva) i references/{id}.words.json
    (vreme na sekoj zbor, samo za prikazot vo transkripti.pdf)."""
    path = os.path.join(REF_DIR, f"{video['id']}.txt")
    timed_path = os.path.join(REF_DIR, f"{video['id']}.words.json")
    if os.path.exists(path) and os.path.exists(timed_path):
        print(f"  CC: {path} postoi, ne se prepishuva")
        return
    timed = cc_words_timed(fetch_json3(video["url"]), video["start"], video["end"])
    words = [w for _, w in timed]
    if not words:
        raise RuntimeError(f"CC za {video['id']} nema zborovi vo {video['start']}-{video['end']}")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            if f.read().split() != words:
                raise RuntimeError(f"CC za {video['id']} na YouTube e razlichen od {path}; "
                                   "vreminjata ne se zachuvuvaat")
        print(f"  CC: {path} postoi, ne se prepishuva")
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write(" ".join(words) + "\n")
        print(f"  CC: {len(words)} zborovi -> {path}")
    with open(timed_path, "w", encoding="utf-8") as f:
        json.dump(timed, f, ensure_ascii=False)


def download_audio(video: dict, out: str | None = None) -> None:
    out = out or os.path.join(AUDIO_DIR, f"{video['id']}.flac")
    if os.path.exists(out):
        print(f"  zvuk: {out} postoi")
        return
    start, end = video["start"], video["end"]
    with tempfile.TemporaryDirectory() as tmp:
        # --force-keyframes-at-cuts: preciznoto sechenje go pravi ffmpeg so prekodiranje
        subprocess.run(
            ["yt-dlp", "-f", "bestaudio", "--download-sections", f"*{start}-{end}",
             "--force-keyframes-at-cuts", "-o", os.path.join(tmp, "a.%(ext)s"), video["url"]],
            check=True, capture_output=True)
        src = os.path.join(tmp, os.listdir(tmp)[0])
        subprocess.run(
            ["ffmpeg", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000",
             "-t", f"{end - start:.3f}", "-c:a", "flac", out],
            check=True, capture_output=True)
    got = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
        check=True, capture_output=True, text=True).stdout)
    print(f"  zvuk: {got:.2f} s (ocekuvano {clip_duration(video):.2f} s) -> {out}")
    if abs(got - clip_duration(video)) > 0.5:
        raise RuntimeError(f"Dolzhinata na zvukot za {video['id']} ne se sovpagja")


def main(ids: list[str]) -> None:
    os.makedirs(AUDIO_DIR, exist_ok=True)
    os.makedirs(REF_DIR, exist_ok=True)
    failed = []
    for video in read_videos():
        if ids and video["id"] not in ids:
            continue
        print(f"{video['id']} {video['url']} {video['start']}-{video['end']}")
        try:
            download_cc(video)
            download_audio(video)
        except Exception as e:  # zapishi i prodolzhi so drugite
            print(f"  GRESHKA: {e}")
            failed.append(video["id"])
    if failed:
        print("Neuspeshni:", ", ".join(failed))
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
