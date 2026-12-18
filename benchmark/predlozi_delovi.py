"""Predlaga celi razgovorni delovi spored YouTube titlovite (mk-orig).

Pravilo (isto za site videa):
  - delot trae 1-3 minuti, kolku shto trae razgovorot
  - pochnuva koga govornik pochnuva da zboruva i zavrshuva na kraj od recenica,
    pred da prodolzhi drugiot (oznaka >> vo titlovite)
  - zboruvaat barem dvajca, nema muzika i nema tishina podolga od 3 sekundi
  - prednost imaat delovite so prashanje, najblisku do sredinata
Ne simnuva video, samo titlovi. Treba: yt-dlp
"""
import csv
import glob
import json
import os
import re
import subprocess
import tempfile

VIDEOS = [
    ("01", "NZ-6eDfHamw", "da", "Ana Durlovski"),
    ("02", "WjKrjsEjEaY", "da", "Zdravo Makedonijo"),
    ("03", "bxf1HeFOjEk", "da", "Vlatko Lozanoski"),
    ("04", "3Ng_7o5KAh8", "da", "Kako si - Elena Djebr"),
    ("05", "o4McEgi9ack", "da", "Toma Fila"),
    ("06", "e9KGOHTUWfA", "ne", "Kaliopi"),
    ("07", "q-2sSZoOEZs", "ne", "Dimche Ackov"),
    ("08", "JiAASC_rIj8", "ne", "Aleksandar Glajs"),
    ("09", "i4draNdrhlQ", "ne", "Marija vo Amerika"),
    ("10", "p47dn2--2yQ", "ne", "Vlado Dojcinoski"),
]
OUT = "videos.csv"
MIN_LEN, MAX_LEN = 60, 180     # sekundi
MIN_WORDS = 80
MAX_GAP = 3.0                  # najdolga dozvolena tishina
PAUSE = 0.6                    # barem tolku pauza na mestoto na sechenje


def download(video_id, folder):
    """Gi zema samo titlovite. Vraka pateka do fajlot ili None."""
    result = subprocess.run(
        ["yt-dlp", "--skip-download", "--write-subs", "--write-auto-subs",
         "--sub-langs", "mk-orig", "--sub-format", "json3", "--no-warnings",
         "-o", os.path.join(folder, "%(id)s.%(ext)s"),
         f"https://www.youtube.com/watch?v={video_id}"],
        capture_output=True, text=True)
    files = glob.glob(os.path.join(glob.escape(folder), f"{video_id}*.json3"))
    if not files:
        lines = (result.stderr or "").strip().splitlines()
        print("   yt-dlp:", lines[-1] if lines else "nema mk-orig titlovi")
    return files[0] if files else None


def read_words(path):
    """Lista od (vreme vo sekundi, zbor)."""
    with open(path, encoding="utf-8") as f:
        events = json.load(f).get("events", [])
    words = []
    for e in events:
        for s in e.get("segs") or []:
            t = (e.get("tStartMs", 0) + s.get("tOffsetMs", 0)) / 1000
            # [muzika] ostanuva kako eden zbor
            for w in re.findall(r"\[[^\]]*\]|\S+", s.get("utf8", "")):
                words.append((t, w))
    return sorted(words, key=lambda x: x[0])


def candidates(words):
    """Celi razmeni: od pochetok na eden govornik do kraj na drug."""
    if not words:
        return []
    total = words[-1][0]

    def ends_sentence(i):      # zborot pred i zavrshuva recenica
        return i > 0 and words[i - 1][1].rstrip('"”“').endswith((".", "?", "!"))

    def pause(i):              # rastojanie megu zborot pred i i zborot i
        return words[i][0] - words[i - 1][0]

    turns = [i for i in range(1, len(words)) if words[i][1].startswith(">>") and ends_sentence(i)]
    sentences = [i for i in range(1, len(words)) if ends_sentence(i) and pause(i) >= PAUSE]
    found = []
    # prvo smena na govornik; ako nema dovolno takvi mesta, kraj na recenica
    for level, cuts in enumerate((turns, sentences)):
        for x, a in enumerate(cuts):
            begin = words[a][0]
            if total > 300 and not 0.10 * total <= begin <= 0.90 * total:
                continue
            for b in cuts[x + 1:]:
                length = words[b][0] - begin
                if length > MAX_LEN:
                    break
                if length < MIN_LEN:
                    continue
                part = words[a:b]
                texts = [w for _, w in part]
                spoken = [w for w in texts if not w.startswith("[") and w.strip(">")]
                gap = max(words[k + 1][0] - words[k][0] for k in range(a, b))
                if len(spoken) < MIN_WORDS or gap > MAX_GAP or any(w.startswith("[") for w in texts):
                    continue
                changes = sum(w.startswith(">>") for w in texts)
                if level == 0 and changes < 2:
                    continue   # mora da zboruvaat barem dvajca
                question = any(w.endswith("?") for w in texts[:60])
                clean = pause(a) >= PAUSE and pause(b) >= PAUSE
                found.append((level, not question, not clean,
                              abs(begin + length / 2 - total / 2), length,
                              max(0, begin - 0.2), words[b][0] - 0.1, " ".join(texts)))
    return [c[5:] for c in sorted(found)]


def spaced(items, count=3, distance=120):
    """Prvite nekolku predlozi shto se barem 2 minuti razdaleceni."""
    chosen = []
    for c in items:
        if all(abs(c[0] - d[0]) >= distance for d in chosen):
            chosen.append(c)
        if len(chosen) == count:
            break
    return chosen


def clock(sec):
    """Na desetinka od sekunda, za da ne se preseche zbor."""
    t = int(round(sec * 10))
    h, m, r = t // 36000, t % 36000 // 600, t % 600
    tail = f"{m:02d}:{r // 10:02d}.{r % 10}"
    return f"{h}:{tail}" if h else tail


def main():
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        for number, video_id, verified, name in VIDEOS:
            url = f"https://www.youtube.com/watch?v={video_id}"
            print(f"\n=== {number} {name}")
            path = download(video_id, folder)
            options = spaced(candidates(read_words(path))) if path else []
            if not options:
                print("   NEMA PREDLOG - izberi rachno")
            for k, (start, end, text) in enumerate(options):
                label = "PREDLOG" if k == 0 else "rezerva"
                print(f"   {label}: {clock(start)}-{clock(end)} ({int(end - start)} s)  {url}&t={int(start)}s")
                if k == 0:
                    print(f"      pochnuva:  {text[:80]}...")
                    print(f"      zavrshuva: ...{text[-80:]}")
                    print(f"      smeni na govornik: {text.count('>>')}")
            start, end = (clock(options[0][0]), clock(options[0][1])) if options else ("", "")
            rows.append([number, url, start, end, "auto", verified, name])

    if os.path.exists(OUT):
        os.replace(OUT, OUT + ".staro")
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "url", "start", "end", "cc", "verified", "zabeleshka"])
        w.writerows(rows)
    print(f"\nZachuvano vo {os.path.abspath(OUT)}")


if __name__ == "__main__":
    main()
