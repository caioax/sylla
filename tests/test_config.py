import os
import tempfile
import types
import unittest
from unittest import mock

from sylla import cli, config, ui


def write(text):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False)
    tmp.write(text)
    tmp.close()
    return tmp.name


class ColorTest(unittest.TestCase):
    def test_values(self):
        self.assertEqual(config.color_sgr("default"), "")
        self.assertEqual(config.color_sgr("Blue"), "34")
        self.assertEqual(config.color_sgr("bright-magenta"), "95")
        self.assertEqual(config.color_sgr(208), "38;5;208")
        self.assertEqual(config.color_sgr("#7aa2f7"), "38;2;122;162;247")

    def test_bad_values(self):
        for bad in ("blu", "bright-", 256, "#12345", "#gggggg", "rgb(1,2,3)"):
            with self.assertRaises(config.ConfigError, msg=bad):
                config.color_sgr(bad)


class LoadTest(unittest.TestCase):
    def load(self, text):
        path = write(text)
        self.addCleanup(os.unlink, path)
        return config.load(path)

    def test_missing_file_is_empty(self):
        self.assertEqual(config.load("/nonexistent/config.toml"), ({}, {}))

    def test_values(self):
        settings, colors = self.load(
            'player = "spotify"\noffset = 1\nline = false\nsize = 3\nwide = 2\n'
            '[colors]\nword = "blue"\n')
        self.assertEqual(settings, {"player": "spotify", "offset": 1.0, "line": False,
                                    "size": 3, "wide": 2.0})
        self.assertEqual(colors, {"word": "blue"})

    def test_errors_name_the_setting(self):
        cases = {
            "offset = 'x'": "offset",
            "size = 13": "size",
            "line = 1": "line",
            "nope = 1": "nope",
            "[colors]\nword = 'blu'": "colors.word",
            "[colors]\nbackground = 'red'": "background",
            "colors = 'red'": "colors",
            "player = ": "",  # not TOML
        }
        for text, expected in cases.items():
            with self.assertRaises(config.ConfigError, msg=text) as e:
                self.load(text)
            self.assertIn(expected, str(e.exception))

    def test_xdg_path(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/x"}):
            self.assertEqual(config.config_path(), "/x/sylla/config.toml")


class ResolveTest(unittest.TestCase):
    def test_command_line_beats_file_beats_defaults(self):
        args = cli.parse_args(["--offset", "0.5", "--no-line"])
        config.resolve(args, {"offset": 2.0, "line": True, "letters": 8, "size": 0},
                       {"word": "red"})
        self.assertEqual((args.offset, args.line, args.letters, args.wide, args.size),
                         (0.5, False, 8, 1.5, None))
        self.assertEqual(args.colors["word"], "31")
        self.assertEqual(args.colors["line"], "")

    def test_defaults_without_file(self):
        args = config.resolve(cli.parse_args([]), {}, {})
        self.assertEqual((args.player, args.offset, args.line, args.letters, args.size),
                         (None, 0.0, True, 14, None))


class StyleTest(unittest.TestCase):
    def test_default_colors_keep_the_original_escapes(self):
        st = ui.styles(types.SimpleNamespace(colors={k: "" for k in config.COLOR_KEYS}))
        self.assertEqual(st, {"word": "\x1b[1m", "current": "\x1b[0;1;7m",
                              "line": "\x1b[0;2m", "status": "\x1b[2m"})

    def test_colors_are_added(self):
        st = ui.styles(types.SimpleNamespace(colors={"word": "34", "current": "38;5;1"}))
        self.assertEqual(st["word"], "\x1b[1;34m")
        self.assertEqual(st["current"], "\x1b[0;1;7;38;5;1m")
        st = ui.styles(types.SimpleNamespace(colors={"line": "32", "status": "33"}))
        self.assertEqual((st["line"], st["status"]), ("\x1b[0;2;32m", "\x1b[2;33m"))

    def test_compose_uses_them(self):
        args = types.SimpleNamespace(line=True, wide=1.5, letters=14, size=None,
                                     colors={"word": "34", "status": "31"})
        screen = ui.compose("hi", ("hi",), 0, "status", args, 80, 24)
        self.assertTrue(any("\x1b[1;34m█" in row or "\x1b[1;34m▐" in row or "\x1b[1;34m▌" in row
                            for row in screen))
        self.assertIn("\x1b[2;31mstatus", screen[-1])


class MainConfigTest(unittest.TestCase):
    def test_bad_config_exits_with_message(self):
        path = write("size = 99\n")
        self.addCleanup(os.unlink, path)
        err = []
        with mock.patch("sys.stderr", types.SimpleNamespace(write=err.append, flush=lambda: 0)), \
             mock.patch("sylla.cli.Follower", side_effect=AssertionError("loop started")):
            self.assertEqual(cli.main(["--config", path]), 2)
        self.assertIn("size must be", "".join(err))


if __name__ == "__main__":
    unittest.main()
