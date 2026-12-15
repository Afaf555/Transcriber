import re

import jiwer

from . import config


def normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _wer(reference: str, hypothesis: str) -> float:
    ref, hyp = normalize(reference), normalize(hypothesis)
    if not ref and not hyp:
        return 0.0
    if not ref or not hyp:
        return 1.0
    return min(1.0, jiwer.wer(ref, hyp))


def choose_model(results: dict[str, dict], audio_duration: float,
                 llm_quality: dict[str, float] | None = None) -> tuple[str, list[dict]]:
    full = {name: " ".join(r["texts"]) for name, r in results.items()}
    names = list(results)
    rtf = {n: results[n]["seconds"] / max(audio_duration, 1e-6) for n in names}

    stats = []
    for n in names:
        others = [o for o in names if o != n]
        wers = [(_wer(full[o], full[n]) + _wer(full[n], full[o])) / 2 for o in others]
        agreement = 1.0 - sum(wers) / len(wers) if wers else 1.0
        speed = 1.0 / (1.0 + rtf[n])
        quality = llm_quality[n] if llm_quality else agreement
        score = config.QUALITY_WEIGHT * quality + config.SPEED_WEIGHT * speed
        stats.append({
            "model": n,
            "seconds": round(results[n]["seconds"], 2),
            "rtf": round(rtf[n], 3),
            "agreement": round(agreement, 3),
            "llmScore": round(llm_quality[n], 3) if llm_quality else None,
            "quality": round(quality, 3),
            "speedScore": round(speed, 3),
            "score": round(score, 3),
            "text": full[n],
        })

    stats.sort(key=lambda s: s["score"], reverse=True)
    return stats[0]["model"], stats
