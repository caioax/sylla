"""NetEase Cloud Music: has per-word (per-syllable) timing ("yrc") for many
songs. Unofficial API: it may change or be blocked in some regions."""
import re
import unicodedata
import urllib.parse

from ..net import get_json

NAME = "netease"
API = "https://music.163.com/api"
VERSION_WORDS = re.compile(r"remix|live|version|acoustic|instrumental|karaoke|cover|"
                           r"sped up|slowed|mix\b|edit\b", re.I)


def simple(t):
    """Lower case, no accents, letters and digits only (for comparing names)."""
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if c.isalnum() and not unicodedata.combining(c))


def pick(songs, artist, track, length):
    """Best search result: same name, same artist, closest duration, and not a
    remix/live version unless the title asked for one."""
    want, who = simple(track), simple(artist or "")
    best, best_score = None, None
    for song in songs:
        name = song.get("name") or ""
        if not want or (want not in simple(name) and simple(name) not in want):
            continue
        if VERSION_WORDS.search(name) and not VERSION_WORDS.search(track):
            continue
        artists = [simple(x.get("name") or "") for x in song.get("artists") or []]
        if who and not any(x and (x in who or who in x) for x in artists):
            continue
        diff = abs((song.get("duration") or 0) / 1000 - length) if length else 0
        if length and diff > 15:
            continue
        score = diff + (0 if simple(name) == want else 3)
        if best_score is None or score < best_score:
            best, best_score = song, score
    return best


def yrc_to_lrc(yrc):
    """Converts NetEase yrc ("[line_ms,dur](ms,dur,0)Syl(ms,dur,0)lable ...") into
    enhanced LRC with one <mm:ss.xx> tag per WORD (syllables are glued back)."""
    def tag(ms, br):
        return f"{br[0]}{ms // 60000:02d}:{ms % 60000 / 1000:06.3f}{br[1]}"

    out = []
    for line in yrc.splitlines():
        m = re.match(r"\[(\d+),\d+\](.*)", line.strip())
        if not m:
            continue  # credits are JSON lines
        words, cur, cur_t = [], "", None
        for ms, text in re.findall(r"\((\d+),\d+,\d+\)([^(]*)", m.group(2)):
            if cur_t is None:
                cur_t = int(ms)
            cur += text
            if text.endswith(" ") or not text:
                if cur.strip():
                    words.append((cur_t, cur.strip()))
                cur, cur_t = "", None
        if cur.strip():
            words.append((cur_t, cur.strip()))
        if words:
            out.append(tag(int(m.group(1)), "[]") +
                       " ".join(tag(t, "<>") + w for t, w in words))
        else:
            out.append(tag(int(m.group(1)), "[]"))
    return "\n".join(out) if any("<" in l for l in out) else None


def lyrics(artist, track, length):
    """Per-word LRC for the song, or None."""
    q = urllib.parse.urlencode({"s": f"{artist} {track}".strip(), "type": 1, "limit": 20})
    res = get_json(f"{API}/search/get?{q}") or {}
    song = pick((res.get("result") or {}).get("songs") or [], artist, track, length)
    if not song:
        return None
    d = get_json(f"{API}/song/lyric/v1?id={song['id']}&lv=-1&kv=-1&tv=-1&yv=-1") or {}
    yrc = (d.get("yrc") or {}).get("lyric")
    return yrc_to_lrc(yrc) if yrc else None


def find(query):
    """Tries each (artist, track) guess; only per-word lyrics count."""
    for artist, track in query.pairs:
        lrc = lyrics(artist, track, query.length)
        if lrc:
            return lrc
    return None
