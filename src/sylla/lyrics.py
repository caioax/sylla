"""Finds the lyrics of a song: cache first, then each provider in order."""
import hashlib
import os
import re
import threading
import time

from .lrc import build_words, parse_lrc
from .net import Offline
from .providers import Query, local, lrclib, netease

# a .lrc next to the audio file wins and is never cached (the user may edit it)
LOCAL = (local,)
# online: per-word timing first, per-line as the fallback
PROVIDERS = (netease, lrclib)

JUNK = re.compile(r"\s*[\(\[][^\)\]]*(official|video|audio|lyric|letra|visualizer|"
                  r"clipe|remaster|hd|4k|mv|live|ao vivo)[^\)\]]*[\)\]]", re.I)
DASH = re.compile(r"\s+[-–—]\s+")


def cache_dir():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(base, "sylla")


def clean_title(t):
    """Drops YouTube noise like "(Official Video)" or "| Channel"."""
    t = JUNK.sub("", t)
    t = re.split(r"\s+\|\s+", t)[0]
    return t.strip()


def clean_artist(a):
    """Drops "- Topic", "VEVO" and "Official" from channel names."""
    return re.sub(r"\s*-\s*Topic$|VEVO$|\s*Official$", "", a, flags=re.I).strip()


def make_query(artist, title, length, url=""):
    """What the providers search with, including (artist, track) guesses."""
    a, t = clean_artist(artist), clean_title(title)
    pairs = []
    parts = DASH.split(t, maxsplit=1)
    if len(parts) == 2:  # YouTube: "Artist - Song"
        pairs.append((parts[0], parts[1]))
    if a:
        pairs.append((a, t))
    return Query(artist, title, length or 0.0, a, t, tuple(pairs), url or "")


def search(query, providers=PROVIDERS):
    """The first provider with lyrics wins. Raises Offline only when no
    provider could be reached at all."""
    offline = 0
    for provider in providers:
        try:
            lrc = provider.find(query)
        except Offline:
            offline += 1
            continue
        except Exception:  # a provider whose answers changed must not stop the others
            continue
        if lrc:
            return lrc
    if providers and offline == len(providers):
        raise Offline("no lyrics server could be reached")
    return None


def cache_path(artist, title):
    key = hashlib.md5(f"v2|{artist}|{title}".encode()).hexdigest()
    return os.path.join(cache_dir(), key + ".lrc")


def fetch_lyrics(artist, title, length, url=""):
    """LRC text for the song (per-word timing when possible), or None.
    Raises Offline when no lyrics server could be reached."""
    query = make_query(artist, title, length, url)
    lrc = search(query, LOCAL)
    if lrc:
        return lrc

    path = cache_path(artist, title)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if text:
            return text

    lrc = search(query)
    if lrc:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(lrc)
        except OSError:  # no cache (read-only home, full disk): still show them
            pass
    return lrc  # "not found" is NOT saved: the title may have been temporary


class LyricsLoader:
    """Fetches lyrics in the background so the screen never freezes."""

    # seconds before searching again for a song that failed, by reason
    RETRY_AFTER = {"missing": 120, "offline": 15}

    def __init__(self, fetch=fetch_lyrics):
        self.fetch = fetch
        self.results = {}  # song -> words list
        self.failed = {}   # song -> (time, "missing" or "offline")
        self.pending = set()

    def get(self, song, length, url=""):
        """Returns ("ok", words) / ("loading", None) / ("missing", None) /
        ("offline", None)."""
        if self.results.get(song):
            return "ok", self.results[song]
        if song in self.pending:
            return "loading", None
        if song in self.failed:
            when, why = self.failed[song]
            if time.monotonic() - when < self.RETRY_AFTER[why]:
                return why, None
        self.pending.add(song)
        threading.Thread(target=self._work, args=(song, length, url), daemon=True).start()
        return "loading", None

    def _work(self, song, length, url):
        words, why = [], "missing"
        try:
            lrc = self.fetch(song[0], song[1], length, url)
            words = build_words(parse_lrc(lrc)) if lrc else []
        except Offline:
            why = "offline"
        except Exception:  # never leave the song stuck in "loading"
            pass
        finally:
            if words:
                self.results[song] = words
                self.failed.pop(song, None)
            else:
                self.failed[song] = (time.monotonic(), why)
            self.pending.discard(song)
