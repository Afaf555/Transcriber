"""Speaker of a phrase vs. a part of it that PyAnnote gives to the other speaker.
Fixtures are real PyAnnote turns + Whisper words from two YouTube Shorts."""
import json
from pathlib import Path

from app.diarization import assign_speakers
from app.transcription import Word

DATA = Path(__file__).parent / "fixtures"


def _run(name):
    d = json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))
    words = [Word(s, e, t) for s, e, t in d["words"]]
    return words, assign_speakers(words, [tuple(t) for t in d["turns"]]), d["speakers_before"]


def _speakers_of(words, speakers, start, text):
    """Speakers of the words `text` starting at about `start` seconds."""
    parts = text.split()
    for i, w in enumerate(words):
        if abs(w.start - start) < 0.3 and [x.text for x in words[i:i + len(parts)]] == parts:
            return speakers[i:i + len(parts)]
    raise AssertionError(f"not found: {text} @ {start}")


def test_toshkovski_second_voice_is_split_off():
    words, spk, _ = _run("toshkovski")
    # ~1 s and 5 words of the other voice inside a phrase of the first one -> Г2
    assert _speakers_of(words, spk, 24.45, "да биде што гледаме на") == [2] * 5
    assert _speakers_of(words, spk, 92.87, "пари за тоа се имаме.") == [2] * 5
    # the rest of those phrases stays with the first speaker
    assert _speakers_of(words, spk, 23.3, "така е едноставно не може") == [1] * 5
    assert _speakers_of(words, spk, 25.4, "дискавери е баш така") == [1] * 4
    # short overlaps (0.4-0.7 s) stay with the speaker of the phrase
    assert _speakers_of(words, spk, 41.07, "евидентиран да не") == [1] * 3
    assert _speakers_of(words, spk, 43.47, "ќе треба да") == [1] * 3
    assert spk.count(2) == 10


def test_interview_is_unchanged():
    words, spk, before = _run("niz_grad_so_kiki")
    assert spk == before  # single short words of the other voice stay inside their phrase
    assert _speakers_of(words, spk, 0.0, "Колку од Стефан е Марта?") == [1] * 5
    assert _speakers_of(words, spk, 1.92, "Ау за крај.") == [2] * 3
    assert _speakers_of(words, spk, 11.72, "Ново Лисичо, да.") == [2] * 3
