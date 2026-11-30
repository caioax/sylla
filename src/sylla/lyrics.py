"""Finds the lyrics of a song: cache first, then each provider in order."""
import hashlib
import os
import re
import threading
import time

from .lrc import build_words, parse_lrc
from .providers import lrclib, netease

CACHE_DIR = os.path.expanduser("~/.cache/sylla")
JUNK = re.compile(r"\s*[\(\[][^\)\]]*(official|video|audio|lyric|letra|visualizer|"
                  r"clipe|remaster|hd|4k|mv|live|ao vivo)[^\)\]]*[\)\]]", re.I)
DASH = re.compile(r"\s+[-–—]\s+")


def clean_title(t):
    """Drops YouTube noise like "(Official Video)" or "| Channel"."""
    t = JUNK.sub("", t)
    t = re.split(r"\s+\|\s+", t)[0]
    return t.strip()


def clean_artist(a):
    """Drops "- Topic", "VEVO" and "Official" from channel names."""
    return re.sub(r"\s*-\s*Topic$|VEVO$|\s*Official$", "", a, flags=re.I).strip()


def guesses(artist, title):
    """(artist, track) pairs to search for, best guess first."""
    a, t = clean_artist(artist), clean_title(title)
    pairs = []
    parts = DASH.split(t, maxsplit=1)
    if len(parts) == 2:  # YouTube: "Artist - Song"
        pairs.append((parts[0], parts[1]))
    if a:
        pairs.append((a, t))
    return a, t, pairs


def cache_path(artist, title):
    key = hashlib.md5(f"v2|{artist}|{title}".encode()).hexdigest()
    return os.path.join(CACHE_DIR, key + ".lrc")


def fetch_lyrics(artist, title, length):
    """LRC text for the song (per-word timing when possible), or None."""
    path = cache_path(artist, title)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if text:
            return text

    a, t, pairs = guesses(artist, title)
    lrc = None
    for pa, pt in pairs:  # 1st choice: real per-word timing
        lrc = netease.lyrics(pa, pt, length)
        if lrc:
            break
    if not lrc:  # fallback: per-line timing
        attempts = [{"track_name": pt, "artist_name": pa} for pa, pt in pairs]
        attempts.append({"q": t})
        if a:
            attempts.append({"q": f"{a} {t}"})
        lrc = lrclib.lyrics(attempts, length)
    if lrc:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(lrc)
    return lrc  # "not found" is NOT saved: the title may have been temporary


class LyricsLoader:
    """Fetches lyrics in the background so the screen never freezes."""

    RETRY_AFTER = 120  # seconds before searching again for a song not found

    def __init__(self, fetch=fetch_lyrics):
        self.fetch = fetch
        self.results = {}   # song -> words list, or [] if not found
        self.failed_at = {}  # song -> time of the failure (try again later)
        self.pending = set()

    def get(self, song, length):
        """Returns ("ok", words) / ("loading", None) / ("missing", None)."""
        if song in self.results and self.results[song]:
            return "ok", self.results[song]
        if song in self.pending:
            return "loading", None
        if song in self.failed_at and time.monotonic() - self.failed_at[song] < self.RETRY_AFTER:
            return "missing", None
        self.pending.add(song)
        threading.Thread(target=self._work, args=(song, length), daemon=True).start()
        return "loading", None

    def _work(self, song, length):
        lrc = self.fetch(song[0], song[1], length)
        words = build_words(parse_lrc(lrc)) if lrc else []
        self.results[song] = words
        if not words:
            self.failed_at[song] = time.monotonic()
        self.pending.discard(song)
