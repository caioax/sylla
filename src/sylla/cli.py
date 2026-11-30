"""
sylla - shows the lyrics of the song that is playing, word by word,
in big pixel letters inside the terminal.

Needs: playerctl (to read the player via MPRIS) and internet. Lyrics come from
NetEase Cloud Music (real per-word timing) or, as a fallback, lrclib.net (per line).
Usage:  sylla [--player firefox] [--offset 0.3] [--no-line] [--size 4] [--debug]
Keys:   +/- or arrows shift the lyrics live, 0 resets the shift, q quits
Quit:   Ctrl+C
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request

# ---------------------------------------------------------------- 5x7 font
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".####"],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."],
    "X": ["#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "0": [".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["#####", "...#.", "..#..", "...#.", "....#", "#...#", ".###."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "5": ["#####", "#....", "####.", "....#", "....#", "#...#", ".###."],
    "6": ["..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."],
    "7": ["#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."],
    "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    "?": [".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."],
    ".": [".....", ".....", ".....", ".....", ".....", ".....", "..#.."],
    ",": [".....", ".....", ".....", ".....", ".....", "..#..", ".#..."],
    "'": ["..#..", "..#..", ".#...", ".....", ".....", ".....", "....."],
    "-": [".....", ".....", ".....", "#####", ".....", ".....", "....."],
    " ": [".....", ".....", ".....", ".....", ".....", ".....", "....."],
}
GLYPH_H = 7
GLYPH_W = 5
GAP = 1  # empty columns between letters


def normalize(word):
    """Upper-case and strip accents (ç -> C, ã -> A) so the font covers it."""
    word = unicodedata.normalize("NFKD", word)
    word = "".join(c for c in word if not unicodedata.combining(c))
    word = word.upper().replace("’", "'").replace("‘", "'")
    return "".join(c if c in FONT else "" for c in word)


def make_sizes(wide):
    """Every size is (half-columns per font pixel, half-rows per font pixel),
    biggest first. Letters are drawn with quadrant blocks (each terminal cell is
    split 2x2), so the shape can be kept at small sizes too: `wide` columns per
    half row (1.5 = the 3:2 look)."""
    sizes = []
    for qy in range(12, 0, -1):
        qx = max(1, round(2 * wide * qy))
        if (qx, qy) not in sizes:
            sizes.append((qx, qy))
    return sizes


def word_width(n_letters, qx):
    return -(-(n_letters * (GLYPH_W + GAP) - GAP) * qx // 2)


def art_height(qy):
    return -(-GLYPH_H * qy // 2)  # terminal rows used by one line of letters


def pick_size(sizes, cols, rows, ref_letters, forced=None):
    """Chooses ONE size for the whole song: the biggest where a word with
    `ref_letters` letters fits. It only changes if the window is resized."""
    if forced:
        return sizes[max(0, min(len(sizes) - 1, len(sizes) - forced))]
    for qx, qy in sizes:
        if word_width(ref_letters, qx) <= cols - 2 and art_height(qy) <= rows - 2:
            return qx, qy
    return sizes[-1]


# quadrant characters, indexed by (top-left, top-right, bottom-left, bottom-right)
QUAD = {}
for _bits, _ch in zip(range(16), " \u2597\u2596\u2584\u259d\u2590\u259e\u259f"
                                  "\u2598\u259a\u258c\u2599\u2580\u259c\u259b\u2588"):
    QUAD[bool(_bits & 8), bool(_bits & 4), bool(_bits & 2), bool(_bits & 1)] = _ch


def letters_per_line(cols, qx):
    return max(1, (2 * (cols - 2) + GAP * qx) // ((GLYPH_W + GAP) * qx))


def render_with(text, qx, qy, cols, rows):
    """Draws `text` at a fixed size; long words wrap onto more lines of big
    letters. Returns None if it does not fit."""
    per_line = letters_per_line(cols, qx)
    chunks = [text[i:i + per_line] for i in range(0, len(text), per_line)]
    height = len(chunks) * art_height(qy) + (len(chunks) - 1)
    if height > rows or word_width(len(chunks[0]), qx) > cols:
        return None
    out = []
    for n, chunk in enumerate(chunks):
        if n:
            out.append("")  # space between wrapped lines
        grid = []  # one row per half row, one entry per half column
        for r in range(GLYPH_H):
            bits = ("." * GAP).join(FONT[c][r] for c in chunk)
            grid.extend([[b == "#" for b in bits for _ in range(qx)]] * qy)
        width = len(grid[0]) + len(grid[0]) % 2
        grid = [row + [False] * (width - len(row)) for row in grid]
        if len(grid) % 2:
            grid.append([False] * width)
        for top, bot in zip(grid[::2], grid[1::2]):
            out.append("".join(QUAD[top[x], top[x + 1], bot[x], bot[x + 1]]
                               for x in range(0, width, 2)).rstrip())
    return out


def render_big(word, size, sizes, cols, rows):
    text = normalize(word)
    if not text:
        return None
    smaller = sizes[sizes.index(size):]
    # prefer the song size; if the word would need 2 lines, shrink just this
    # word (at most 2 steps) so it stays on one line
    for s in smaller[:3]:
        if len(text) <= letters_per_line(cols, s[0]):
            art = render_with(text, *s, cols, rows)
            if art:
                return art
    for s in smaller:  # really long word: wrap, shrinking only if it doesn't fit
        art = render_with(text, *s, cols, rows)
        if art:
            return art
    return None


# ---------------------------------------------------------------- player
SEP = "\x1f"
FMT = SEP.join(["{{playerInstance}}", "{{status}}", "{{artist}}", "{{title}}",
                "{{mpris:length}}", "{{position}}"])


def to_sec(v):
    v = v.strip()
    return int(v) / 1e6 if v.isdigit() else None


def list_players():
    """Reads ALL players at once (each Firefox tab with media is a separate one)."""
    try:
        out = subprocess.run(["playerctl", "-a", "metadata", "--format", FMT],
                             capture_output=True, text=True, timeout=2).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    players = []
    for line in out.splitlines():
        parts = line.split(SEP)
        if len(parts) != 6:
            continue
        inst, status, artist, title, length, pos = parts
        players.append({"instance": inst, "status": status, "artist": artist,
                        "title": title, "length": to_sec(length) or 0.0,
                        "position": to_sec(pos)})
    return players


def choose_player(players, wanted, previous):
    """Prefers the one that is PLAYING; otherwise stays on the one we were following."""
    if wanted:
        players = [p for p in players if p["instance"].startswith(wanted)]
    if not players:
        return None
    playing = [p for p in players if p["status"] == "Playing"]
    for group in (playing, players):
        for p in group:
            if p["instance"] == previous:
                return p
        if group:
            return group[0]
    return None


class SongClock:
    """Keeps its own clock for the song. Browsers (Firefox/YouTube) often report
    the position late or stuck, so we count the time ourselves and only
    correct it when the player reports a NEW value that disagrees (seek, lag)."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.anchor_pos = None
        self.anchor_t = 0.0
        self.last_reported = None
        self.playing = False

    def now(self):
        if self.anchor_pos is None:
            return None
        if not self.playing:
            return self.anchor_pos
        return self.anchor_pos + (time.monotonic() - self.anchor_t)

    def update(self, reported, playing):
        t = time.monotonic()
        current = self.now()
        if current is not None and playing != self.playing:  # play/pause: freeze or resume
            self.anchor_pos, self.anchor_t = current, t
        self.playing = playing
        if reported is None:
            return
        if self.anchor_pos is None:
            self.anchor_pos, self.anchor_t = reported, t
        elif reported != self.last_reported and abs(reported - self.now()) > 0.3:
            self.anchor_pos, self.anchor_t = reported, t
        self.last_reported = reported


