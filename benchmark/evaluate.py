"""Gi meri transkriptite naspruti CC i pravi rezultati.json, rezultati.xlsx i sporedba.html.
    python evaluate.py          # site videa shto imaat CC, zvuk i trite transkripti
    python evaluate.py 01       # samo navedenite
"""
import html
import json
import os
import sys

import jiwer
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from common import MODEL_NAMES, ROOT, clip_duration, read_videos
from metrics import evaluate, normalize, total, weight_table
from prikaz import SPEAKER_NOTE, add_sheet, clock, video_rows

CC_NOTE = "CC: автоматски, непроверен"
PRVICHNO = ("Првично брзината тежеше 30 % и прв беше Moonshine tiny. По првите резултати видовме дека "
            "брзината влијае многу повеќе од точноста, па ја намаливме на 5 %, бидејќи за титлови "
            "точноста е најважна.")
SHORT = {"whisper-large-v3-turbo-mk": "Whisper", "moonshine-base-mk": "Moonshine base",
         "moonshine-tiny-mk": "Moonshine tiny"}


def path(*parts):
    return os.path.join(ROOT, *parts)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def ready(video_id: str) -> bool:
    files = [path("references", f"{video_id}.txt"), path("segmenti", f"{video_id}.json")]
    for m in MODEL_NAMES:
        files += [path("transkripti", f"{video_id}_{m}.txt"), path("vreminja", f"{video_id}_{m}.json")]
    return all(os.path.exists(f) for f in files)


def collect(ids: list[str]) -> dict:
    videos, rows, missing = [], [], []
    for v in read_videos():
        if ids and v["id"] not in ids:
            continue
        if not ready(v["id"]):
            missing.append(v["id"])
            continue
        seg = json.loads(read(path("segmenti", f"{v['id']}.json")))
        info = {"id": v["id"], "title": v["zabeleshka"], "url": v["url"],
                "start": v["start"], "end": v["end"], "clip_sec": clip_duration(v),
                "coverage": seg["coverage"], "covered_sec": seg["covered_sec"],
                "segments": len(seg["segments"]), "speakers": seg["speakers"],
                "speaker_sec": speaker_seconds(seg["segments"])}
        info["speaker_sec_text"] = " / ".join(f"{x:.1f}" for x in info["speaker_sec"])
        videos.append(info)
        ref = read(path("references", f"{v['id']}.txt"))
        for m in MODEL_NAMES:
            hyp = read(path("transkripti", f"{v['id']}_{m}.txt"))
            t = json.loads(read(path("vreminja", f"{v['id']}_{m}.json")))
            row = {"id": v["id"], "model": m, **evaluate(ref, hyp, t["seconds"], clip_duration(v))}
            row["sec_per_min"] = row["rtf"] * 60
            rows.append(row)
    totals = {m: total([r for r in rows if r["model"] == m]) for m in MODEL_NAMES} if rows else {}
    for t in totals.values():
        t["sec_per_min"] = t["rtf"] * 60
    errors = json.loads(read(path("greshki.json"))) if os.path.exists(path("greshki.json")) else []
    run = json.loads(read(path("vreminja", f"{videos[0]['id']}_{MODEL_NAMES[0]}.json"))) if videos else {}
    machine = json.loads(read(path("masina.json"))) if os.path.exists(path("masina.json")) else {}
    machine.update({k: run[k] for k in ("torch", "torch_threads", "python", "whisper_num_beams")
                    if k in run})
    return {"cc_note": CC_NOTE, "videos": videos, "rows": rows, "totals": totals,
            "weights": weight_table(totals) if totals else [],
            "missing": missing, "errors": errors, "machine": machine}


def speaker_seconds(segments: list[dict]) -> list[float]:
    """Sekundi po govornik vo segmentite (ona shto modelite go slushaat), od najmnogu kon najmalku."""
    secs = {}
    for s in segments:
        secs[s["speaker"]] = secs.get(s["speaker"], 0.0) + s["end"] - s["start"]
    return sorted((round(x, 1) for x in secs.values()), reverse=True)


# ---------------- xlsx ----------------

