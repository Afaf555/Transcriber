"""Gi pushta trite modeli so postojnite funkcii od worker/app. Se pushta vo worker kontejnerot:
    docker compose run --rm -v ./benchmark:/benchmark worker python /benchmark/run_models.py 01

- segmentite gi pravi pyannote (kako aplikacijata), ednash po video -> segmenti/{id}.json;
  site modeli gi koristat istite segmenti
- LLM ne se povikuva
- eden model vo isto vreme; vchituvanjeto i edno zagrevachko pushtanje ne se merat
- tekst -> transkripti/{id}_{model}.txt (eden segment po red), vreme -> vreminja/{id}_{model}.json
"""
import gc
import json
import os
import platform
import sys
import time

sys.path.insert(0, "/app")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import torch  # noqa: E402

from app import config, diarization  # noqa: E402
from app.audio import SAMPLE_RATE, load_audio  # noqa: E402
from app.diarization import build_segments, diarize, Segment  # noqa: E402
from app.transcription import MODELS, transcribe_segments  # noqa: E402
from common import MODEL_NAMES, ROOT, clip_duration, read_videos  # noqa: E402

SEG_DIR = os.path.join(ROOT, "segmenti")
TXT_DIR = os.path.join(ROOT, "transkripti")
TIME_DIR = os.path.join(ROOT, "vreminja")
WARMUP_SEC = 2.0


def get_segments(video: dict, audio) -> list[Segment]:
    path = os.path.join(SEG_DIR, f"{video['id']}.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return [Segment(s["start"], s["end"], s["speaker"]) for s in data["segments"]]
    duration = len(audio) / SAMPLE_RATE
    segments = build_segments(diarize(audio, SAMPLE_RATE), duration)
    covered = sum(s.duration for s in segments)
    data = {
        "id": video["id"],
        "audio_sec": round(duration, 3),
        "covered_sec": round(covered, 3),
        "coverage": round(covered / duration, 4),
        "speakers": len({s.speaker for s in segments}),
        "segments": [{"start": s.start, "end": s.end, "speaker": s.speaker} for s in segments],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"  {video['id']}: {len(segments)} segmenti, pokrieno {data['coverage']:.1%} od zvukot")
    return segments


def unload(model) -> None:
    for attr in ("model", "processor", "feature_extractor", "tokenizer"):
        if hasattr(model, attr):
            delattr(model, attr)
    model._loaded = False
    gc.collect()


def main(ids: list[str]) -> None:
    if config.LLM_MODEL:
        raise SystemExit("LLM_MODEL e postaven; benchmark-ot se pushta so LLM_MODEL=''")
    torch.set_num_threads(config.TORCH_THREADS)  # isto kako app/main.py
    for d in (SEG_DIR, TXT_DIR, TIME_DIR):
        os.makedirs(d, exist_ok=True)

    videos = [v for v in read_videos() if not ids or v["id"] in ids]
    audios, segments = {}, {}
    errors = []  # neuspeshnite videa se zapishuvaat vo greshki.json, a drugite prodolzhuvaat
    print("Segmenti (pyannote):")
    for v in videos:
        try:
            path = os.path.join(ROOT, "audio", f"{v['id']}.flac")
            audios[v["id"]] = load_audio(path)
            segments[v["id"]] = get_segments(v, audios[v["id"]])
            if not segments[v["id"]]:
                raise RuntimeError("pyannote ne nashol segmenti")
        except Exception as e:
            print(f"  {v['id']}: GRESHKA {e}")
            errors.append({"id": v["id"], "chekor": "segmenti", "model": "",
                           "greshka": f"{type(e).__name__}: {e}"})
    videos = [v for v in videos if v["id"] in segments and segments[v["id"]]]
    diarization._pipeline = None  # osloboduvanje memorija pred modelite
    gc.collect()

    first = videos[0]["id"]
    s0 = segments[first][0]
    warmup = audios[first][int(s0.start * SAMPLE_RATE):int((s0.start + WARMUP_SEC) * SAMPLE_RATE)]

    meta = {"torch": torch.__version__, "torch_threads": torch.get_num_threads(),
            "python": platform.python_version(), "cpus_visible": os.cpu_count(),
            "whisper_num_beams": config.WHISPER_NUM_BEAMS,
            "segment_pad_sec": config.SEGMENT_PAD_SEC}

    for model in MODELS:
        assert model.name in MODEL_NAMES, model.name
        print(f"{model.name}: vchituvanje...")
        t = time.perf_counter()
        model.ensure_loaded()
        load_sec = time.perf_counter() - t
        model.transcribe(warmup)  # zagrevanje, ne se meri
        for v in videos:
            try:
                texts, seconds = transcribe_segments(model, audios[v["id"]], segments[v["id"]])
            except Exception as e:
                print(f"  {v['id']}: GRESHKA {e}")
                errors.append({"id": v["id"], "chekor": "transkripcija", "model": model.name,
                               "greshka": f"{type(e).__name__}: {e}"})
                continue
            with open(os.path.join(TXT_DIR, f"{v['id']}_{model.name}.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(texts) + "\n")
            with open(os.path.join(TIME_DIR, f"{v['id']}_{model.name}.json"), "w") as f:
                json.dump({"id": v["id"], "model": model.name, "seconds": seconds,
                           "clip_sec": clip_duration(v), "segments": len(segments[v["id"]]),
                           "load_sec_not_counted": load_sec, **meta}, f, indent=1)
            print(f"  {v['id']}: {seconds:.1f} s za {clip_duration(v)} s zvuk")
        unload(model)
    with open(os.path.join(ROOT, "greshki.json"), "w", encoding="utf-8") as f:
        json.dump(errors, f, ensure_ascii=False, indent=1)
    print(f"Neuspeshni: {len(errors)}")


if __name__ == "__main__":
    main(sys.argv[1:])