# ---------------------------------------------------------------- lyrics (lrclib.net)
CACHE_DIR = os.path.expanduser("~/.cache/sylla")
JUNK = re.compile(r"\s*[\(\[][^\)\]]*(official|video|audio|lyric|letra|visualizer|"
                  r"clipe|remaster|hd|4k|mv|live|ao vivo)[^\)\]]*[\)\]]", re.I)
DASH = re.compile(r"\s+[-–—]\s+")


def clean_title(t):
    t = JUNK.sub("", t)
    t = re.split(r"\s+\|\s+", t)[0]
    return t.strip()


def clean_artist(a):
    return re.sub(r"\s*-\s*Topic$|VEVO$|\s*Official$", "", a, flags=re.I).strip()


UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}


def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.load(r)
    except Exception:
        return None


def lrclib_search(params):
    return get_json("https://lrclib.net/api/search?" + urllib.parse.urlencode(params)) or []


def pick_best(results, length):
    synced = [r for r in results if r.get("syncedLyrics")]
    if length:  # avoid picking a version with a very different duration
        close = [r for r in synced if abs((r.get("duration") or 0) - length) < 15]
        synced = close or synced
        synced.sort(key=lambda r: abs((r.get("duration") or 0) - length))
    return synced[0]["syncedLyrics"] if synced else None


