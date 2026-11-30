"""lrclib.net: synced lyrics with per-line timing."""
import urllib.parse

from ..net import get_json

API = "https://lrclib.net/api"


def search(params):
    return get_json(f"{API}/search?" + urllib.parse.urlencode(params)) or []


def pick_best(results, length):
    """The synced lyrics whose duration is closest to the song's."""
    synced = [r for r in results if r.get("syncedLyrics")]
    if length:  # avoid picking a version with a very different duration
        close = [r for r in synced if abs((r.get("duration") or 0) - length) < 15]
        synced = close or synced
        synced.sort(key=lambda r: abs((r.get("duration") or 0) - length))
    return synced[0]["syncedLyrics"] if synced else None


def lyrics(attempts, length):
    """Tries each set of search params in order; the first hit wins."""
    for params in attempts:
        lrc = pick_best(search(params), length)
        if lrc:
            return lrc
    return None
