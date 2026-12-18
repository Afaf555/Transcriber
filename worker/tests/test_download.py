"""Proverki za linkovite bez mrezha:  PYTHONPATH=worker python -m pytest worker/tests"""
import pytest

from app.download import LinkError, check_info, friendly_error


@pytest.mark.parametrize("text, start", [
    ("ERROR: [youtube] abc: Private video. Sign in if you've been granted access to this video",
     "Видеото е приватно"),
    ("ERROR: [youtube] abc: Sign in to confirm you're not a bot.", "YouTube бара потврда"),
    ("ERROR: [youtube] abc: Sign in to confirm your age. This video may be inappropriate for some users.",
     "Видеото бара најава"),
    ("ERROR: [TikTok] 123: This post may not be comfortable for some audiences. Log in for access.",
     "Видеото бара најава"),
    ("ERROR: [youtube] abc: Video unavailable. This video has been removed by the uploader",
     "Видеото не е достапно"),
    ("ERROR: [TikTok] 123: Video not available, status code 10204", "Видеото не е достапно"),
    ("ERROR: [youtube] xxxxxxxxxx0: This video is unavailable", "Видеото не е достапно"),
    ("ERROR: Unsupported URL: https://example.com/x", "Линкот не е поддржан"),
    ("ERROR: Unable to download webpage: <urlopen error timed out>", "Не може да се поврзе"),
    ("ERROR: something strange happened", "Видеото не може да се симне: something strange"),
])
def test_friendly_error(text, start):
    assert friendly_error(text).startswith(start)


def test_check_info_ok():
    check_info({"_type": "video", "duration": 299.6, "live_status": "not_live"})
    check_info({"title": "без должина"})  # TikTok sometimes; ffprobe checks after download


@pytest.mark.parametrize("info, start", [
    ({"_type": "playlist", "entries": []}, "Линкот е плејлиста"),
    ({"is_live": True}, "Видеата во живо"),
    ({"duration": 301}, "Видеото трае 5:01 мин., а дозволено е најмногу 5 минути."),
    ({"duration": 3661}, "Видеото трае 61:01 мин."),
])
def test_check_info_refuses(info, start):
    with pytest.raises(LinkError) as e:
        check_info(info)
    assert str(e.value).startswith(start)
