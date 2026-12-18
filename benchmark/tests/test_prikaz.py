import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from metrics import evaluate, normalize  # noqa: E402
import prikaz  # noqa: E402


def test_tokens_keep_original_text():
    text = "[музика] Да-да, ОК! >> Ќе"
    toks = prikaz.tokens(text)
    assert [t for t, _ in toks] == text.split()
    assert [w for _, ws in toks for w in ws] == normalize(text).split()
    assert toks[0] == ("[музика]", [])


def test_tokens_multiword_tag():
    toks = prikaz.tokens("а [не се слуша] б")
    assert [ws for _, ws in toks] == [["а"], [], [], [], ["б"]]


def test_red_words_equal_substitutions_plus_insertions():
    ref = "еден два три четири пет"
    hyp = "Еден, ДВА шест три пет седум осум"
    flags = prikaz.different(ref, hyp)
    m = evaluate(ref, hyp, 0, 1)
    assert sum(flags) == m["sub"] + m["ins"]
    # najkratko poramnuvanje: шест dodaden, четири→пет i пет→седум zameneti, осум dodaden
    assert flags == [False, False, True, False, True, True, True]


def test_empty_hypothesis_no_red():
    assert prikaz.different("а б", "") == []


def test_assign_inside_and_nearest():
    segs = [(1.0, 2.0), (5.0, 6.0)]
    assert prikaz.assign([0.0, 1.5, 2.9, 3.6, 7.0], segs) == [0, 0, 0, 1, 1]
    assert prikaz.assign([3.5], segs) == [0]  # ednakvo daleku -> poranechniot


def _write(root, vid="01"):
    for d in ("segmenti", "references", "transkripti"):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    segs = [{"start": 1.0, "end": 3.0, "speaker": 1}, {"start": 5.0, "end": 8.0, "speaker": 2}]
    json.dump({"segments": segs}, open(os.path.join(root, "segmenti", f"{vid}.json"), "w"))
    timed = [[0.2, "Добар"], [1.5, "ден."], [4.2, "Како"], [6.0, "сте?"], [9.0, "Добро."]]
    json.dump(timed, open(os.path.join(root, "references", f"{vid}.words.json"), "w"))
    open(os.path.join(root, "references", f"{vid}.txt"), "w").write("Добар ден. Како сте? Добро.\n")
    for m in prikaz.MODEL_NAMES:
        open(os.path.join(root, "transkripti", f"{vid}_{m}.txt"), "w").write(
            "Добар ден.\nКако сме? Добро.\n")


def test_video_rows_layout(tmp_path, monkeypatch):
    _write(str(tmp_path))
    monkeypatch.setattr(prikaz, "ROOT", str(tmp_path))
    rows = prikaz.video_rows({"id": "01"})
    assert [r["cc"] for r in rows] == [["Добар", "ден."], ["Како", "сте?", "Добро."]]
    m = rows[1]["models"]["moonshine-tiny-mk"]
    assert m == [("Како", False), ("сме?", True), ("Добро.", False)]


def test_video_rows_line_count_mismatch(tmp_path, monkeypatch):
    _write(str(tmp_path))
    open(os.path.join(tmp_path, "transkripti", "01_moonshine-tiny-mk.txt"), "w").write("еден ред\n")
    monkeypatch.setattr(prikaz, "ROOT", str(tmp_path))
    with pytest.raises(ValueError):
        prikaz.video_rows({"id": "01"})


def test_speaker_labels_g1_is_longest():
    segs = [{"start": 0, "end": 2, "speaker": 0}, {"start": 2, "end": 10, "speaker": 1},
            {"start": 10, "end": 11, "speaker": 0}]
    assert prikaz.speaker_labels(segs) == ["Г2", "Г1", "Г2"]


def test_video_rows_speaker(tmp_path, monkeypatch):
    _write(str(tmp_path))
    monkeypatch.setattr(prikaz, "ROOT", str(tmp_path))
    assert [r["speaker"] for r in prikaz.video_rows({"id": "01"})] == ["Г2", "Г1"]


def _spans(h):
    import re
    return [(cls or "", w) for cls, txt in re.findall(r'(?:<span class="(\w+)"[^>]*>)?([^<]+)', h)
            for w in txt.split()]


def test_colored_lines_same_as_whole_text():
    import evaluate
    ref = "добар ден како сте денеска добро сум"
    lines = ["Добар ден, како сме?", "", "добро сум јас"]
    whole = evaluate.colored(ref, "\n".join(lines))
    split = evaluate.colored_lines(ref, lines)
    assert len(split) == 3 and split[1] == ""
    assert [s for x in split for s in _spans(x)] == _spans(whole)
