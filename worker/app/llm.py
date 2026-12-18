import json
import logging
import re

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


def normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _similar(a: str, b: str) -> bool:
    import jiwer
    na, nb = normalize(a), normalize(b)
    if not na:
        return False
    return jiwer.wer(na, nb) <= 0.5
