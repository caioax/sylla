"""
sylla - shows the lyrics of the song that is playing, word by word,
in big pixel letters inside the terminal.

Needs: playerctl (to read the player via MPRIS). Lyrics come from a .lrc file
next to the audio file, NetEase Cloud Music (real per-word timing) or, as a
fallback, lrclib.net (per line).
Usage:  sylla [--player firefox] [--offset 0.3] [--no-line] [--size 4] [--debug]
Keys:   +/- or arrows shift the lyrics live, 0 resets the shift, q quits
Quit:   Ctrl+C

The flow, every 50 ms:  player.py (what is playing) -> clock.py (where in the
song) -> lyrics.py (words with times) -> lrc.current_word -> ui.py (draw).
"""
import argparse
import shutil
import sys
import time

from . import __version__, config
from .clock import SongClock
from .lrc import current_word
from .lyrics import LyricsLoader
from .player import choose_player, list_players
from .ui import Keys, Screen

TICK = 0.05       # seconds between frames
SETTLE = 1.0      # a new title must stay this long before it counts as a new song
OFFSET_SHOWN = 2  # seconds the offset message stays on screen


def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        prog="sylla",
        epilog="keys: + / -  or  arrows  shift the lyrics 0.1s (Up/Down 0.5s), "
               "0 resets, q quits")
    # defaults are None so the config file can fill them (see config.py)
    ap.add_argument("--player", help="player name prefix (e.g. firefox, spotify)")
    ap.add_argument("--offset", type=float,
                    help="seconds to shift the lyrics (positive = earlier)")
    ap.add_argument("--no-line", dest="line", action="store_false", default=None,
                    help="do not show the whole line under the big word")
    ap.add_argument("--letters", type=int,
                    help="letter size is chosen so a word with this many letters fits (default 14)")
    ap.add_argument("--size", type=int, choices=range(1, 13), metavar="1-12",
                    help="force a fixed letter size")
    ap.add_argument("--wide", type=float,
                    help="letter shape: higher = wider, lower = taller (default 1.5)")
    ap.add_argument("--config", metavar="FILE",
                    help=f"settings and colors file (default {config.config_path()})")
    ap.add_argument("--debug", action="store_true", help="show what the player is reporting")
    ap.add_argument("--list-players", action="store_true",
                    help="print the players playerctl sees and exit")
    ap.add_argument("--version", action="version", version=f"sylla {__version__}")
    return ap.parse_args(argv)


class Follower:
    """Follows one player and works out what to show for it."""

    def __init__(self, loader=None, clock=None, wanted=None):
        self.loader = loader or LyricsLoader()
        self.clock = clock or SongClock()
        self.wanted = wanted   # --player prefix, if any
        self.following = None  # instance name of the player we follow
        self.song = None       # (artist, title) whose lyrics are on screen
        self.seen_song, self.seen_since = None, 0.0

    def step(self, p, offset, debug=False):
        """Returns (big_word, line_tokens, index_in_line, status) for player `p`."""
        big, tokens, idx, status = "", (), -1, None
        if not p:
            if self.wanted:
                return big, tokens, idx, f"no player matching {self.wanted!r} (see --list-players)"
            return big, tokens, idx, "waiting for a player (nothing is playing via MPRIS)"
        self.following = p["instance"]
        key = (p["artist"], p["title"])
        # YouTube changes the title for a moment (ads, loading the next video):
        # only treat it as a new song after the title is stable for a while
        if key != self.seen_song:
            self.seen_song, self.seen_since = key, time.monotonic()
        if key != self.song and time.monotonic() - self.seen_since > SETTLE and p["title"]:
            self.song = key
            self.clock.reset()

        self.clock.update(p["position"], p["status"] == "Playing")
        pos = self.clock.now()
        state, words = (self.loader.get(self.song, p["length"], p.get("url", ""))
                        if self.song else ("loading", None))

        if state == "loading":
            big, status = "...", f'searching lyrics: {p["artist"]} - {p["title"]}'
        elif state == "missing":
            status = f'no synced lyrics: {p["artist"]} - {p["title"]}'
        elif state == "offline":
            status = "can't reach the lyrics servers, trying again soon"
        elif pos is None:
            status = "player is not reporting the position"
        else:
            w = current_word(words, pos + offset)
            if w:
                _, big, tokens, idx = w
            elif words:  # before the first line: show what is coming
                tokens = words[0][2]

        if debug:
            rep = "none" if p["position"] is None else f'{p["position"]:.1f}'
            mine = "none" if pos is None else f"{pos:.1f}"
            status = (f'{p["instance"]} | {p["status"]} | reported {rep}s | '
                      f'clock {mine}s | offset {offset:+.1f}s | '
                      f'{p["artist"]} - {p["title"]}')
        return big, tokens, idx, status


ARROWS = (("\x1b[A", 0.5), ("\x1b[B", -0.5), ("\x1b[C", 0.1), ("\x1b[D", -0.1))


def handle_keys(typed, offset):
    """Applies the typed keys. Returns (new_offset, offset_changed, quit)."""
    changed = bool(typed)
    for k, d in ARROWS:
        offset += typed.count(k) * d
        typed = typed.replace(k, "")
    offset += 0.1 * (typed.count("+") + typed.count("=")) - 0.1 * typed.count("-")
    if "0" in typed:
        offset = 0.0
    if changed:
        offset = round(offset, 1)
    return offset, changed, "q" in typed.lower()


def list_and_exit(players):
    if not players:
        print("no players found (is something playing?)")
    for p in players:
        song = " - ".join(x for x in (p["artist"], p["title"]) if x)
        print(f'{p["instance"]}\t{p["status"]}\t{song}')
    return 0


PLAYERCTL_MISSING = ("sylla: playerctl not found. Install it with your package manager "
                     "(e.g. pacman -S playerctl, apt install playerctl, dnf install playerctl).")


def main(argv=None):
    args = parse_args(argv)
    path = args.config or config.config_path()
    try:
        config.resolve(args, *config.load(path))
    except config.ConfigError as e:
        print(f"sylla: {path}: {e}", file=sys.stderr)
        return 2
    if not shutil.which("playerctl"):
        print(PLAYERCTL_MISSING, file=sys.stderr)
        return 1
    if args.list_players:
        return list_and_exit(list_players())

    follower, screen, keys = Follower(wanted=args.player), Screen(), Keys()
    offset, offset_shown, last = args.offset, 0.0, None

    screen.open()
    try:
        while True:
            p = choose_player(list_players(), args.player, follower.following)
            big, tokens, idx, status = follower.step(p, offset, args.debug)
            if time.monotonic() - offset_shown < OFFSET_SHOWN:
                status = f"offset {offset:+.1f}s  (+/- or arrows, 0 resets)"

            frame = (big, tokens, idx, status, shutil.get_terminal_size())
            if frame != last:
                screen.draw(big, tokens, idx, status, args)
                last = frame

            offset, changed, quit_ = handle_keys(keys.wait(TICK), offset)
            if changed:
                offset_shown = time.monotonic()
            if quit_:
                break
    except KeyboardInterrupt:
        pass
    finally:
        keys.restore()
        screen.close()
    return 0