# ---- NetEase Cloud Music: has per-word (per-syllable) timing ("yrc") for many songs
NE = "https://music.163.com/api"
VERSION_WORDS = re.compile(r"remix|live|version|acoustic|instrumental|karaoke|cover|"
                           r"sped up|slowed|mix\b|edit\b", re.I)


def simple(t):
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if c.isalnum() and not unicodedata.combining(c))


def netease_pick(songs, artist, track, length):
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


def netease_lyrics(artist, track, length):
    q = urllib.parse.urlencode({"s": f"{artist} {track}".strip(), "type": 1, "limit": 20})
    res = get_json(f"{NE}/search/get?{q}") or {}
    song = netease_pick((res.get("result") or {}).get("songs") or [], artist, track, length)
    if not song:
        return None
    d = get_json(f"{NE}/song/lyric/v1?id={song['id']}&lv=-1&kv=-1&tv=-1&yv=-1") or {}
    yrc = (d.get("yrc") or {}).get("lyric")
    return yrc_to_lrc(yrc) if yrc else None


def cache_path(artist, title):
    key = hashlib.md5(f"v2|{artist}|{title}".encode()).hexdigest()
    return os.path.join(CACHE_DIR, key + ".lrc")


def fetch_lyrics(artist, title, length):
    path = cache_path(artist, title)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if text:
            return text

    a, t = clean_artist(artist), clean_title(title)
    pairs = []  # (artist, track) guesses
    parts = DASH.split(t, maxsplit=1)
    if len(parts) == 2:  # YouTube: "Artist - Song"
        pairs.append((parts[0], parts[1]))
    if a:
        pairs.append((a, t))

    lrc = None
    for pa, pt in pairs:  # 1st choice: real per-word timing
        lrc = netease_lyrics(pa, pt, length)
        if lrc:
            break
    if not lrc:  # fallback: per-line timing from lrclib
        attempts = [{"track_name": pt, "artist_name": pa} for pa, pt in pairs]
        attempts.append({"q": t})
        if a:
            attempts.append({"q": f"{a} {t}"})
        for params in attempts:
            lrc = pick_best(lrclib_search(params), length)
            if lrc:
                break
    if lrc:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(lrc)
    return lrc  # "not found" is NOT saved: the title may have been temporary


