"""izveshtaj.pdf na makedonski (kirilica). Site brojki se chitaat od rezultati.json.
    python report.py
"""
import json
import os

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from common import CODE_DIR, ROOT
from evaluate import PRVICHNO
from metrics import evaluate, normalize
from prikaz import clock

PLACEHOLDER = "Заклучокот ќе се додаде по рачната проверка"
MODELS = {
    "whisper-large-v3-turbo-mk": ("Whisper large-v3-turbo (mk)",
                                  "openai/whisper-large-v3-turbo + LoRA vezilka-ai/vezilka-whisper-large-v3-turbo-mk-lora",
                                  "голем модел, најбавен"),
    "moonshine-base-mk": ("Moonshine base (mk)", "vezilka-ai/vezilka-moonshine-base-mk",
                          "среден модел"),
    "moonshine-tiny-mk": ("Moonshine tiny (mk)", "vezilka-ai/vezilka-moonshine-tiny-mk-lr5e-4",
                          "најмал и најбрз модел"),
}

pdfmetrics.registerFont(TTFont("DejaVu", os.path.join(CODE_DIR, "fonts", "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", os.path.join(CODE_DIR, "fonts", "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold")

BODY = ParagraphStyle("body", fontName="DejaVu", fontSize=10, leading=14, alignment=TA_LEFT,
                      spaceAfter=6)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10, spaceAfter=0)
H1 = ParagraphStyle("h1", parent=BODY, fontName="DejaVu-Bold", fontSize=17, leading=22, spaceAfter=10)
H2 = ParagraphStyle("h2", parent=BODY, fontName="DejaVu-Bold", fontSize=12.5, leading=16,
                    spaceBefore=10, spaceAfter=6)
NOTE = ParagraphStyle("note", parent=BODY, backColor=colors.HexColor("#fff4d6"),
                      borderColor=colors.HexColor("#e8c766"), borderWidth=0.5, borderPadding=5,
                      spaceBefore=4, spaceAfter=10)


def f3(x):
    return f"{x:.3f}".replace(".", ",")


def f1(x):
    return f"{x:.1f}".replace(".", ",")


def pct(x):
    return f"{x * 100:.1f} %".replace(".", ",")


HEAD = ParagraphStyle("head", fontName="DejaVu-Bold", fontSize=8, leading=10)


def table(rows, widths, header=True):
    if header:
        rows = [[Paragraph(str(c), HEAD) for c in rows[0]]] + rows[1:]
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [("FONTNAME", (0, 0), (-1, -1), "DejaVu"), ("FONTSIZE", (0, 0), (-1, -1), 8),
             ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c5ccd8")),
             ("VALIGN", (0, 0), (-1, -1), "TOP")]
    if header:
        style += [("FONTNAME", (0, 0), (-1, 0), "DejaVu-Bold"),
                  ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dde4ee"))]
    t.setStyle(TableStyle(style))
    return t


def p(text, style=SMALL):
    return Paragraph(text, style)


def conclusion() -> str:
    path = os.path.join(ROOT, "zakluchok.txt")
    text = open(path, encoding="utf-8").read().strip() if os.path.exists(path) else ""
    return text or PLACEHOLDER


def build(data: dict, out: str) -> None:
    videos, rows, totals, machine = data["videos"], data["rows"], data["totals"], data["machine"]
    s = []
    s.append(Paragraph("Споредба на три модели за препознавање говор на македонски", H1))
    s.append(Paragraph(f"<b>{data['cc_note']}.</b> Титловите од YouTube се направени автоматски и "
                       "никој уште не ги проверил рачно. Затоа бројките подолу покажуваат колку моделите се "
                       "согласуваат со CC, а не колку се точни.", NOTE))

    s.append(Paragraph("1. Цел", H2))
    s.append(Paragraph("Сакаме да видиме кој од трите модели во апликацијата најдобро го претвора "
                       "македонскиот говор во текст и колку е брз. Секој модел го пуштаме на истите делови "
                       "од видеа и неговиот текст го споредуваме со автоматските титлови (CC) од YouTube.", BODY))

    s.append(Paragraph("2. Видеа", H2))
    n = len(videos)
    total_sec = sum(v["clip_sec"] for v in videos)
    s.append(Paragraph(f"Користиме делови од {n} видеа (по еден дел од секое), вкупно {f1(total_sec)} секунди звук. "
                       "„Покриеност“ значи колкав дел од звукот е во сегментите што моделите ги слушаат; "
                       "остатокот (тишина, многу кратки звуци, преклопен говор) не се транскрибира.", BODY))
    vrows = [["Бр.", "Видео и линк", "Дел (од–до)", "Должина", "Покриеност", "Секунди по говорник"]]
    for v in videos:
        link = f"{v['url']}&t={int(v['start'])}s"
        short = f"youtu.be/{v['url'].split('v=')[1]}?t={int(v['start'])}"
        vrows.append([v["id"], p(f'{v["title"]}<br/><link href="{link}" color="blue">{short}</link>'),
                      f"{clock(v['start'])}–{clock(v['end'])}".replace(".", ","),
                      f"{f1(v['clip_sec'])} s", pct(v["coverage"]),
                      " / ".join(f1(x) for x in v["speaker_sec"])])
    s.append(table(vrows, [1.0 * cm, 5.2 * cm, 3.3 * cm, 2.0 * cm, 2.6 * cm, 3.1 * cm]))
    s.append(Spacer(1, 4))
    s.append(Paragraph("„Секунди по говорник“: колку зборува секој од двата говорника во сегментите од "
                       "pyannote, прво оној што зборува повеќе. Линкот го отвора видеото на почетокот на делот.",
                       SMALL))

    s.append(Paragraph("3. Модели", H2))
    mrows = [["Модел", "Од каде е", "Опис"]]
    for name, (label, repo, desc) in MODELS.items():
        mrows.append([p(label), p(repo), p(desc)])
    s.append(table(mrows, [4 * cm, 9.5 * cm, 3.7 * cm]))
    s.append(Spacer(1, 4))
    s.append(Paragraph("Трите модели се дотренирани за македонски. LLM-корекцијата од апликацијата "
                       "е исклучена, за да се мери само моделот.", BODY))

    s.append(Paragraph("4. Мерки", H2))
    ex_ref, ex_hyp = "Добар ден на сите гледачи.", "добар ден сите гледачи денес"
    ex = evaluate(ex_ref, ex_hyp, seconds=5.0, audio_sec=10.0)
    s.append(Paragraph(
        "Пред мерењето двата текста (CC и моделот) се средуваат исто: сè со мали букви, без "
        "интерпункција и без ознаки како [музика]. Потоа се бројат грешките:", BODY))
    for line in [
        "<b>Заменет збор</b> — моделот напишал друг збор на местото на зборот од CC.",
        "<b>Испуштен збор</b> — зборот е во CC, но моделот го нема.",
        "<b>Додаден збор</b> — моделот напишал збор што го нема во CC.",
        "<b>WER</b> (грешки по зборови) = (заменети + испуштени + додадени) / број на зборови во CC. "
        "0 значи без разлика. Може да биде и над 1 ако моделот додава многу.",
        "<b>CER</b> (грешки по букви) — исто, но се бројат букви. Блага грешка како „сите“/„сита“ "
        "е цел збор за WER, а само една буква за CER.",
        "<b>RTF</b> = време на обработка / должина на звукот. RTF 0,5 значи дека една минута звук "
        "се обработува за пола минута. <b>Време за 1 минута видео</b> = RTF · 60 секунди.",
        "<b>Скор</b> = 0,70·(1−WER) + 0,25·(1−CER) + 0,05·1/(1+RTF). Повисок скор е подобро. "
        "Точноста (WER и CER) тежи 95 %, а брзината 5 %.",
    ]:
        s.append(Paragraph("• " + line, BODY))
    s.append(Paragraph(
        f"<b>Пример</b> (измислен, само за објаснување). CC: „{ex_ref}“, модел: „{ex_hyp}“. "
        f"По средувањето CC е „{normalize(ex_ref)}“ ({ex['ref_words']} збора). Моделот го испуштил "
        f"„на“ и додал „денес“: заменети {ex['sub']}, испуштени {ex['del']}, додадени {ex['ins']}, "
        f"WER = ({ex['sub']}+{ex['del']}+{ex['ins']})/{ex['ref_words']} = {f3(ex['wer'])}, "
        f"CER = {f3(ex['cer'])}. Ако обработката траела 5 s за 10 s звук, RTF = {f3(ex['rtf'])} и "
        f"скорот е {f3(ex['score'])}.", BODY))

    s.append(Paragraph("5. Постапка", H2))
    for line in [
        "Од секое видео со yt-dlp и ffmpeg го зедовме само делот од videos.csv: звук 16 kHz моно и "
        "автоматските македонски титлови (mk-orig). Од титловите ги зедовме само зборовите што се "
        "изговорени во тој дел, без повторувања и без ознаката >>.",
        "Звукот го делиме на сегменти со pyannote, исто како апликацијата. Сегментите се прават еднаш и "
        "истите се користат за сите три модели.",
        "Деловите се избрани со истите правила за сите видеа (1–3 минути, од смена на говорник до крај "
        "на реченица, без музика и без долга тишина) и така што pyannote да најде 2 говорника, а вториот "
        "да зборува барем 10 секунди. Кај 4 видеа првиот избран дел не го исполнуваше тоа: кај 01 е "
        "земен друг дел од истото видео, а 02, 08 и 09 се заменети со други видеа.",
        "Моделите се пуштаат во worker-контејнерот на апликацијата, со нејзините функции, еден по еден. "
        "Вчитувањето на моделот не се брои во времето. Пред мерењето секој модел еднаш се пушта на краток "
        "дел (2 s), исто без да се брои, за првото пуштање да не го расипе времето.",
        "Оригиналниот текст од секој модел е зачуван во transkripti/, а бројките во rezultati.xlsx.",
    ]:
        s.append(Paragraph("• " + line, BODY))

    s.append(Paragraph("Компјутер", H2))
    s.append(Paragraph("RTF зависи од компјутерот. Мерено е на:", BODY))
    mach = [["Процесор", machine.get("cpu", "?")],
            ["Јадра / RAM", f"{machine.get('cpu_cores', '?')} јадра, {machine.get('ram_gb', '?')} GB"],
            ["Систем", f"macOS {machine.get('macos', '?')}, Docker {machine.get('docker', '?')}"],
            ["Docker", f"{machine.get('docker_cpus', '?')} CPU, {machine.get('docker_mem_gb', '?')} GB меморија"],
            ["Модели", f"само CPU, PyTorch {machine.get('torch', '?')}, {machine.get('torch_threads', '?')} нишки, "
                       f"Whisper beams = {machine.get('whisper_num_beams', '?')}"],
            ["Датум", machine.get("date", "?")]]
    s.append(table([[a, p(b)] for a, b in mach], [3.5 * cm, 13.7 * cm], header=False))

    s.append(Paragraph("6. Резултати", H2))
    s.append(Paragraph("Вкупно за сите видеа. WER и CER се сметани преку сите зборови и букви заедно; "
                       "RTF = вкупно време / вкупна должина на звукот. Просекот по видео е даден дополнително.",
                       BODY))
    trows = [["Модел", "WER", "CER", "Зам.", "Исп.", "Дод.", "RTF", "1 мин. видео", "Скор", "WER просек"]]
    for m, t in totals.items():
        trows.append([p(MODELS[m][0]), f3(t["wer"]), f3(t["cer"]), t["sub"], t["del"], t["ins"],
                      f3(t["rtf"]), f"{f1(t['sec_per_min'])} s", f3(t["score"]), f3(t["wer_mean"])])
    s.append(table(trows, [3.3 * cm] + [1.45 * cm] * 8 + [2.3 * cm]))
    s.append(Spacer(1, 8))
    s.append(Paragraph("Зам. = заменети, Исп. = испуштени, Дод. = додадени зборови. "
                       "„1 мин. видео“ = колку секунди му требаат на моделот за 1 минута видео.", SMALL))
    s.append(Spacer(1, 8))
    s.append(Paragraph("<b>Колку тежи брзината.</b> Главната формула и дава 5 % на брзината. Табелата "
                       "покажува кој модел би бил прв ако брзината тежи помалку или повеќе. Во редовите "
                       "0–40 % WER и CER го делат остатокот во однос 5:2; редот 5 % (задебелен) е главната "
                       "формула, со истиот скор како погоре. Скорот е со 4 децимали, бидејќи разликите се "
                       "понекогаш многу мали.", BODY))
    wrows = [["Брзина", "WER / CER"] + [MODELS[m][0] for m in totals] + ["Прв"]]
    kinds = {"glavna": " (главна)", "prvichna": " (првична)"}
    main_rows = []
    for r in data["weights"]:
        bold = (lambda x: f"<b>{x}</b>") if r["main"] else (lambda x: x)
        wrows.append([p(bold(f"{r['speed'] * 100:g} %{kinds.get(r['kind'], '')}".replace(".", ","))),
                      f"{f3(r['wer_weight'])} / {f3(r['cer_weight'])}"] +
                     [f"{r['scores'][m]:.4f}".replace(".", ",") for m in totals] +
                     [p(bold(MODELS[r["first"]][0]))])
        if r["main"]:
            main_rows.append(len(wrows) - 1)
    wt = table(wrows, [2.2 * cm, 2.6 * cm] + [2.9 * cm] * len(totals) + [3.7 * cm])
    for i in main_rows:
        wt.setStyle(TableStyle([("FONTNAME", (0, i), (-1, i), "DejaVu-Bold"),
                                ("BACKGROUND", (0, i), (-1, i), colors.HexColor("#fff4d6"))]))
    s.append(wt)
    s.append(Spacer(1, 6))
    s.append(Paragraph(PRVICHNO, BODY))
    failed = data.get("errors", []) + [{"id": v, "chekor": "мерење", "model": "", "greshka": "нема сите фајлови"}
                                       for v in data.get("missing", [])]
    s.append(Spacer(1, 8))
    if failed:
        s.append(Paragraph("<b>Неуспешни:</b> " + "; ".join(
            f"{e['id']} {e['model']} ({e['chekor']}): {e['greshka']}" for e in failed), BODY))
    else:
        s.append(Paragraph("Сите видеа и сите модели успешно се обработени.", BODY))
    s.append(Spacer(1, 8))
    s.append(Paragraph("По видео:", BODY))
    prows = [["Видео", "Модел", "WER", "CER", "Зам.", "Исп.", "Дод.", "RTF", "1 мин. видео", "Скор"]]
    for r in rows:
        prows.append([r["id"], p(MODELS[r["model"]][0]), f3(r["wer"]), f3(r["cer"]), r["sub"], r["del"],
                      r["ins"], f3(r["rtf"]), f"{f1(r['sec_per_min'])} s", f3(r["score"])])
    s.append(table(prows, [1.6 * cm, 3.8 * cm] + [1.475 * cm] * 8))

    s.append(Paragraph("7. Ограничувања", H2))
    for line in [
        f"<b>{data['cc_note']}.</b> CC е автоматски и има грешки. Кога CC греши, точен модел добива "
        "грешка што не е негова. Затоа WER тука значи „колку се разликува од CC“, а не „колку е погрешен“.",
        "Испуштените поштапалки како „а“ и „е“ се бројат како грешка: CC често ги пишува, а моделите "
        "понекогаш не.",
        "Деловите се избрани така што pyannote да најде 2 говорника. Тоа не е случаен избор, па "
        "резултатите важат за разговори каде што pyannote ги разликува говорниците.",
        "Броевите не се претвораат: ако CC напише „2“, а моделот „два“, тоа се брои како грешка.",
        "Во видео 05 има и српски зборови, а моделите се дотренирани за македонски.",
        "Делот од звукот што pyannote не го става во сегмент (види „Покриеност“) моделите воопшто не го "
        "слушаат, па зборовите од CC од тие места се бројат како испуштени.",
        "Зборовите од CC се избираат според времето на почетокот на зборот, па на самите граници "
        "може да има по еден збор повеќе или помалку.",
        f"Мерено е на {n} кратки делови од видеа. Тоа е мал примерок.",
        "RTF важи само за компјутерот опишан погоре и за модели што работат на CPU.",
    ]:
        s.append(Paragraph("• " + line, BODY))

    s.append(Paragraph("8. Заклучок", H2))
    for para in conclusion().split("\n\n"):
        s.append(Paragraph(para.replace("\n", "<br/>"), BODY))

    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=1.9 * cm, rightMargin=1.9 * cm,
                            topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                            title="Споредба на модели за македонски говор", author="benchmark")
    doc.build(s)


def main():
    with open(os.path.join(ROOT, "rezultati.json"), encoding="utf-8") as f:
        data = json.load(f)
    out = os.path.join(ROOT, "izveshtaj.pdf")
    build(data, out)
    print(out)


if __name__ == "__main__":
    main()
