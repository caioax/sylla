"""A .lrc file next to the audio file that is playing (song.mp3 -> song.lrc).
Only works for players that report a file:// URL (mpv, VLC, Rhythmbox...)."""
import os
import urllib.parse

from ..lrc import TIME_TAG

NAME = "local"


def lrc_path(url):
    """song.lrc next to the file in a file:// URL, or None."""
    if not url or not url.startswith("file://"):
        return None
    audio = urllib.parse.unquote(urllib.parse.urlparse(url).path)
    stem = os.path.splitext(audio)[0]
    for ext in (".lrc", ".LRC"):
        if os.path.isfile(stem + ext):
            return stem + ext
    return None


def find(query):
    path = lrc_path(query.url)
    if not path:
        return None
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    except OSError:
        return None
    return text if TIME_TAG.search(text) else None  # unsynced lyrics can't be shown
