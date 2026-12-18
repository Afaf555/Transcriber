"""Chisti funkcii za titlovite od zborovi (bez modeli):
    PYTHONPATH=worker python -m pytest worker/tests"""
from app.diarization import assign_speakers, label_turns, speech_windows
from app.subtitles import build_events_from_words, transcript_lines
from app.transcription import Word, clean_words


def W(s, e, t, spk=0):
    return Word(s, e, t, spk)


def test_label_turns_order_of_appearance():
    assert [t[2] for t in label_turns([(5, 6, "B"), (0, 1, "A"), (2, 3, "B")])] == [1, 2, 2]


def test_speech_windows_ignore_speaker_and_keep_short():
    turns = [(0.0, 9.0, "A"), (9.0, 10.0, "B"), (10.0, 10.2, "A"), (12.0, 12.3, "B")]
    w = speech_windows(turns, 20.0)
    assert [(x.start, x.end) for x in w] == [(0.0, 10.2), (12.0, 12.3)]


def test_word_across_boundary_goes_to_its_phrase_speaker():
    # „не ги регистрирам.“: pyannote ja stava granicata 10.04 pred krajot na zborot
    turns = [(0.4, 9.04, "A"), (9.04, 10.04, "B"), (10.04, 12.0, "A")]
    words = [W(8.5, 9.0, "коментар."), W(9.04, 9.4, "не"), W(9.4, 9.6, "ги"),
             W(9.6, 10.2, "регистрирам."), W(10.3, 10.6, "Не"), W(10.6, 11.0, "читаш.")]
    assert assign_speakers(words, turns) == [1, 2, 2, 2, 1, 1]


def test_interjection_inside_long_turn_is_kept():
    # Г1 kazhuva „Несреќни, немаат свој живот.“ vnatre vo dolgiot del na Г2
    turns = [(0.0, 5.0, "A"), (5.0, 20.0, "B"), (12.0, 14.3, "A")]
    words = [W(10.0, 11.0, "немаат"), W(11.0, 12.3, "живот."), W(12.4, 13.0, "Несреќни,"),
             W(13.0, 13.6, "немаат"), W(13.6, 14.1, "живот."), W(15.0, 16.0, "исфрустрирани.")]
    assert assign_speakers(words, turns) == [2, 2, 1, 1, 1, 2]


def test_no_turn_takes_nearest():
    assert assign_speakers([W(30.0, 30.5, "Да.")], [(0, 10, "A"), (20, 29, "B")]) == [2]


def test_cues_split_on_speaker_and_end_after_last_word():
    words = [W(0.0, 0.5, "Добар", 1), W(0.5, 1.0, "ден.", 1), W(1.2, 1.8, "Здраво.", 2),
             W(5.0, 5.4, "живот.", 2)]
    ev = build_events_from_words(words)
    assert [(e["speaker"], e["text"]) for e in ev] == [(1, "Добар ден."), (2, "Здраво."), (2, "живот.")]
    assert ev[0]["end"] == 1.2          # ne vo sledniot titl
    assert ev[1]["end"] == 2.3          # posleden zbor + 0.5 s
    assert ev[2]["end"] == 5.9          # ne do krajot na videoto


def test_cue_min_duration_and_max_chars():
    ev = build_events_from_words([W(1.0, 1.1, "Да.", 1)])
    assert ev[0]["end"] - ev[0]["start"] >= 0.7 - 1e-9
    long = [W(i * 0.3, i * 0.3 + 0.25, "зборзбор", 1) for i in range(12)]
    assert all(len(e["text"]) <= 42 for e in build_events_from_words(long))


def test_clean_words_glues_punctuation_and_collapses_repeats():
    words = [W(0, 1, "Да"), W(1, 1.1, "."), W(1.2, 1.3, "да"), W(1.3, 1.4, "да"), W(1.4, 1.5, "да"),
             W(2, 2.2, "เฮ")]
    out = clean_words(words)
    assert [w.text for w in out] == ["Да.", "да"]
    assert out[0] is not out[1] and out[1].start == 1.2


def test_transcript_lines_join_same_speaker():
    ev = [{"start": 0, "end": 1, "speaker": 1, "text": "а"}, {"start": 1.2, "end": 2, "speaker": 1, "text": "б"},
          {"start": 2, "end": 3, "speaker": 2, "text": "в"}]
    assert [(l["speaker"], l["text"]) for l in transcript_lines(ev)] == [(1, "а б"), (2, "в")]


def test_clean_text_unchanged_for_benchmark():
    from app.transcription import clean_text
    assert clean_text("Да. да да да เฮ") == "Да. Да."


def test_no_lonely_last_word():
    # „Не ти се негативни точки тие луѓе во мојот живот.“ (49 znaka) -> 2 slichni titla
    text = "Не ти се негативни точки тие луѓе во мојот живот.".split()
    words = [W(12 + i * 0.25, 12 + i * 0.25 + 0.2, t, 2) for i, t in enumerate(text)]
    ev = build_events_from_words(words)
    assert [e["text"] for e in ev] == ["Не ти се негативни точки", "тие луѓе во мојот живот."]


def test_no_overlap_between_cues():
    words = [W(0, 0.3, "а", 1), W(0.3, 0.5, "б", 2), W(0.5, 0.6, "в", 1)]
    ev = build_events_from_words(words)
    assert all(a["end"] <= b["start"] for a, b in zip(ev, ev[1:]))
