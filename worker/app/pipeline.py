import json
import logging
import os
import time
import traceback

import requests

from . import config, llm
from .audio import SAMPLE_RATE, extract_audio, load_audio, probe_video
from .diarization import build_segments, diarize
from .selection import choose_model
from .subtitles import build_events, burn, write_ass
from .transcription import MODELS, transcribe_segments

log = logging.getLogger(__name__)


def report(video_id: int, status: str, progress: int, message: str = "", **extra) -> None:
    payload = {"status": status, "progress": progress, "message": message, **extra}
    try:
        requests.put(f"{config.BACKEND_URL}/api/internal/videos/{video_id}/progress",
                     json=payload, timeout=10)
    except requests.RequestException as e:
        log.warning("Could not report progress for %s: %s", video_id, e)


def process(video_id: int, input_path: str) -> None:
    work_dir = os.path.join(config.DATA_DIR, "work", str(video_id))
    out_dir = os.path.join(config.DATA_DIR, "outputs")
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    flac_path = os.path.join(work_dir, "audio.flac")
    ass_path = os.path.join(work_dir, "subtitles.ass")
    out_path = os.path.join(out_dir, f"{video_id}.mp4")

    try:
        report(video_id, "EXTRACTING_AUDIO", 5, "Вадење аудио (FLAC)")
        info = probe_video(input_path)
        extract_audio(input_path, flac_path)
        audio = load_audio(flac_path)
        duration = len(audio) / SAMPLE_RATE

        report(video_id, "DIARIZING", 10, "Дијаризација (PyAnnote)")
        t0 = time.perf_counter()
        segments = build_segments(diarize(audio, SAMPLE_RATE), duration, audio, SAMPLE_RATE)
        speakers = len({s.speaker for s in segments})
        diar_sec = time.perf_counter() - t0
        log.info("Video %s: %.0f s audio, diarization %.1f s, %d speakers, %d segments",
                 video_id, duration, diar_sec, speakers, len(segments))
        report(video_id, "DIARIZING", 25,
               f"Говорници: {speakers}, сегменти: {len(segments)} (дијаризација {diar_sec:.0f} s)")

        results: dict[str, dict] = {}
        span = 55 / len(MODELS)
        for idx, model in enumerate(MODELS):
            base = 25 + idx * span
            report(video_id, "TRANSCRIBING", int(base), f"Вчитување {model.name}")

            def on_progress(done, total, base=base, name=model.name):
                report(video_id, "TRANSCRIBING", int(base + span * done / total),
                       f"{name}: {done}/{total} сегменти")

            texts, seconds = transcribe_segments(model, audio, segments, on_progress)
            log.info("Video %s: %s %.1f s", video_id, model.name, seconds)
            results[model.name] = {"texts": texts, "seconds": seconds}

        report(video_id, "SELECTING_MODEL", 82,
               "LLM ги оценува транскриптите" if llm.enabled() else "Споредба на моделите")
        llm_quality = llm.judge(results, segments)
        best, stats = choose_model(results, duration, llm_quality)
        texts = llm.correct(results[best]["texts"])

        report(video_id, "RENDERING", 90, f"Лепење титлови ({best})", selectedModel=best)
        events = build_events(segments, texts)
        write_ass(events, info["width"], info["height"], ass_path)
        burn(input_path, ass_path, out_path)

        transcript = [{"start": round(s.start, 2), "end": round(s.end, 2),
                       "speaker": s.speaker, "text": t} for s, t in zip(segments, texts)]
        with open(os.path.join(work_dir, "result.json"), "w", encoding="utf-8") as f:
            json.dump({"selectedModel": best, "models": stats, "transcript": transcript},
                      f, ensure_ascii=False, indent=2)

        report(video_id, "FINISHED", 100, "Готово", selectedModel=best,
               speakerCount=speakers, outputPath=out_path,
               modelStats=json.dumps(stats, ensure_ascii=False),
               transcript=json.dumps(transcript, ensure_ascii=False))
    except Exception as e:
        log.error("Video %s failed:\n%s", video_id, traceback.format_exc())
        report(video_id, "FAILED", 100, f"{type(e).__name__}: {e}"[:1000])
