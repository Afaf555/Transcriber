"""Samo pyannote, so istite podesuvanja kako aplikacijata (diarize + build_segments od worker/app).
Se pushta vo worker kontejnerot:
    docker compose run --rm -v ./benchmark:/benchmark worker \
        python /benchmark/diar_check.py /benchmark/audio /benchmark/diar
Za sekoj .flac vo vleznata papka pishuva {ime}.json vo izleznata (postoechkite se preskoknuvaat).
"""
import glob
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, "/app")

from app import config  # noqa: E402
from app.audio import SAMPLE_RATE, load_audio  # noqa: E402
from app.diarization import build_segments, diarize  # noqa: E402

MIN_SECOND_SPEAKER = 10.0


def summarize(turns, segments, duration):
    raw = defaultdict(float)
    for start, end, label in turns:
        raw[label] += end - start
    built = defaultdict(float)
    for s in segments:
        built[s.speaker] += s.duration
    changes = sum(1 for a, b in zip(segments, segments[1:]) if a.speaker != b.speaker)
    secs = sorted(built.values(), reverse=True)
    ok = len(built) == 2 and secs[1] >= MIN_SECOND_SPEAKER
    return {
        "audio_sec": round(duration, 2),
        "raw_speakers": len(raw),
        "raw_sec": {k: round(v, 1) for k, v in sorted(raw.items())},
        "speakers": len(built),
        "sec": {str(k): round(v, 1) for k, v in sorted(built.items())},
        "changes": changes,
        "covered_sec": round(sum(s.duration for s in segments), 1),
        "ok": ok,
        "raw_turns": [[round(a, 3), round(b, 3), lbl] for a, b, lbl in turns],
        "segments": [[round(s.start, 3), round(s.end, 3), s.speaker] for s in segments],
    }


def main(src, dst):
    os.makedirs(dst, exist_ok=True)
    print(f"MAX_SPEAKERS={config.MAX_SPEAKERS} MIN_SEGMENT_SEC={config.MIN_SEGMENT_SEC} "
          f"MAX_SEGMENT_SEC={config.MAX_SEGMENT_SEC} MERGE_GAP_SEC={config.MERGE_GAP_SEC}")
    for path in sorted(glob.glob(os.path.join(src, "*.flac"))):
        name = os.path.splitext(os.path.basename(path))[0]
        out = os.path.join(dst, f"{name}.json")
        if os.path.exists(out):
            continue
        audio = load_audio(path)
        duration = len(audio) / SAMPLE_RATE
        turns = diarize(audio, SAMPLE_RATE)
        data = {"name": name, **summarize(turns, build_segments(turns, duration), duration)}
        with open(out, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        print(f"{name}: surovo {data['raw_speakers']}, posle {data['speakers']} {data['sec']} "
              f"smeni {data['changes']} ok={data['ok']}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