COLUMNS = [
    ("id", "Видео", "Реден број од videos.csv."),
    ("title", "Наслов", "Кратко име на видеото (колона zabeleshka)."),
    ("model", "Модел", "Моделот што го направил транскриптот."),
    ("clip_sec", "Должина (s)", "Должина на делот start–end во секунди."),
    ("coverage", "Покриеност", "Колкав дел од звукот е во сегментите од pyannote. "
                               "Остатокот моделите не го гледаат (тишина, кратки звуци, преклопен говор)."),
    ("speaker_sec_text", "Секунди по говорник", "Колку секунди зборува секој говорник во сегментите "
                                               "од pyannote, прво оној што зборува повеќе."),
    ("ref_words", "Зборови CC", "Број на зборови во CC по нормализацијата."),
    ("hits", "Точни", "Зборови што се исти како во CC."),
    ("sub", "Заменети", "Зборови од CC што моделот ги напишал поинаку."),
    ("del", "Испуштени", "Зборови од CC што ги нема кај моделот."),
    ("ins", "Додадени", "Зборови кај моделот што ги нема во CC."),
    ("wer", "WER", "Грешки на ниво на зборови: (заменети + испуштени + додадени) / зборови CC. "
                   "Помалку е подобро; може да биде над 1."),
    ("cer", "CER", "Исто како WER, но на ниво на букви (празните места се бројат). Помалку е подобро."),
    ("seconds", "Време (s)", "Време на транскрипција без вчитување на моделот и без загревање."),
    ("rtf", "RTF", "Време / должина на звукот. Под 1 значи побрзо од реалното време."),
    ("sec_per_min", "Време за 1 мин. видео (s)", "Колку секунди му требаат на моделот за 1 минута "
                                                 "видео (RTF · 60)."),
    ("score", "Скор", "0.70·(1−WER) + 0.25·(1−CER) + 0.05·1/(1+RTF). Повеќе е подобро."),
]
TOTAL_EXTRA = [
    ("videos", "Видеа", "Број на видеа во збирот."),
    ("wer_mean", "WER просек", "Обичен просек од WER по видео (дополнително)."),
    ("cer_mean", "CER просек", "Обичен просек од CER по видео (дополнително)."),
    ("rtf_mean", "RTF просек", "Обичен просек од RTF по видео (дополнително)."),
    ("score_mean", "Скор просек", "Обичен просек од скорот по видео (дополнително)."),
]
FMT = {"coverage": "0.0%", "wer": "0.000", "cer": "0.000", "rtf": "0.000", "score": "0.000",
       "seconds": "0.0", "wer_mean": "0.000", "cer_mean": "0.000", "rtf_mean": "0.000",
       "score_mean": "0.000", "sec_per_min": "0.0"}
BOLD = Font(bold=True)
HEAD_FILL = PatternFill("solid", fgColor="DDE4EE")


def header(ws, row, labels):
    for c, label in enumerate(labels, 1):
        cell = ws.cell(row=row, column=c, value=label)
        cell.font, cell.fill = BOLD, HEAD_FILL


