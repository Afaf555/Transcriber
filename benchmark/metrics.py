"""Normalizacija i merki: WER, CER, S/D/I, RTF i skor."""
import re
import unicodedata

import jiwer

_TAGS = re.compile(r"\[[^\]]*\]|\([^)]*\)")  # [музика], [смеа], (аплауз)


def normalize(text: str) -> str:
    """Isto za CC i za modelite: mali bukvi, bez oznaki [..], bez interpunkcija."""
    text = unicodedata.normalize("NFC", text).lower()
    text = _TAGS.sub(" ", text)
    text = text.replace(">>", " ")
    # sekoj znak shto ne e bukva ili cifra stanuva prazno mesto (i crtichkite)
    text = "".join(ch if ch.isalnum() else " " for ch in text)
    return " ".join(text.split())


# glavna formula (prvichno bea 0.5 / 0.2 / 0.3)
W_WER, W_CER, W_SPEED = 0.70, 0.25, 0.05


def score(wer: float, cer: float, rtf: float) -> float:
    return W_WER * (1 - wer) + W_CER * (1 - cer) + W_SPEED * 1 / (1 + rtf)


def word_counts(reference: str, hypothesis: str) -> dict:
    """Brojki za veke normaliziran tekst. Prazen tekst e dozvolen."""
    ref, hyp = reference.split(), hypothesis.split()
    if not ref:
        raise ValueError("Referencata e prazna")
    if not hyp:
        return {"ref_words": len(ref), "hits": 0, "sub": 0, "del": len(ref), "ins": 0}
    out = jiwer.process_words(reference, hypothesis)
    return {"ref_words": len(ref), "hits": out.hits, "sub": out.substitutions,
            "del": out.deletions, "ins": out.insertions}


def char_counts(reference: str, hypothesis: str) -> dict:
    """CER na bukvi; praznite mesta se broat kako znaci."""
    if not hypothesis:
        return {"ref_chars": len(reference), "char_errors": len(reference)}
    out = jiwer.process_characters(reference, hypothesis)
    return {"ref_chars": len(reference),
            "char_errors": out.substitutions + out.deletions + out.insertions}


def evaluate(reference: str, hypothesis: str, seconds: float, audio_sec: float) -> dict:
    ref, hyp = normalize(reference), normalize(hypothesis)
    w = word_counts(ref, hyp)
    c = char_counts(ref, hyp)
    wer = (w["sub"] + w["del"] + w["ins"]) / w["ref_words"]
    cer = c["char_errors"] / c["ref_chars"]
    rtf = seconds / audio_sec
    return {**w, **c, "wer": wer, "cer": cer, "seconds": seconds, "audio_sec": audio_sec,
            "rtf": rtf, "score": score(wer, cer, rtf)}


def total(rows: list[dict]) -> dict:
    """Vkupno: WER/CER preku site zborovi/bukvi, RTF = vkupno vreme / vkupna dolzhina;
    prosecite po video se dopolnitelni koloni."""
    s = {k: sum(r[k] for r in rows) for k in
         ("ref_words", "hits", "sub", "del", "ins", "ref_chars", "char_errors", "seconds", "audio_sec")}
    wer = (s["sub"] + s["del"] + s["ins"]) / s["ref_words"]
    cer = s["char_errors"] / s["ref_chars"]
    rtf = s["seconds"] / s["audio_sec"]
    n = len(rows)
    return {**s, "wer": wer, "cer": cer, "rtf": rtf, "score": score(wer, cer, rtf),
            "wer_mean": sum(r["wer"] for r in rows) / n,
            "cer_mean": sum(r["cer"] for r in rows) / n,
            "rtf_mean": sum(r["rtf"] for r in rows) / n,
            "score_mean": sum(r["score"] for r in rows) / n, "videos": n}


SPEED_WEIGHTS = (0.0, 0.1, 0.2, 0.3, 0.4)


def weighted_score(wer: float, cer: float, rtf: float, speed: float,
                   wer_w: float | None = None, cer_w: float | None = None) -> float:
    """Skor ako brzinata tezhi `speed`. Bez wer_w/cer_w, WER i CER go delat ostatokot
    vo odnos 5:2 (so speed=0.3 toa e prvichnata formula 0.5 / 0.2 / 0.3)."""
    rest = 1 - speed
    wer_w = rest * 5 / 7 if wer_w is None else wer_w
    cer_w = rest * 2 / 7 if cer_w is None else cer_w
    return wer_w * (1 - wer) + cer_w * (1 - cer) + speed / (1 + rtf)


def weight_table(totals: dict) -> list[dict]:
    """Za sekoja tezhina na brzinata: skorot na sekoj model (od vkupnite WER/CER/RTF) i koj e prv.
    Redovite 0-40 % se so odnos 5:2; redot 5 % e glavnata formula (0.70 / 0.25 / 0.05)."""
    rows = [(w, (1 - w) * 5 / 7, (1 - w) * 2 / 7, "prvichna" if w == 0.3 else "") for w in SPEED_WEIGHTS]
    rows.append((W_SPEED, W_WER, W_CER, "glavna"))
    table = []
    for speed, ww, cw, kind in sorted(rows):
        scores = {m: weighted_score(t["wer"], t["cer"], t["rtf"], speed, ww, cw) for m, t in totals.items()}
        table.append({"speed": speed, "wer_weight": ww, "cer_weight": cw, "kind": kind,
                      "main": kind == "glavna", "scores": scores, "first": max(scores, key=scores.get)})
    return table
