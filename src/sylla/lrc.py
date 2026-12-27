"""LRC lyrics -> a timed list of words."""
import re
import unicodedata

from .text import is_wide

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
CYR_VOWELS = re.compile(r"[аеёиоуыэюя]", re.I)  # in Russian each vowel is a syllable


def syllables(word):
    """Rough syllable count: vowel groups for Latin text, one per vowel for
    Cyrillic, one per character for CJK (each kana/kanji is roughly one sung beat)."""
    wide = sum(1 for c in word if is_wide(c))
    if wide:
        return wide
    word = word.replace("й", "").replace("Й", "")  # a consonant: don't let NFKD turn it into "и"
    plain = unicodedata.normalize("NFKD", word)
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return max(1, len(VOWELS.findall(plain)) + len(CYR_VOWELS.findall(plain)))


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
    """The last word whose start is <= t, or None before the first one."""
    lo, hi, ans = 0, len(words) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if words[mid][0] <= t:
            ans, lo = words[mid], mid + 1
        else:
            hi = mid - 1
    return ans