def write_xlsx(data: dict, out: str) -> None:
    wb = Workbook()
    vids = {v["id"]: v for v in data["videos"]}

    ws = wb.active
    ws.title = "По видео"
    ws.append([CC_NOTE])
    ws["A1"].font = BOLD
    header(ws, 2, [c[1] for c in COLUMNS])
    for r in data["rows"]:
        vals = {**vids[r["id"]], **r}
        ws.append([vals[c[0]] for c in COLUMNS])
        for col, (key, _, _) in enumerate(COLUMNS, 1):
            if key in FMT:
                ws.cell(row=ws.max_row, column=col).number_format = FMT[key]

    ws2 = wb.create_sheet("Вкупно")
    ws2.append([CC_NOTE])
    ws2["A1"].font = BOLD
    ws2.append(["WER и CER се преку сите зборови/букви; RTF = вкупно време / вкупна должина."])
    keys = [("model", "Модел")] + [(k, lbl) for k, lbl, _ in COLUMNS
                                   if k in ("ref_words", "hits", "sub", "del", "ins", "wer", "cer",
                                            "seconds", "audio_sec", "rtf", "sec_per_min", "score")]
    keys.insert(6, ("audio_sec", "Должина вкупно (s)"))
    keys += [(k, lbl) for k, lbl, _ in TOTAL_EXTRA]
    header(ws2, 3, [k[1] for k in keys])
    for m, t in data["totals"].items():
        ws2.append([m if k == "model" else t[k] for k, _ in keys])
        for col, (k, _) in enumerate(keys, 1):
            if k in FMT:
                ws2.cell(row=ws2.max_row, column=col).number_format = FMT[k]

    ws3 = wb.create_sheet("Објаснување")
    ws3.append([CC_NOTE])
    ws3["A1"].font = BOLD
    ws3.append(["Пред мерењето и CC и текстот од моделот се нормализираат исто: мали букви, "
                "без интерпункција, без ознаки како [музика]."])
    header(ws3, 3, ["Колона", "Значење"])
    for _, label, desc in COLUMNS + [(None, "Должина вкупно (s)", "Збир од должините на видеата.")] + TOTAL_EXTRA:
        ws3.append([label, desc])
        ws3.cell(row=ws3.max_row, column=2).alignment = Alignment(wrap_text=True)
    ws3.column_dimensions["A"].width = 20
    ws3.column_dimensions["B"].width = 100

    for sheet in (ws, ws2):
        for col in sheet.iter_cols(min_row=3):
            letter = col[0].column_letter
            sheet.column_dimensions[letter].width = max(10, *(len(str(c.value or "")) + 2 for c in col[:1]))
        sheet.freeze_panes = "A3" if sheet is ws else "A4"
    ws3.append([])
    ws3.append(["Лист „Тежина на брзината“", "Кој модел е прв ако брзината тежи 0–40 %, а WER и CER "
                "го делат остатокот во однос 5:2. Редот 5 % е главната формула (0.70 / 0.25 / 0.05), "
                "а редот 30 % е првичната (0.5 / 0.2 / 0.3)."])
    ws3.cell(row=ws3.max_row, column=2).alignment = Alignment(wrap_text=True)
    ws3.append(["Лист „Неуспешни“", "Видеа или модели што не успеале, со грешката."])
    ws3.append(["Лист „Текстови“", "CC и трите модели по сегменти, само за приказ. "
                "Црвено = збор што се разликува од CC. Не влијае на WER и CER."])
    write_weights(wb, data)
    write_errors(wb, data)
    add_sheet(wb, data)
    wb.save(out)


def write_weights(wb, data: dict) -> None:
    ws = wb.create_sheet("Тежина на брзината")
    ws.append([CC_NOTE])
    ws["A1"].font = BOLD
    ws.append(["Скор = a·(1−WER) + b·(1−CER) + c·1/(1+RTF); c е тежината на брзината. Од вкупните "
               "WER, CER и RTF. Редовите 0–40 % се со a:b = 5:2; редот 5 % е главната формула."])
    header(ws, 3, ["Брзина (c)", "WER (a)", "CER (b)"] + [SHORT[m] for m in MODEL_NAMES] + ["Прв", "Формула"])
    kinds = {"glavna": "главна", "prvichna": "првична"}
    for r in data["weights"]:
        ws.append([r["speed"], r["wer_weight"], r["cer_weight"]] +
                  [r["scores"][m] for m in MODEL_NAMES] + [SHORT[r["first"]], kinds.get(r["kind"], "")])
        row = ws.max_row
        ws.cell(row=row, column=1).number_format = "0%"
        for c in range(2, 4 + len(MODEL_NAMES)):
            ws.cell(row=row, column=c).number_format = "0.000" if c < 4 else "0.0000"
        if r["main"]:
            for c in range(1, 6 + len(MODEL_NAMES)):
                ws.cell(row=row, column=c).font = BOLD
                ws.cell(row=row, column=c).fill = PatternFill("solid", fgColor="FFF4D6")
    ws.append([])
    ws.append([PRVICHNO])
    for letter, w in zip("ABCDEFGH", (12, 10, 10, 16, 16, 16, 16, 12)):
        ws.column_dimensions[letter].width = w


def write_errors(wb, data: dict) -> None:
    ws = wb.create_sheet("Неуспешни")
    header(ws, 1, ["Видео", "Чекор", "Модел", "Грешка"])
    for e in data["errors"]:
        ws.append([e["id"], e["chekor"], e["model"], e["greshka"]])
    for vid in data["missing"]:
        ws.append([vid, "мерење", "", "Нема сите фајлови (CC, сегменти, транскрипти), видеото е прескокнато."])
    if ws.max_row == 1:
        ws.append(["—", "", "", "Нема неуспешни видеа."])
    ws.column_dimensions["D"].width = 90


# ---------------- html ----------------

