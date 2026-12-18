"""Prikaz na tekstovite po segmenti: transkripti.pdf i listot „Текстови“ vo rezultati.xlsx.

Samo za prikaz. WER i CER se presmetuvaat vo evaluate.py na celiot tekst; ovde
rasporedot po segmenti ne vlijae na niv (brojkite vo zaglavieto se chitaat od rezultati.json).

- sekoj red e eden segment od pyannote (segmenti/{id}.json), istiot za site modeli
- CC se rasporeduva spored vremeto na zborovite (references/{id}.words.json);
  zbor nadvor od site segmenti odi vo najbliskiot, za nishto da ne se izgubi
- tekstot na modelot: red i od transkripti/{id}_{model}.txt e segmentot i
- crveno = zbor od modelot shto se razlikuva od CC (zamenet ili dodaden), spored istoto
  poramnuvanje na celiot normaliziran tekst shto go koristi WER
    python prikaz.py        # transkripti.pdf (rezultati.json mora da postoi)
"""
import json
import os
import re
from xml.sax.saxutils import escape

import jiwer

from common import CODE_DIR, MODEL_NAMES, ROOT, read_videos
from metrics import _TAGS, normalize

TITLES = {"whisper-large-v3-turbo-mk": "Whisper", "moonshine-base-mk": "Moonshine base",
          "moonshine-tiny-mk": "Moonshine tiny"}
CC_TITLE = "YouTube CC"
CC_NOTE = "CC: автоматски, непроверен"
RED = "C0392B"
SPEAKER_COLOR = "888888"
SPEAKER_NOTE = ("Г1 и Г2 се говорниците според pyannote. Тоа е само за полесно читање, "
                "не е рачно проверено и не влијае на WER.")


def speaker_labels(segments: list[dict]) -> list[str]:
    """„Г1“/„Г2“ za sekoj segment; Г1 e govornikot so najmnogu sekundi vo videoto."""
    secs = {}
    for s in segments:
        secs[s["speaker"]] = secs.get(s["speaker"], 0.0) + s["end"] - s["start"]
    order = sorted(secs, key=lambda k: (-secs[k], k))
    return [f"Г{order.index(s['speaker']) + 1}" for s in segments]


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def clock(sec: float) -> str:
    t = int(round(sec * 10))
    h, m, r = t // 36000, t % 36000 // 600, t % 600
    tail = f"{m:02d}:{r // 10:02d}.{r % 10}"
    return f"{h}:{tail}" if h else tail


def num(x: float, digits: int) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


# ---------------- tokeni i razliki ----------------

def tokens(text: str) -> list[tuple[str, list[str]]]:
    """Originalnite zborovi (kako shto se napishani) i normaliziranite zborovi shto od niv
    se dobivaat. Oznakite [..] ne davaat normaliziran zbor."""
    masked = list(text)
    for m in _TAGS.finditer(text):
        for i in range(*m.span()):
            masked[i] = " "
    masked = "".join(masked)
    out = [(m.group(), normalize(masked[m.start():m.end()]).split())
           for m in re.finditer(r"\S+", text)]
    if [w for _, ws in out for w in ws] != normalize(text).split():
        raise ValueError("Tokenite ne se sovpagjaat so normalizacijata")
    return out


def different(reference: str, hypothesis: str) -> list[bool]:
    """Za sekoj normaliziran zbor od modelot: dali se razlikuva od CC (zamena ili dodaden).
    Istoto poramnuvanje (jiwer, na celiot tekst) kako i za WER."""
    ref, hyp = normalize(reference), normalize(hypothesis)
    flags = [False] * len(hyp.split())
    if not hyp:
        return flags
    out = jiwer.process_words(ref, hyp)
    for ch in out.alignments[0]:
        if ch.type in ("substitute", "insert"):
            for i in range(ch.hyp_start_idx, ch.hyp_end_idx):
                flags[i] = True
    return flags


def assign(times: list[float], segments: list[tuple[float, float]]) -> list[int]:
    """Indeks na segmentot za sekoe vreme; nadvor od segmentite -> najbliskiot."""
    result = []
    for t in times:
        best = min(range(len(segments)),
                   key=lambda i: (max(segments[i][0] - t, t - segments[i][1], 0.0), i))
        result.append(best)
    return result


