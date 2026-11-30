"""Helpers for text width in the terminal (CJK characters take 2 columns)."""
import unicodedata


def is_wide(c):
    return unicodedata.east_asian_width(c) in ("W", "F")


def text_width(t):
    return sum(2 if is_wide(c) else 1 for c in t)


def cut(t, width):
    """The longest start of `t` that fits in `width` columns."""
    out, w = "", 0
    for c in t:
        w += 2 if is_wide(c) else 1
        if w > width:
            break
        out += c
    return out