def colored(ref: str, hyp: str) -> str:
    """Tekstot na modelot (normaliziran) so oboeni razliki naspruti CC."""
    r, h = normalize(ref), normalize(hyp)
    if not h:
        return '<span class="del">' + html.escape(r) + "</span>"
    out = jiwer.process_words(r, h)
    rw, hw = out.references[0], out.hypotheses[0]
    parts = []
    for ch in out.alignments[0]:
        if ch.type == "equal":
            parts.append(html.escape(" ".join(hw[ch.hyp_start_idx:ch.hyp_end_idx])))
        elif ch.type == "substitute":
            for a, b in zip(rw[ch.ref_start_idx:ch.ref_end_idx], hw[ch.hyp_start_idx:ch.hyp_end_idx]):
                parts.append(f'<span class="sub" title="CC: {html.escape(a)}">{html.escape(b)}</span>')
        elif ch.type == "delete":
            parts.append('<span class="del">' + html.escape(" ".join(rw[ch.ref_start_idx:ch.ref_end_idx]))
                         + "</span>")
        elif ch.type == "insert":
            parts.append('<span class="ins">' + html.escape(" ".join(hw[ch.hyp_start_idx:ch.hyp_end_idx]))
                         + "</span>")
    return " ".join(parts)


def colored_lines(ref: str, hyp_lines: list[str]) -> list[str]:
    """Isto kako colored(), no podeleno po redovite (segmentite) na modelot.

    Poramnuvanjeto e na celiot tekst (istoto kako za WER); delbata e samo za prikaz.
    Ispushten zbor od CC odi vo redot na prethodniot zbor od modelot (prviot red ako nema takov).
    """
    line_of = [i for i, line in enumerate(hyp_lines) for _ in normalize(line).split()]
    r = normalize(ref)
    h = " ".join(w for line in hyp_lines for w in normalize(line).split())
    if h.split() != normalize("\n".join(hyp_lines)).split():
        raise ValueError("normalizacijata po redovi ne go dava istiot tekst")
    out = [[] for _ in hyp_lines] or [[]]
    if not h:
        if r:
            out[0].append('<span class="del">' + html.escape(r) + "</span>")
        return [" ".join(x) for x in out]
    al = jiwer.process_words(r, h)
    rw, hw = al.references[0], al.hypotheses[0]
    last = 0
    for ch in al.alignments[0]:
        if ch.type == "delete":
            out[last].append('<span class="del">' + html.escape(" ".join(rw[ch.ref_start_idx:ch.ref_end_idx]))
                             + "</span>")
            continue
        for k in range(ch.hyp_start_idx, ch.hyp_end_idx):
            last = line_of[k]
            word = html.escape(hw[k])
            if ch.type == "substitute":
                a = html.escape(rw[ch.ref_start_idx + k - ch.hyp_start_idx])
                out[last].append(f'<span class="sub" title="CC: {a}">{word}</span>')
            elif ch.type == "insert":
                out[last].append(f'<span class="ins">{word}</span>')
            else:
                out[last].append(word)
    return [" ".join(x) for x in out]


CSS = """
body{font-family:-apple-system,"DejaVu Sans",sans-serif;margin:24px;color:#1d2433;background:#fff}
h1{font-size:22px} h2{font-size:18px;margin-top:36px}
.note{background:#fff4d6;border:1px solid #e8c766;padding:8px 12px;border-radius:6px;display:inline-block}
.legend span{margin-right:14px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
table.seg{border-collapse:collapse;width:100%;table-layout:fixed;margin-top:8px}
table.seg th,table.seg td{border:1px solid #d5dbe5;padding:6px 8px;vertical-align:top;font-size:14px;line-height:1.5}
table.seg th{background:#dde4ee;text-align:left;font-size:14px}
table.seg thead{position:sticky;top:0}
.g{font-size:10px;font-weight:bold;color:#888;margin-right:6px}
.t{font-size:11px;color:#666;display:block}
.col{border:1px solid #d5dbe5;border-radius:6px;padding:10px;font-size:14px;line-height:1.55}
.col h3{font-size:14px;margin:0 0 4px} .m{font-size:12px;color:#5a6478;margin-bottom:8px}
.sub{background:#ffe08a} .ins{background:#b9f0c4} .del{background:#ffc7c7;text-decoration:line-through}
.orig{font-size:12px;color:#5a6478;white-space:pre-wrap;margin-top:8px}
details summary{cursor:pointer;font-size:12px;color:#3b5bdb}
@media (max-width:1000px){.grid{grid-template-columns:1fr}}
"""


