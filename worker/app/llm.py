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
    if not enabled() or not config.LLM_CORRECT_TEXT or not any(texts):
        return texts
    numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(texts))
    prompt = (
        "Below are numbered Macedonian subtitle lines from speech recognition.\n"
        "Fix only obvious spelling, capitalisation and punctuation errors. "
        "Do NOT add, remove, translate or rephrase content. Keep Cyrillic.\n"
        f"Answer ONLY with JSON: {{\"lines\": [exactly {len(texts)} strings]}}\n\n{numbered}"
    )
    try:
        fixed = _parse_json(_complete(prompt))["lines"]
        if len(fixed) != len(texts):
            raise ValueError(f"Expected {len(texts)} lines, got {len(fixed)}")
        return [str(f).strip() for f in fixed]
    except Exception as e:
        log.warning("LLM correction failed, keeping raw text: %s", e)
        return texts
