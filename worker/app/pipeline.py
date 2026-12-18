import json
import logging
import os
import time
import traceback

import requests

from . import config, llm
from .audio import SAMPLE_RATE, extract_audio, load_audio, probe_video
from .diarization import assign_speakers, build_segments, diarize, speech_windows
from .subtitles import build_events, build_events_from_words, burn, transcript_lines, write_ass
from .transcription import get_model, has_word_times, transcribe_segments, transcribe_words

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
        turns = diarize(audio, SAMPLE_RATE)
        diar_sec = time.perf_counter() - t0
        model = get_model()
        word_times = has_word_times(model)
        # Whisper: whole speech regions, words get their speaker afterwards.
        # Models without word times (Moonshine): one audio piece per speaker segment, as before.
        parts = (speech_windows(turns, duration, audio, SAMPLE_RATE) if word_times
                 else build_segments(turns, duration, audio, SAMPLE_RATE))
        log.info("Video %s: %.0f s audio, diarization %.1f s, %d turns, %d parts",
                 video_id, duration, diar_sec, len(turns), len(parts))
        report(video_id, "DIARIZING", 30,
               f"Говорници: {len({t[2] for t in turns}) or 1}, делови: {len(parts)} "
               f"(дијаризација {diar_sec:.0f} s)")

        report(video_id, "TRANSCRIBING", 30, f"Вчитување {model.name}")

        def on_progress(done, total):
            report(video_id, "TRANSCRIBING", int(30 + 55 * done / total),
                   f"{model.name}: {done}/{total} делови")

        debug: dict = {"diarization": [[round(s, 2), round(e, 2), l] for s, e, l in turns]}
        if word_times:
            words, seconds = transcribe_words(model, audio, parts, on_progress)
            for w, spk in zip(words, assign_speakers(words, turns)):
                w.speaker = spk
            events = build_events_from_words(words)
            debug["words"] = [[round(w.start, 2), round(w.end, 2), w.speaker, w.text] for w in words]
        else:
            texts, seconds = transcribe_segments(model, audio, parts, on_progress)
        log.info("Video %s: %s %.1f s", video_id, model.name, seconds)
        best = model.name
        stats = [{"model": best, "seconds": round(seconds, 2),
                  "rtf": round(seconds / max(duration, 1e-6), 3)}]

        if llm.enabled():
            report(video_id, "TRANSCRIBING", 87, "Поправка на правопис (LLM)")
        if word_times:
            # times are fixed by now; the LLM may only touch the text of each subtitle
            for e, text in zip(events, llm.correct([e["text"] for e in events])):
                e["text"] = text
            transcript = transcript_lines(events)
        else:
            texts = llm.correct(texts)
            events = build_events(parts, texts)
            transcript = [{"start": round(s.start, 2), "end": round(s.end, 2),
                           "speaker": s.speaker, "text": t} for s, t in zip(parts, texts)]
        speakers = len({e["speaker"] for e in events}) or 1

        report(video_id, "RENDERING", 90, f"Лепење титлови ({best})", selectedModel=best)
        write_ass(events, info["width"], info["height"], ass_path)
        burn(input_path, ass_path, out_path)

        with open(os.path.join(work_dir, "result.json"), "w", encoding="utf-8") as f:
            json.dump({"selectedModel": best, "models": stats, "transcript": transcript,
                       "subtitles": [{**e, "start": round(e["start"], 2), "end": round(e["end"], 2)}
                                     for e in events], **debug},
                      f, ensure_ascii=False, indent=2)

        report(video_id, "FINISHED", 100, "Готово", selectedModel=best,
               speakerCount=speakers, outputPath=out_path,
               modelStats=json.dumps(stats, ensure_ascii=False),
               transcript=json.dumps(transcript, ensure_ascii=False))
    except Exception as e:
        log.error("Video %s failed:\n%s", video_id, traceback.format_exc())
        report(video_id, "FAILED", 100, f"{type(e).__name__}: {e}"[:1000])
