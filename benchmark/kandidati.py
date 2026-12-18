"""Bara drugi delovi od isto video za videata shto ne go ispolnuvaat uslovot
(2 govornika posle build_segments, vtoriot >= 10 s).

Pravilata za delovite se od predlozi_delovi.py (1-3 min, kraj na recenica, bez muzika,
bez tishina > 3 s), samo delovi shto pochnuvaat na smena na govornik (>>).
videos.csv NE se menuva.

    python kandidati.py simni 01 02 08 09   # CC + zvuk za kandidatite -> kandidati/audio/
    (pyannote vo kontejnerot: diar_check.py /benchmark/kandidati/audio /benchmark/kandidati/diar)
    python kandidati.py pokazhi             # najmnogu 2 dela po video shto go ispolnuvaat uslovot
"""
import glob
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import predlozi_delovi as pd  # samo funkciite; main() ne se povikuva
from common import ROOT, read_videos
from download import download_audio

DIR = os.path.join(ROOT, "kandidati")
PER_VIDEO = 6  # kolku nepreklopeni kandidati se proveruvaat po video


def clip_name(vid, start, end):
    return f"{vid}_{start:.1f}_{end:.1f}"


def find(video):
    os.makedirs(os.path.join(DIR, "cc"), exist_ok=True)
    yid = video["url"].split("v=")[1]
    path = os.path.join(DIR, "cc", f"{yid}.mk-orig.json3")
    if not os.path.exists(path):
        path = pd.download(yid, os.path.join(DIR, "cc"))
    chosen = []
    for start, end, text in pd.candidates(pd.read_words(path)):
        start, end = round(start, 1), round(end, 1)
        if not text.startswith(">>"):
            continue  # mora da pochnuva na smena na govornik
        if start < video["end"] - 0.5 and end > video["start"] + 0.5:
            continue  # se preklopuva so postoechkiot del (do 0.5 s e dozvoleno)
        if any(start < e and end > s for s, e in chosen):
            continue
        chosen.append((start, end))
        if len(chosen) == PER_VIDEO:
            break
    return chosen


def simni(ids):
    videos = {v["id"]: v for v in read_videos()}
    jobs = []
    plan_path = os.path.join(DIR, "plan.json")
    plan = json.load(open(plan_path)) if os.path.exists(plan_path) else {}
    for vid in ids:
        v = videos[vid]
        plan[vid] = find(v)
        print(vid, "kandidati:", plan[vid])
        for s, e in plan[vid]:
            out = os.path.join(DIR, "audio", clip_name(vid, s, e) + ".flac")
            jobs.append(({"id": vid, "url": v["url"], "start": s, "end": e}, out))
    os.makedirs(os.path.join(DIR, "audio"), exist_ok=True)
    with open(os.path.join(DIR, "plan.json"), "w") as f:
        json.dump(plan, f, indent=1)
    with ThreadPoolExecutor(4) as pool:
        for _ in pool.map(lambda j: download_audio(*j), jobs):
            pass


def clock(sec):
    return pd.clock(sec)


def app_busy() -> bool:
    out = subprocess.run(
        ["docker", "exec", "transcriber-db-1", "psql", "-U", "reels", "-d", "reels", "-tAc",
         "select count(*) from video_jobs where status not in ('FINISHED','FAILED','UPLOADED')"],
        capture_output=True, text=True).stdout.strip()
    return out != "0"


def prv(vid, url, max_tries=10):
    """Kandidatite po red, eden po eden (simni -> pyannote); zastanuva na prviot shto
    go ispolnuva uslovot. Rezultatot se dodava vo kandidati/novi.json."""
    yid = url.split("v=")[1]
    path = glob.glob(os.path.join(DIR, "cc", f"{glob.escape(yid)}*.json3"))[0]
    audio_dir, diar_dir = os.path.join(DIR, "novi", "audio"), os.path.join(DIR, "novi", "diar")
    os.makedirs(audio_dir, exist_ok=True)
    tried = []
    for start, end, text in pd.candidates(pd.read_words(path)):
        start, end = round(start, 1), round(end, 1)
        if not text.startswith(">>") or any(start < e and end > s for s, e in tried):
            continue
        if len(tried) == max_tries:
            break
        tried.append((start, end))
        name = clip_name(vid, start, end)
        download_audio({"id": vid, "url": url, "start": start, "end": end},
                       os.path.join(audio_dir, name + ".flac"))
        if app_busy():
            raise SystemExit("Aplikacijata obrabotuva video, prekinuvam.")
        subprocess.run(["docker", "compose", "run", "--rm", "-e", "LLM_MODEL=", "-v",
                        f"{ROOT}:/benchmark", "worker", "python", "/benchmark/diar_check.py",
                        "/benchmark/kandidati/novi/audio", "/benchmark/kandidati/novi/diar"],
                       cwd=os.path.dirname(ROOT), check=True, capture_output=True)
        d = json.load(open(os.path.join(diar_dir, name + ".json")))
        print(f"  {clock(start)}-{clock(end)} posle {d['speakers']} {d['sec']} smeni {d['changes']} "
              f"ok={d['ok']}", flush=True)
        if d["ok"]:
            res_path = os.path.join(DIR, "novi.json")
            res = json.load(open(res_path)) if os.path.exists(res_path) else {}
            res[vid] = {"url": url, "start": start, "end": end, "tried": tried}
            json.dump(res, open(res_path, "w"), indent=1)
            return start, end
    print(f"  {vid}: nitu eden od {len(tried)} kandidati ne go ispolnuva uslovot")
    return None


def pokazhi():
    videos = {v["id"]: v for v in read_videos()}
    with open(os.path.join(DIR, "plan.json")) as f:
        plan = json.load(f)
    for vid, parts in plan.items():
        url = videos[vid]["url"]
        print(f"\n{vid} {videos[vid]['zabeleshka']}")
        good = 0
        for s, e in parts:
            p = os.path.join(DIR, "diar", clip_name(vid, s, e) + ".json")
            if not os.path.exists(p):
                print(f"   {clock(s)}-{clock(e)}  (nema pyannote)")
                continue
            d = json.load(open(p))
            mark = "OK " if d["ok"] and good < 2 else ("ok " if d["ok"] else "-- ")
            good += d["ok"]
            print(f"   {mark}{clock(s)}-{clock(e)} ({e - s:.0f} s) surovo {d['raw_speakers']}, "
                  f"posle {d['speakers']} {d['sec']} smeni {d['changes']}  {url}&t={int(s)}s")


if __name__ == "__main__":
    if sys.argv[1] == "simni":
        simni(sys.argv[2:])
    elif sys.argv[1] == "prv":
        prv(sys.argv[2], sys.argv[3])
    else:
        pokazhi()