def write_html(data: dict, out: str) -> None:
    rows = {(r["id"], r["model"]): r for r in data["rows"]}
    body = [f"<h1>Споредба: CC и трите модели</h1><p class='note'>{CC_NOTE}</p>",
            "<p class='legend'><span class='sub'>заменет збор</span> (CC-зборот се гледа со глувче)"
            "<span class='del'>испуштен збор од CC</span><span class='ins'>додаден збор</span></p>",
            f"<p>{SPEAKER_NOTE}</p>",
            "<p>Текстовите се прикажани нормализирани (мали букви, без интерпункција), исто како "
            "при мерењето. Секој ред е еден сегмент од pyannote; бојата доаѓа од порамнувањето на "
            "целиот текст, исто како за WER. Оригиналниот текст е под „Оригинален текст“.</p>"]
    for v in data["videos"]:
        ref = read(path("references", f"{v['id']}.txt"))
        hyps = {m: read(path("transkripti", f"{v['id']}_{m}.txt")) for m in MODEL_NAMES}
        segs = video_rows({"id": v["id"]})
        body.append(f"<h2>{v['id']} — {html.escape(v['title'])}</h2>"
                    f"<p><a href='{html.escape(v['url'])}&t={int(v['start'])}s'>{html.escape(v['url'])}</a>"
                    f" · {v['start']:.1f}–{v['end']:.1f} s · покриеност со сегменти {v['coverage']:.1%}</p>")
        head = [f"<th>CC<div class='m'>{CC_NOTE}</div></th>"]
        for m in MODEL_NAMES:
            r = rows[(v["id"], m)]
            head.append(f"<th>{SHORT[m]}<div class='m'>WER {r['wer']:.3f} · "
                        f"CER {r['cer']:.3f} · RTF {r['rtf']:.3f} · скор {r['score']:.3f}<br>"
                        f"заменети {r['sub']} · испуштени {r['del']} · додадени {r['ins']}</div></th>")
        cc_norm = [normalize(" ".join(sg["cc"])) for sg in segs]
        if " ".join(x for x in cc_norm if x).split() != normalize(ref).split():
            raise ValueError(f"{v['id']}: CC po segmenti ne go dava istiot tekst")
        cols = {m: colored_lines(ref, hyps[m].rstrip("\n").split("\n")) for m in MODEL_NAMES}
        trs = []
        for i, sg in enumerate(segs):
            lead = (f"<span class='g'>{sg['speaker']}</span><span class='t' style='display:inline'>"
                    f"{clock(v['start'] + sg['start'])}–{clock(v['start'] + sg['end'])}</span><br>")
            cells = [lead + html.escape(cc_norm[i])] + [cols[m][i] for m in MODEL_NAMES]
            trs.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
        body.append("<table class='seg'><thead><tr>" + "".join(head) + "</tr></thead><tbody>"
                    + "\n".join(trs) + "</tbody></table>")
        body.append("<details><summary>Оригинален текст</summary><div class='grid'>"
                    f"<div class='col'><h3>CC</h3><div class='orig'>{html.escape(ref)}</div></div>"
                    + "".join(f"<div class='col'><h3>{SHORT[m]}</h3><div class='orig'>{html.escape(hyps[m])}</div></div>"
                              for m in MODEL_NAMES) + "</div></details>")
    page = ("<!DOCTYPE html><html lang='mk'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Споредба на транскрипти</title><style>{CSS}</style></head><body>"
            + "\n".join(body) + "</body></html>")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)


def main(ids):
    data = collect(ids)
    if data["missing"]:
        print("Bez celosni podatoci (preskoknati):", ", ".join(data["missing"]))
    if not data["rows"]:
        raise SystemExit("Nema shto da se meri.")
    with open(path("rezultati.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    write_xlsx(data, path("rezultati.xlsx"))
    write_html(data, path("sporedba.html"))
    for r in data["rows"]:
        print(f"{r['id']} {r['model']:<27} WER {r['wer']:.3f} CER {r['cer']:.3f} "
              f"S/D/I {r['sub']}/{r['del']}/{r['ins']} RTF {r['rtf']:.3f} skor {r['score']:.3f}")


if __name__ == "__main__":
    main(sys.argv[1:])