def video_rows(video: dict) -> list[dict]:
    """Redovi za prikaz: eden po segment."""
    vid = video["id"]
    seg = json.loads(read(os.path.join(ROOT, "segmenti", f"{vid}.json")))["segments"]
    bounds = [(s["start"], s["end"]) for s in seg]
    ref_text = read(os.path.join(ROOT, "references", f"{vid}.txt"))
    timed = json.loads(read(os.path.join(ROOT, "references", f"{vid}.words.json")))
    if [w for _, w in timed] != ref_text.split():
        raise ValueError(f"{vid}: words.json ne se sovpagja so references/{vid}.txt")

    rows = [{"start": s, "end": e, "speaker": g, "cc": [], "models": {}}
            for (s, e), g in zip(bounds, speaker_labels(seg))]
    for (_, word), i in zip(timed, assign([t for t, _ in timed], bounds)):
        rows[i]["cc"].append(word)
    if [w for r in rows for w in r["cc"]] != ref_text.split():
        raise ValueError(f"{vid}: CC po segmenti ne go dava istiot tekst")

    for m in MODEL_NAMES:
        hyp_text = read(os.path.join(ROOT, "transkripti", f"{vid}_{m}.txt"))
        lines = hyp_text.rstrip("\n").split("\n")
        if len(lines) != len(rows):
            raise ValueError(f"{vid} {m}: {len(lines)} redovi, a {len(rows)} segmenti")
        flags = iter(different(ref_text, hyp_text))
        for row, line in zip(rows, lines):
            row["models"][m] = [(tok, any([next(flags) for _ in norm]))
                                for tok, norm in tokens(line)]
        if next(flags, None) is not None:
            raise ValueError(f"{vid} {m}: ostanaa zborovi bez red")
    return rows


def header_stats(data: dict) -> dict:
    return {(r["id"], r["model"]): r for r in data["rows"]}


# ---------------- PDF ----------------

def build_pdf(data: dict, out: str) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                    Table, TableStyle)

    for name, file in (("DejaVu", "DejaVuSans.ttf"), ("DejaVu-Bold", "DejaVuSans-Bold.ttf")):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, os.path.join(CODE_DIR, "fonts", file)))
    pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold")

    cell = ParagraphStyle("cell", fontName="DejaVu", fontSize=9, leading=12)
    head = ParagraphStyle("head", parent=cell, fontName="DejaVu-Bold", fontSize=10, leading=13)
    body = ParagraphStyle("body", parent=cell, fontSize=10, leading=14, spaceAfter=4)
    h1 = ParagraphStyle("h1", parent=cell, fontName="DejaVu-Bold", fontSize=16, leading=20, spaceAfter=8)
    h2 = ParagraphStyle("h2", parent=cell, fontName="DejaVu-Bold", fontSize=13, leading=17, spaceAfter=2)

    def words_html(items):
        return " ".join(f'<font color="#{RED}">{escape(t)}</font>' if red else escape(t)
                        for t, red in items)

    stats = header_stats(data)
    page_w, page_h = landscape(A4)
    margin = 1.3 * cm
    col_w = (page_w - 2 * margin) / 4

    story = [Paragraph("Транскрипти: YouTube CC и трите модели", h1),
             Paragraph(f"<b>{CC_NOTE}.</b> Секој ред е еден сегмент од pyannote, ист за сите модели. "
                       "CC е распореден по сегменти според времето на зборовите; зборовите што се надвор "
                       "од сегментите се ставени во најблискиот. Текстот е оригинален, без кратење.", body),
             Paragraph(f'<b>Легенда:</b> <font color="#{RED}">црвено</font> значи дека зборот се разликува '
                       "од YouTube CC (заменет или додаден), а не дека сигурно е погрешен: CC е автоматски и "
                       "и самиот греши. Испуштените зборови од CC не можат да се обојат во колоните на "
                       "моделите, затоа нивниот број е напишан во заглавието под WER. " + SPEAKER_NOTE, body),
             Paragraph("Распоредот по сегменти е само за приказ. WER и CER се сметани на целиот текст "
                       "(види rezultati.xlsx); бројките во заглавието се од таму. "
                       "Времето е времето на транскрипција.", body)]

    for v in data["videos"]:
        rows = video_rows({"id": v["id"]})
        link = f"{v['url']}&t={int(v['start'])}s"
        title = [Paragraph(f"{v['id']} · {escape(v['title'])} · {clock(v['start'])}–{clock(v['end'])}", h2),
                 Paragraph(f'<link href="{escape(link)}" color="blue">{escape(link)}</link>', cell),
                 Spacer(1, 6)]
        hdr = [Paragraph(f"{CC_TITLE}<br/><font name='DejaVu' size='9'>{CC_NOTE}</font>", head)]
        for m in MODEL_NAMES:
            r = stats[(v["id"], m)]
            hdr.append(Paragraph(f"{TITLES[m]}<br/><font name='DejaVu' size='9'>WER {num(r['wer'], 3)} · "
                                 f"време {num(r['seconds'], 1)} s<br/>испуштени од CC: {r['del']} "
                                 f"{'збор' if r['del'] == 1 else 'зборови'}</font>", head))
        table_rows = [hdr]
        for row in rows:
            when = (f'<font size="8" color="#{SPEAKER_COLOR}"><b>{row["speaker"]}</b></font> '
                    f'<font color="#666666">{clock(v["start"] + row["start"])}–'
                    f'{clock(v["start"] + row["end"])}</font><br/>')
            table_rows.append([Paragraph(when + escape(" ".join(row["cc"])), cell)] +
                              [Paragraph(words_html(row["models"][m]), cell) for m in MODEL_NAMES])
        t = Table(table_rows, colWidths=[col_w] * 4, repeatRows=1)
        t.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c5ccd8")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dde4ee")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        story += [PageBreak(), KeepTogether(title), t]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("DejaVu", 9)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawRightString(page_w - margin, 0.7 * cm, f"страна {doc.page}")
        canvas.drawString(margin, 0.7 * cm, CC_NOTE)
        canvas.restoreState()

    doc = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=margin, rightMargin=margin,
                            topMargin=1.2 * cm, bottomMargin=1.3 * cm, title="Транскрипти")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


