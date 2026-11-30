"""Drawing the screen and reading the keyboard."""
import os
import shutil
import sys
import time

from .render import make_sizes, pick_size, render_big
from .text import cut, text_width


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


def sgr(*params):
    """An SGR escape from parameter strings, skipping empty ones."""
    return "\x1b[" + ";".join(p for p in params if p) + "m"


def styles(args):
    """Escape codes for each part of the screen, with the configured colors."""
    c = getattr(args, "colors", None) or {}
    return {
        "word": sgr("1", c.get("word")),
        "current": sgr("0;1;7", c.get("current")),  # the current word in the line
        "line": sgr("0;2", c.get("line")),          # the rest of the line
        "status": sgr("2", c.get("status")),
    }


MARGIN = 2  # empty rows between the line and the bottom of the screen


def compose(big_text, tokens, idx, status, args, cols, rows):
    """The frame as one string per terminal row."""
    show_line = args.line
    style = styles(args)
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
        screen[top + i] = " " * left + f"{style['word']}{line}\x1b[0m"
    line_row = usable + 1
    if show_line and line_row < rows:
        segs, w = line_view(tokens, idx, cols - 4)
        screen[line_row] = " " * max(0, (cols - w) // 2) + "".join(
            style["current" if hl else "line"] + t for t, hl in segs) + "\x1b[0m"
    if status:
        screen[rows - 1] = f"{style['status']}{cut(status, cols - 1)}\x1b[0m"
    return screen


class Screen:
    """Full-screen output on the terminal's alternate screen."""

    def __init__(self, out=sys.stdout):
        self.out = out
        self.last_size = None

    def open(self):
        self.out.write("\x1b[?1049h\x1b[?25l\x1b[2J")  # alternate screen, hide cursor

    def close(self):
        self.out.write("\x1b[0m\x1b[?25h\x1b[?1049l")
        self.out.flush()

    def draw(self, big_text, tokens, idx, status, args):
        cols, rows = shutil.get_terminal_size()
        screen = compose(big_text, tokens, idx, status, args, cols, rows)
        # redraw over the old frame (no full clear = no flicker), as one atomic update
        out = ["\x1b[?2026h"]
        if self.last_size != (cols, rows):  # resized: old frame is in the wrong place
            out.append("\x1b[2J")
            self.last_size = (cols, rows)
        out.append("\x1b[H")
        out.append("\r\n".join(line + "\x1b[K" for line in screen))
        out.append("\x1b[?2026l")
        self.out.write("".join(out))
        self.out.flush()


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