class LyricsLoader:
    """Fetches lyrics in the background so the screen never freezes."""

    def __init__(self):
        self.results = {}   # song -> words list, or [] if not found
        self.failed_at = {}  # song -> time of the failure (try again later)
        self.pending = set()

    def get(self, song, length):
        """Returns ("ok", words) / ("loading", None) / ("missing", None)."""
        if song in self.results and self.results[song]:
            return "ok", self.results[song]
        if song in self.pending:
            return "loading", None
        if song in self.failed_at and time.monotonic() - self.failed_at[song] < 120:
            return "missing", None
        self.pending.add(song)
        threading.Thread(target=self._work, args=(song, length), daemon=True).start()
        return "loading", None

    def _work(self, song, length):
        lrc = fetch_lyrics(song[0], song[1], length)
        words = build_words(parse_lrc(lrc)) if lrc else []
        self.results[song] = words
        if not words:
            self.failed_at[song] = time.monotonic()
        self.pending.discard(song)


# ---------------------------------------------------------------- LRC -> timed words
TIME_TAG = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
WORD_TAG = re.compile(r"<(\d+):(\d+(?:\.\d+)?)>")


def parse_lrc(lrc):
    """Returns a sorted list of (start_time, line_text)."""
    lines = []
    for raw in lrc.splitlines():
        tags = TIME_TAG.findall(raw)
        if not tags:
            continue
        text = TIME_TAG.sub("", raw).strip()
        for m, s in tags:
            lines.append((int(m) * 60 + float(s), text))
    lines.sort()
    return lines


VOWELS = re.compile(r"[aeiouy]+", re.I)


def is_wide(c):
    return unicodedata.east_asian_width(c) in ("W", "F")


def syllables(word):
    """Rough syllable count: vowel groups for Latin text, one per character
    for CJK (each kana/kanji is roughly one sung beat)."""
    wide = sum(1 for c in word if is_wide(c))
    if wide:
        return wide
    plain = unicodedata.normalize("NFKD", word)
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return max(1, len(VOWELS.findall(plain)))


