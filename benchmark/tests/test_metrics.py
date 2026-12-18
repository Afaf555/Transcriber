import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common import parse_time  # noqa: E402
from download import cc_words  # noqa: E402
from metrics import evaluate, normalize, score, total  # noqa: E402


# --- normalizacija ---

def test_lowercase_and_punctuation():
    assert normalize("Здраво, Скопје! Како си?") == "здраво скопје како си"


def test_tags_removed():
    assert normalize("[музика] Добар ден [Смеа] (аплауз)") == "добар ден"


def test_chevrons_and_dashes_and_spaces():
    assert normalize(">> Ана  —  да-да…\n«не»") == "ана да да не"


def test_macedonian_letters_kept():
    assert normalize("ЃЌЅЏЉЊ ѓќѕџљњ Ѐ") == "ѓќѕџљњ ѓќѕџљњ ѐ"


def test_composed_and_decomposed_same():
    # ќ kako eden znak i kako к + akcent
    assert normalize("ќ") == normalize("ќ")


def test_digits_kept():
    assert normalize("Во 2024 г.") == "во 2024 г"


def test_same_for_both_texts():
    ref, hyp = "[музика] Да, ДА!", "да да"
    assert evaluate(ref, hyp, 1, 1)["wer"] == 0


# --- merki (presmetani rachno) ---

def test_perfect():
    m = evaluate("еден два три", "Еден, два, три.", 0, 10)
    assert (m["wer"], m["cer"], m["sub"], m["del"], m["ins"]) == (0, 0, 0, 0, 0)


def test_one_substitution():
    m = evaluate("еден два три четири", "еден пет три четири", 0, 1)
    assert (m["sub"], m["del"], m["ins"], m["hits"]) == (1, 0, 0, 3)
    assert m["wer"] == pytest.approx(0.25)


def test_one_deletion_one_insertion():
    m = evaluate("а б в г", "а в г д", 0, 1)
    assert (m["sub"], m["del"], m["ins"]) == (0, 1, 1)
    assert m["wer"] == pytest.approx(0.5)


def test_empty_hypothesis():
    m = evaluate("еден два", "", 0, 1)
    assert (m["del"], m["wer"], m["cer"]) == (2, 1, 1)


def test_wer_above_one_not_clipped():
    m = evaluate("да", "не не не", 0, 1)
    assert m["wer"] == pytest.approx(3.0)  # 1 zamena + 2 dodadeni
    assert m["score"] < 0.5


def test_cer():
    # "мама" -> "мапа": 1 greshka na 4 znaci
    assert evaluate("мама", "мапа", 0, 1)["cer"] == pytest.approx(0.25)


def test_rtf_and_score():
    m = evaluate("а", "а", seconds=5, audio_sec=10)
    assert m["rtf"] == pytest.approx(0.5)
    assert m["score"] == pytest.approx(0.70 + 0.25 + 0.05 / 1.5)
    assert score(1, 1, 0) == pytest.approx(0.05)
    assert score(0, 0, 0) == pytest.approx(1.0)
    assert score(0.2, 0.1, 1.0) == pytest.approx(0.70 * 0.8 + 0.25 * 0.9 + 0.05 * 0.5)


def test_total_over_all_words():
    a = evaluate("а б в г", "а б в х", 2, 10)   # 1/4
    b = evaluate("д ѓ", "", 8, 10)              # 2/2
    t = total([a, b])
    assert t["wer"] == pytest.approx(3 / 6)
    assert t["wer_mean"] == pytest.approx((0.25 + 1) / 2)
    assert t["rtf"] == pytest.approx(10 / 20)


def test_empty_reference_raises():
    with pytest.raises(ValueError):
        evaluate("[музика]", "да", 0, 1)


# --- vreminja i CC ---

def test_parse_time():
    assert parse_time("10:27.8") == pytest.approx(627.8)
    assert parse_time("1:00:38.6") == pytest.approx(3638.6)


def test_cc_words_window_duplicates_and_chevrons():
    data = {"events": [
        {"tStartMs": 900, "segs": [{"utf8": "пред"}]},
        {"tStartMs": 1000, "segs": [{"utf8": ">> Добар"}, {"utf8": " ден", "tOffsetMs": 300}]},
        {"tStartMs": 1000, "segs": [{"utf8": ">> Добар"}]},          # duplikat
        {"tStartMs": 1500, "aAppend": 1, "segs": [{"utf8": "\n"}]},
        {"tStartMs": 2000, "segs": [{"utf8": "после"}]},             # na krajot, ne vleguva
    ]}
    assert cc_words(data, 1.0, 2.0) == ["Добар", "ден"]


# --- tezhini ---

from metrics import weight_table, weighted_score  # noqa: E402


def test_weighted_score_old_formula_at_30_percent():
    for wer, cer, rtf in ((0.1, 0.05, 0.2), (0.4, 0.3, 1.7), (1.5, 0.9, 0.0)):
        old = 0.5 * (1 - wer) + 0.2 * (1 - cer) + 0.3 / (1 + rtf)
        assert weighted_score(wer, cer, rtf, 0.3) == pytest.approx(old)


def test_main_row_is_main_formula():
    totals = {"a": {"wer": 0.144, "cer": 0.064, "rtf": 2.122}, "b": {"wer": 0.206, "cer": 0.099, "rtf": 0.252}}
    rows = weight_table(totals)
    main = [r for r in rows if r["main"]]
    assert len(main) == 1 and main[0]["speed"] == 0.05
    assert (main[0]["wer_weight"], main[0]["cer_weight"]) == (0.70, 0.25)
    for m, t in totals.items():
        assert main[0]["scores"][m] == pytest.approx(score(t["wer"], t["cer"], t["rtf"]))


def test_weighted_score_ratio_5_2():
    # bez brzina: 5/7 i 2/7
    assert weighted_score(0, 1, 9, 0.0) == pytest.approx(5 / 7)
    assert weighted_score(1, 0, 9, 0.0) == pytest.approx(2 / 7)
    # 40% brzina: WER 0.6*5/7, CER 0.6*2/7
    assert weighted_score(0, 0, 0, 0.4) == pytest.approx(1.0)


def test_weight_table_first_changes_with_speed():
    totals = {"tochen": {"wer": 0.10, "cer": 0.05, "rtf": 1.7},
              "brz": {"wer": 0.20, "cer": 0.09, "rtf": 0.15}}
    t = weight_table(totals)
    assert [r["speed"] for r in t] == [0.0, 0.05, 0.1, 0.2, 0.3, 0.4]
    assert t[0]["first"] == "tochen"
    assert t[-1]["first"] == "brz"
