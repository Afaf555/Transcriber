import json
import logging
import re
import string

from . import config

log = logging.getLogger(__name__)


def enabled() -> bool:
    return bool(config.LLM_MODEL)


def _complete(prompt: str) -> str:
    import litellm
    response = litellm.completion(
        model=config.LLM_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        timeout=config.LLM_TIMEOUT_SEC,
    )
    return response.choices[0].message.content or ""


def _parse_json(raw: str):
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ValueError(f"No JSON in LLM answer: {raw[:200]}")
    return json.loads(match.group(0))


def judge(results: dict[str, dict], segments) -> dict[str, float] | None:
    if not enabled():
        return None
    names = list(results)
    letters = dict(zip(string.ascii_uppercase, names))

    lines = []
    for i, seg in enumerate(segments):
        lines.append(f"Segment {i + 1} (speaker {seg.speaker}, {seg.start:.1f}-{seg.end:.1f}s):")
        for letter, name in letters.items():
            lines.append(f"  {letter}: {results[name]['texts'][i]}")

    prompt = (
        "You are evaluating Macedonian speech-to-text outputs of the same short video.\n"
        "For every segment there are transcripts from different systems (letters).\n"
        "Judge each system over ALL segments: correct Macedonian words, grammar, "
        "no hallucinated or missing content, plausible meaning.\n"
        "Answer ONLY with JSON: {\"scores\": {\"A\": 0-10, ...}, \"reason\": \"short\"}\n\n"
        + "\n".join(lines)
    )
    try:
        data = _parse_json(_complete(prompt))
        scores = {letters[k]: max(0.0, min(10.0, float(v))) / 10.0
                  for k, v in data["scores"].items() if k in letters}
        if set(scores) != set(names):
            raise ValueError(f"Missing scores: {data}")
        log.info("LLM judge: %s (%s)", scores, data.get("reason", ""))
        return scores
    except Exception as e:
        log.warning("LLM judge failed, falling back to consensus: %s", e)
        return None


def correct(texts: list[str]) -> list[str]:
    """Fix only obvious spelling/punctuation. The answer is keyed by line number, so a model
    that skips or merges a line only loses that line's fix, not the whole correction."""
    if not enabled() or not config.LLM_CORRECT_TEXT or not any(texts):
        return texts
    numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(texts) if t)
    prompt = (
        "Below are numbered Macedonian subtitle lines from speech recognition.\n"
        "Fix only obvious spelling, capitalisation and punctuation errors. "
        "Do NOT add, remove, translate, merge or rephrase content. Keep Cyrillic.\n"
        "Answer ONLY with JSON mapping line number to corrected line, e.g. "
        "{\"1\": \"...\", \"2\": \"...\"}\n\n" + numbered
    )
    try:
        data = _parse_json(_complete(prompt))
        if isinstance(data.get("lines"), list):  # model used the old list format
            data = {str(i + 1): t for i, t in enumerate(data["lines"])}
        fixed = list(texts)
        applied = 0
        for key, value in data.items():
            i = int(str(key).strip(". ")) - 1
            new = str(value).strip()
            # reject answers that rewrite the line instead of correcting it
            if 0 <= i < len(texts) and new and _similar(texts[i], new):
                fixed[i] = new
                applied += 1
        log.info("LLM correction applied to %d/%d lines", applied, sum(1 for t in texts if t))
        return fixed
    except Exception as e:
        log.warning("LLM correction failed, keeping raw text: %s", e)
        return texts


def _similar(a: str, b: str) -> bool:
    import jiwer
    from .selection import normalize
    na, nb = normalize(a), normalize(b)
    if not na:
        return False
    return jiwer.wer(na, nb) <= 0.5