def split_tokens(text):
    """Splits on spaces; long runs of CJK (no spaces) become chunks of ~3 chars
    so they also show up word by word."""
    out = []
    for tok in text.split():
        if sum(1 for c in tok if is_wide(c)) > 4:
            n = -(-len(tok) // 3)  # chunks of ~3 chars, evenly sized
            cuts = [round(i * len(tok) / n) for i in range(n + 1)]
            out.extend(tok[a:b] for a, b in zip(cuts, cuts[1:]))
        else:
            out.append(tok)
    return out


SYL_TIME = 0.22  # seconds per sung syllable (typical pop pace)


def build_words(lines):
    """Turns lines into a list of (start_time, word, line_tokens, index_in_line).
    If the LRC has per-word tags <mm:ss>, uses them; otherwise spreads the
    words of the line over the time it is sung, weighted by syllables."""
    words = []
    for i, (start, text) in enumerate(lines):
        nxt = lines[i + 1][0] if i + 1 < len(lines) else start + 5
        gap = max(0.1, nxt - start)

        if WORD_TAG.search(text):  # enhanced LRC: exact timing per word
            timed = []
            for m, s, w in re.findall(r"<(\d+):(\d+(?:\.\d+)?)>\s*([^<]*)", text):
                for piece in split_tokens(w):
                    timed.append((int(m) * 60 + float(s), piece))
            tokens = tuple(w for _, w in timed)
            words.extend((t, w, tokens, k) for k, (t, w) in enumerate(timed))
            continue

        tokens = tuple(split_tokens(text))
        if not tokens:
            words.append((start, "", (), -1))  # instrumental gap
            continue
        syl = [syllables(w) for w in tokens]
        est = 0.3 + SYL_TIME * sum(syl)
        # singers usually stretch a line over most of its slot, but not over a
        # long instrumental that follows it
        sung = max(est, min(0.75 * gap, 1.6 * est))
        sung = max(0.1, min(sung, gap - 0.15))
        done = 0
        for k, w in enumerate(tokens):
            words.append((start + sung * done / sum(syl), w, tokens, k))
            done += syl[k]
    return words


def current_word(words, t):
    lo, hi, ans = 0, len(words) - 1, None
    while lo <= hi:  # last word whose start <= t
        mid = (lo + hi) // 2
        if words[mid][0] <= t:
            ans, lo = words[mid], mid + 1
        else:
            hi = mid - 1
    return ans


# ---------------------------------------------------------------- screen
def text_width(t):
    return sum(2 if is_wide(c) else 1 for c in t)


def cut(t, width):
    out, w = "", 0
    for c in t:
        w += 2 if is_wide(c) else 1
        if w > width:
            break
        out += c
    return out


def line_view(tokens, idx, width):
    """The whole line as (text, is_current_word) segments; if it is too long,
    keeps a window around the current word. Also returns its width."""
    if not tokens:
        return [], 0
    start, end = 0, len(tokens)
    while text_width(" ".join(tokens[start:end])) + 2 > width and end - start > 1:
        if idx - start > end - 1 - idx:
            start += 1
        else:
            end -= 1
    segs = []
    for k in range(start, end):
        tok = cut(tokens[k], width - 2)
        if k == idx:
            segs.append((f" {tok} ", True))
        else:
            segs.append((tok, False))
        if k < end - 1:
            segs.append((" ", False))
    return segs, sum(text_width(t) for t, _ in segs)


STYLE = {True: "\x1b[0;1;7m", False: "\x1b[0;2m"}


MARGIN = 2  # empty rows between the line and the bottom of the screen
_last_size = None


def draw(big_text, tokens, idx, status, args):
    global _last_size
    cols, rows = shutil.get_terminal_size()
    show_line = not args.no_line
    reserved = (1 if status else 0) + ((2 + MARGIN) if show_line else 0)
    usable = max(1, rows - reserved)
    sizes = make_sizes(args.wide)
    size = pick_size(sizes, cols, usable, args.letters, args.size)

    art = render_big(big_text, size, sizes, cols, usable) if big_text else None
    if art is None and big_text:  # no big font for it (e.g. Japanese): plain text
        art = [cut(big_text, cols)]
    art = art or []
    # centered in the whole window; only pushed up if it would touch the line
    top = max(0, min((rows - len(art)) // 2, usable - len(art)))
    width = max((text_width(l) for l in art), default=0)  # center the block
    left = max(0, (cols - width) // 2)

    screen = [""] * rows
    for i, line in enumerate(art[:usable]):
        screen[top + i] = " " * left + f"\x1b[1m{line}\x1b[0m"
    line_row = usable + 1
    if show_line and line_row < rows:
        segs, w = line_view(tokens, idx, cols - 4)
        screen[line_row] = " " * max(0, (cols - w) // 2) + "".join(
            STYLE[hl] + t for t, hl in segs) + "\x1b[0m"
    if status:
        screen[rows - 1] = f"\x1b[2m{cut(status, cols - 1)}\x1b[0m"

    # redraw over the old frame (no full clear = no flicker), as one atomic update
    out = ["\x1b[?2026h"]
    if _last_size != (cols, rows):  # resized: old frame is in the wrong place
        out.append("\x1b[2J")
        _last_size = (cols, rows)
    out.append("\x1b[H")
    out.append("\r\n".join(line + "\x1b[K" for line in screen))
    out.append("\x1b[?2026l")
    sys.stdout.write("".join(out))
    sys.stdout.flush()


# ---------------------------------------------------------------- keyboard
class Keys:
    """Reads single key presses without Enter (only when stdin is a terminal)."""

    def __init__(self):
        self.fd, self.old = None, None
        if sys.stdin.isatty():
            import termios
            import tty
            self.fd = sys.stdin.fileno()
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)

    def restore(self):
        if self.old is not None:
            import termios
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)

    def wait(self, timeout):
        """Sleeps up to `timeout`; returns the keys typed meanwhile."""
        if self.fd is None:
            time.sleep(timeout)
            return ""
        import select
        ready, _, _ = select.select([self.fd], [], [], timeout)
        return os.read(self.fd, 64).decode(errors="ignore") if ready else ""


def main():
    ap = argparse.ArgumentParser(
        epilog="keys: + / -  or  arrows  shift the lyrics 0.1s (Up/Down 0.5s), "
               "0 resets, q quits")
    ap.add_argument("--player", help="player name prefix (e.g. firefox, spotify)")
    ap.add_argument("--offset", type=float, default=0.0,
                    help="seconds to shift the lyrics (positive = earlier)")
    ap.add_argument("--no-line", action="store_true",
                    help="do not show the whole line under the big word")
    ap.add_argument("--letters", type=int, default=14,
                    help="letter size is chosen so a word with this many letters fits (default 14)")
    ap.add_argument("--size", type=int, choices=range(1, 13), metavar="1-12",
                    help="force a fixed letter size")
    ap.add_argument("--wide", type=float, default=1.5,
                    help="letter shape: higher = wider, lower = taller (default 1.5)")
    ap.add_argument("--debug", action="store_true", help="show what the player is reporting")
    args = ap.parse_args()

    loader, clock = LyricsLoader(), SongClock()
    song, following = None, None
    seen_song, seen_since = None, 0.0
    offset, offset_shown = args.offset, 0.0
    last = None

    keys = Keys()
    sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[2J")  # alternate screen, hide cursor
    try:
        while True:
            p = choose_player(list_players(), args.player, following)
            big, tokens, idx, status = "", (), -1, None
            if not p:
                status = "no player found (playerctl)"
            else:
                following = p["instance"]
                key = (p["artist"], p["title"])
                # YouTube changes the title for a moment (ads, loading the next video):
                # only treat it as a new song after the title is stable for 1s
                if key != seen_song:
                    seen_song, seen_since = key, time.monotonic()
                if key != song and time.monotonic() - seen_since > 1.0 and p["title"]:
                    song = key
                    clock.reset()

                clock.update(p["position"], p["status"] == "Playing")
                pos = clock.now()
                state, words = loader.get(song, p["length"]) if song else ("loading", None)

                if state == "loading":
                    big, status = "...", f'searching lyrics: {p["artist"]} - {p["title"]}'
                elif state == "missing":
                    status = f'no synced lyrics: {p["artist"]} - {p["title"]}'
                elif pos is None:
                    status = "player is not reporting the position"
                else:
                    w = current_word(words, pos + offset)
                    if w:
                        _, big, tokens, idx = w
                    elif words:  # before the first line: show what is coming
                        tokens = words[0][2]

                if args.debug:
                    rep = "none" if p["position"] is None else f'{p["position"]:.1f}'
                    mine = "none" if pos is None else f"{pos:.1f}"
                    status = (f'{p["instance"]} | {p["status"]} | reported {rep}s | '
                              f'clock {mine}s | offset {offset:+.1f}s | '
                              f'{p["artist"]} - {p["title"]}')
            if time.monotonic() - offset_shown < 2:
                status = f"offset {offset:+.1f}s  (+/- or arrows, 0 resets)"

            frame = (big, tokens, idx, status, shutil.get_terminal_size())
            if frame != last:
                draw(big, tokens, idx, status, args)
                last = frame

            typed = keys.wait(0.05)
            for k, d in (("\x1b[A", 0.5), ("\x1b[B", -0.5), ("\x1b[C", 0.1), ("\x1b[D", -0.1)):
                n = typed.count(k)
                offset += n * d
                typed = typed.replace(k, "")
            offset += 0.1 * (typed.count("+") + typed.count("=")) - 0.1 * typed.count("-")
            if "0" in typed:
                offset = 0.0
            if typed:
                offset = round(offset, 1)
                offset_shown = time.monotonic()
            if "q" in typed.lower():
                break
    except KeyboardInterrupt:
        pass
    finally:
        keys.restore()
        sys.stdout.write("\x1b[0m\x1b[?25h\x1b[?1049l")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
