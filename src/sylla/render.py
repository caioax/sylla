"""Turns a word into big letters made of terminal block characters.

Letters are drawn with quadrant blocks: each terminal cell is split 2x2, so
one font pixel becomes `qx` half-columns by `qy` half-rows."""
from .font import ABOVE, BELOW, GAP, GLYPH_H, GLYPH_W, glyph, normalize


def make_sizes(wide):
    """Every size is (half-columns per font pixel, half-rows per font pixel),
    biggest first. `wide` is columns per half row (1.5 = the 3:2 look), so the
    letter shape is kept at small sizes too."""
    sizes = []
    for qy in range(12, 0, -1):
        qx = max(1, round(2 * wide * qy))
        if (qx, qy) not in sizes:
            sizes.append((qx, qy))
    return sizes


def word_width(n_letters, qx):
    return -(-(n_letters * (GLYPH_W + GAP) - GAP) * qx // 2)


def art_height(qy, glyph_rows=GLYPH_H):
    return -(-glyph_rows * qy // 2)  # terminal rows used by one line of letters


def rows_needed(text):
    """The glyph rows `text` uses: the space for accents and cedillas only
    when one of its letters has them."""
    first = 0 if any("#" in "".join(glyph(c)[:ABOVE]) for c in text) else ABOVE
    last = GLYPH_H if any("#" in "".join(glyph(c)[-BELOW:]) for c in text) else GLYPH_H - BELOW
    return range(first, last)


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
for _bits, _ch in zip(range(16), " ▗▖▄▝▐▞▟"
                                  "▘▚▌▙▀▜▛█"):
    QUAD[bool(_bits & 8), bool(_bits & 4), bool(_bits & 2), bool(_bits & 1)] = _ch


def letters_per_line(cols, qx):
    return max(1, (2 * (cols - 2) + GAP * qx) // ((GLYPH_W + GAP) * qx))


def render_with(text, qx, qy, cols, rows):
    """Draws `text` at a fixed size; long words wrap onto more lines of big
    letters. Returns None if it does not fit."""
    per_line = letters_per_line(cols, qx)
    chunks = [text[i:i + per_line] for i in range(0, len(text), per_line)]
    # one line keeps the full height, so the word doesn't jump when the next
    # one has an accent; wrapped words only take the rows they use
    glyph_rows = range(GLYPH_H) if len(chunks) == 1 else rows_needed(text)
    height = len(chunks) * art_height(qy, len(glyph_rows)) + (len(chunks) - 1)
    if height > rows or word_width(len(chunks[0]), qx) > cols:
        return None
    out = []
    for n, chunk in enumerate(chunks):
        if n:
            out.append("")  # space between wrapped lines
        grid = []  # one row per half row, one entry per half column
        for r in glyph_rows:
            bits = ("." * GAP).join(glyph(c)[r] for c in chunk)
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
    """Draws `word` at the song size, or smaller if it doesn't fit. Returns
    None when the font has none of its characters (e.g. Japanese)."""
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
