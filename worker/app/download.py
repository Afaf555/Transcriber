"""Video from a link (YouTube, YouTube Shorts, TikTok) with yt-dlp, in the worker's own
download queue. After the download the video goes to the normal processing queue."""
import glob
import logging
import os
import re

from . import config

log = logging.getLogger(__name__)


class LinkError(Exception):
    """A link we refuse on purpose; the message is shown to the user as is."""


def _minutes(sec: float) -> str:
    m, s = divmod(int(round(sec)), 60)
    return f"{m}:{s:02d} мин."


def check_duration(sec) -> None:
    if sec and sec > config.MAX_VIDEO_SEC + 0.5:
        raise LinkError(f"Видеото трае {_minutes(sec)}, а дозволено е најмногу "
                        f"{config.MAX_VIDEO_SEC // 60} минути.")


def check_info(info: dict) -> None:
    """Refuse playlists, live streams and videos longer than MAX_VIDEO_SEC (before downloading)."""
    if info.get("_type") in ("playlist", "multi_video") or info.get("entries") is not None:
        raise LinkError("Линкот е плејлиста. Внеси линк од едно видео.")
    if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
        raise LinkError("Видеата во живо не се поддржани.")
    check_duration(info.get("duration"))


# first match wins: "Private video. Sign in if ..." must be "private", not "sign in"
_MESSAGES = [
    (("private video", "this video is private", "video is private", "account is private"),
     "Видеото е приватно и не може да се симне."),
    (("not a bot",),
     "YouTube бара потврда дека не сте робот. Обиди се повторно подоцна."),
    (("confirm your age", "age-restricted", "age restricted", "inappropriate for some users",
      "login required", "log in", "sign in", "cookies", "members-only", "join this channel"),
     "Видеото бара најава (на пр. возрасна граница или само за членови), па не може да се симне."),
    (("unsupported url",),
     "Линкот не е поддржан. Дозволени се YouTube, YouTube Shorts и TikTok."),
    (("unavailable", "not available", "has been removed", "been terminated",
      "does not exist", "no longer available", "unable to find video", "http error 404"),
     "Видеото не е достапно (избришано, блокирано или не постои)."),
    (("max-filesize", "max_filesize", "file is larger"),
     "Видеото е преголемо (над 500 MB)."),
    (("timed out", "connection", "network is unreachable", "name resolution",
      "temporary failure"),
     "Не може да се поврзе со страницата. Обиди се повторно."),
]


def friendly_error(text: str) -> str:
    """yt-dlp error -> short message in Macedonian."""
    low = text.lower()
    for keys, message in _MESSAGES:
        if any(k in low for k in keys):
            return message
    short = re.sub(r"\x1b\[[0-9;]*m", "", text).replace("ERROR:", "").strip()
    return ("Видеото не може да се симне: " + short)[:300]


def _remove_partial(base: str) -> None:
    for path in glob.glob(glob.escape(base) + ".*"):
        try:
            os.remove(path)
        except OSError:
            pass


def fetch(video_id: int, url: str, output_path: str, on_done) -> None:
    """Download, then on_done(video_id, path) puts the video in the processing queue."""
    import yt_dlp
    from .audio import probe_video
    from .pipeline import report

    base = os.path.splitext(output_path)[0]
    last = {"pct": -10}

    def hook(d):
        if d.get("status") != "downloading":
            return
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if not total:
            return
        pct = min(100, int(100 * d.get("downloaded_bytes", 0) / total)) // 10 * 10
        if pct >= last["pct"] + 10:
            last["pct"] = pct
            report(video_id, "DOWNLOADING", pct * 4 // 100, f"Симнување {pct} %")

    options = {
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080][ext=mp4]/bv*[height<=1080]+ba/b",
        "merge_output_format": "mp4",
        "outtmpl": base + ".%(ext)s",
        "max_filesize": 500 * 1024 * 1024,
        "socket_timeout": 30,
        "retries": 3,
        "progress_hooks": [hook],
    }
    try:
        report(video_id, "DOWNLOADING", 0, "Читање на податоците за видеото")
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
            title = (info.get("title") or info.get("description") or "").strip()[:200] or None
            report(video_id, "DOWNLOADING", 0, "Симнување", title=title)  # name in the table first
            check_info(info)
            last["pct"] = -10
            ydl.process_ie_result(info, download=True)
        files = sorted(glob.glob(glob.escape(base) + ".*"),
                       key=lambda p: (not p.endswith(".mp4"), p))
        if not files:
            raise LinkError("Видеото не може да се симне: нема симнат фајл.")
        path = files[0]
        check_duration(probe_video(path)["duration"])  # when the site did not give a duration
        log.info("Video %s downloaded: %s", video_id, path)
        report(video_id, "QUEUED", 4, "Чека во редица", inputPath=path, title=title)
        on_done(video_id, path)
    except Exception as e:  # noqa: BLE001 - every failure must end as FAILED with a message
        message = str(e) if isinstance(e, LinkError) else friendly_error(str(e))
        log.warning("Video %s download failed: %s", video_id, e)
        _remove_partial(base)
        report(video_id, "FAILED", 100, message)
