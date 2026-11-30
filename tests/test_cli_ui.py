import io
import os
import types
import unittest
from unittest import mock

from sylla import __version__, cli, ui
from sylla.lrc import build_words, parse_lrc

WORDS = build_words(parse_lrc("[00:10.00]<00:10.00>hello <00:11.00>world"))


class FakeLoader:
    def __init__(self, state="ok", words=WORDS):
        self.state, self.words, self.asked = state, words, []

    def get(self, song, length, url=""):
        self.asked.append(song)
        return self.state, self.words if self.state == "ok" else None


def player(title="Song", position=10.5, status="Playing"):
    return {"instance": "spotify", "status": status, "artist": "Artist",
            "title": title, "length": 200.0, "position": position}


class FollowerTest(unittest.TestCase):
    def setUp(self):
        self.t = 100.0
        for target in ("sylla.cli.time.monotonic", "sylla.clock.time.monotonic"):
            patcher = mock.patch(target, lambda: self.t)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_no_player(self):
        f = cli.Follower(loader=FakeLoader())
        self.assertEqual(f.step(None, 0)[:3], ("", (), -1))
        self.assertIn("waiting for a player", f.step(None, 0)[3])
        f = cli.Follower(loader=FakeLoader(), wanted="firefox")
        self.assertIn("no player matching 'firefox'", f.step(None, 0)[3])

    def test_new_title_waits_to_settle_then_shows_the_word(self):
        loader = FakeLoader()
        f = cli.Follower(loader=loader)
        big, _, _, status = f.step(player(), 0)
        self.assertEqual(big, "...")
        self.assertTrue(status.startswith("searching lyrics"))
        self.assertEqual(loader.asked, [])
        self.t += cli.SETTLE + 0.1
        big, tokens, idx, status = f.step(player(), 0)
        self.assertEqual((big, tokens, idx, status), ("hello", ("hello", "world"), 0, None))
        self.assertEqual(f.following, "spotify")

    def test_offset_moves_the_lyrics_earlier(self):
        f = cli.Follower(loader=FakeLoader())
        f.step(player(), 0)
        self.t += cli.SETTLE + 0.1
        self.assertEqual(f.step(player(position=10.5), 0.6)[0], "world")

    def test_before_first_line_shows_what_is_coming(self):
        f = cli.Follower(loader=FakeLoader())
        f.step(player(position=1.0), 0)
        self.t += cli.SETTLE + 0.1
        self.assertEqual(f.step(player(position=1.0), 0), ("", ("hello", "world"), -1, None))

    def test_missing_lyrics_and_debug(self):
        f = cli.Follower(loader=FakeLoader(state="missing"))
        f.step(player(), 0)
        self.t += cli.SETTLE + 0.1
        self.assertEqual(f.step(player(), 0)[3], "no synced lyrics: Artist - Song")
        self.assertIn("reported 10.5s", f.step(player(), 0, debug=True)[3])

    def test_offline(self):
        f = cli.Follower(loader=FakeLoader(state="offline"))
        f.step(player(), 0)
        self.t += cli.SETTLE + 0.1
        self.assertIn("can't reach the lyrics servers", f.step(player(), 0)[3])


class KeysTest(unittest.TestCase):
    def test_handle_keys(self):
        self.assertEqual(cli.handle_keys("", 0.3), (0.3, False, False))
        self.assertEqual(cli.handle_keys("++", 0.0), (0.2, True, False))
        self.assertEqual(cli.handle_keys("=-", 0.0), (0.0, True, False))
        self.assertEqual(cli.handle_keys("\x1b[A\x1b[D", 0.0), (0.4, True, False))
        self.assertEqual(cli.handle_keys("\x1b[B", 0.0), (-0.5, True, False))
        self.assertEqual(cli.handle_keys("+0", 2.0), (0.0, True, False))
        self.assertEqual(cli.handle_keys("Q", 0.0)[2], True)

    def test_parse_args(self):
        args = cli.parse_args(["--player", "firefox", "--offset", "0.3", "--size", "4"])
        self.assertEqual((args.player, args.offset, args.size), ("firefox", 0.3, 4))
        with self.assertRaises(SystemExit), mock.patch("sys.stderr", io.StringIO()):
            cli.parse_args(["--size", "13"])


class MainTest(unittest.TestCase):
    def run_main(self, argv, which="/usr/bin/playerctl", players=()):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/nonexistent"}), \
             mock.patch("sylla.cli.shutil.which", return_value=which), \
             mock.patch("sylla.cli.list_players", return_value=list(players)), \
             mock.patch("sylla.cli.Follower", side_effect=AssertionError("loop started")), \
             mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            try:
                code = cli.main(argv)
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_version(self):
        code, out, _ = self.run_main(["--version"])
        self.assertEqual((code, out.strip()), (0, f"sylla {__version__}"))

    def test_missing_playerctl(self):
        code, out, err = self.run_main([], which=None)
        self.assertEqual(code, 1)
        self.assertIn("playerctl not found", err)
        self.assertEqual(out, "")  # never switched to the alternate screen

    def test_list_players(self):
        code, out, _ = self.run_main(["--list-players"], players=[player()])
        self.assertEqual((code, out), (0, "spotify\tPlaying\tArtist - Song\n"))
        self.assertIn("no players found", self.run_main(["--list-players"])[1])


ARGS = types.SimpleNamespace(line=True, wide=1.5, letters=14, size=None)


class UiTest(unittest.TestCase):
    def test_line_view_highlights_current_word(self):
        segs, width = ui.line_view(("a", "bb", "c"), 1, 80)
        self.assertEqual(segs, [("a", False), (" ", False), (" bb ", True),
                                (" ", False), ("c", False)])
        self.assertEqual(width, 8)

    def test_line_view_keeps_a_window_around_the_word(self):
        tokens = tuple(f"w{i}" for i in range(30))
        segs, width = ui.line_view(tokens, 20, 20)
        self.assertLessEqual(width, 20)
        self.assertIn((" w20 ", True), segs)

    def test_compose_fills_every_row(self):
        screen = ui.compose("hello", ("hello", "world"), 0, "status", ARGS, 80, 24)
        self.assertEqual(len(screen), 24)
        self.assertIn("status", screen[-1])
        self.assertTrue(any("█" in row for row in screen))

    def test_compose_plain_text_when_font_lacks_it(self):
        screen = ui.compose("日本語", (), -1, None, ARGS, 80, 24)
        self.assertTrue(any("日本語" in row for row in screen))

    def test_draw_clears_only_after_resize(self):
        out = io.StringIO()
        screen = ui.Screen(out=out)
        with mock.patch("sylla.ui.shutil.get_terminal_size", return_value=(80, 24)):
            screen.draw("hi", (), -1, None, ARGS)
            first = out.getvalue()
            screen.draw("hi", (), -1, None, ARGS)
        self.assertIn("\x1b[2J", first)
        self.assertNotIn("\x1b[2J", out.getvalue()[len(first):])


if __name__ == "__main__":
    unittest.main()