# ---------------- xlsx ----------------

def add_sheet(wb, data: dict) -> None:
    """List „Текстови“: istite 4 koloni, pred niv broj na video i vreme na segmentot."""
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from openpyxl.styles import Alignment, Font, PatternFill

    red = InlineFont(color="FF" + RED)
    fill = PatternFill("solid", fgColor="DDE4EE")
    wrap = Alignment(wrap_text=True, vertical="top")
    stats = header_stats(data)
    ws = wb.create_sheet("Текстови")
    ws.append([CC_NOTE])
    ws["A1"].font = Font(bold=True)
    ws.append(["Секој ред е еден сегмент. Црвено значи дека зборот се разликува од YouTube CC (заменет "
               "или додаден), а не дека сигурно е погрешен. Испуштените зборови од CC не се гледаат, "
               "нивниот број е во заглавието. Само за приказ: WER и CER се сметани на целиот текст."])
    ws.append([SPEAKER_NOTE])

    for v in data["videos"]:
        rows = video_rows({"id": v["id"]})
        ws.append([])
        ws.append([f"{v['id']} · {v['title']} · {clock(v['start'])}–{clock(v['end'])} · "
                   f"{v['url']}&t={int(v['start'])}s"])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True, size=12)
        hdr = ["Видео", "Време", "Говорник", f"{CC_TITLE}\n{CC_NOTE}"]
        for m in MODEL_NAMES:
            r = stats[(v["id"], m)]
            hdr.append(f"{TITLES[m]}\nWER {num(r['wer'], 3)} · време {num(r['seconds'], 1)} s\n"
                       f"испуштени од CC: {r['del']}")
        ws.append(hdr)
        for c in range(1, len(hdr) + 1):
            cell = ws.cell(row=ws.max_row, column=c)
            cell.font, cell.fill, cell.alignment = Font(bold=True), fill, wrap
        for row in rows:
            values = [v["id"], f"{clock(v['start'] + row['start'])}–{clock(v['start'] + row['end'])}",
                      row["speaker"], " ".join(row["cc"])]
            for m in MODEL_NAMES:
                parts = []
                for k, (tok, is_red) in enumerate(row["models"][m]):
                    text = tok if k == 0 else " " + tok
                    parts.append(TextBlock(red, text) if is_red else text)
                values.append(CellRichText(parts) if parts else "")
            ws.append(values)
            for c in range(1, len(values) + 1):
                ws.cell(row=ws.max_row, column=c).alignment = wrap
            ws.cell(row=ws.max_row, column=3).font = Font(bold=True, size=9, color="FF" + SPEAKER_COLOR)
    for letter, width in zip("ABCDEFG", (7, 20, 10, 55, 55, 55, 55)):
        ws.column_dimensions[letter].width = width


def main():
    with open(os.path.join(ROOT, "rezultati.json"), encoding="utf-8") as f:
        data = json.load(f)
    out = os.path.join(ROOT, "transkripti.pdf")
    build_pdf(data, out)
    print(out)


if __name__ == "__main__":
    main()
