import unittest
from unittest import mock

from sylla import player
from sylla.clock import SongClock

S = player.SEP


def p(instance, status="Playing"):
    return {"instance": instance, "status": status}


class PlayerTest(unittest.TestCase):
    def test_parse_players(self):
        out = (f"firefox.instance1{S}Playing{S}A{S}T{S}180000000{S}5000000{S}https://x\n"
               "garbage\n"
               f"mpv{S}Paused{S}B{S}U{S}{S}{S}file:///m/u.mp3\n")
        self.assertEqual(player.parse_players(out), [
            {"instance": "firefox.instance1", "status": "Playing", "artist": "A",
             "title": "T", "length": 180.0, "position": 5.0, "url": "https://x"},
            {"instance": "mpv", "status": "Paused", "artist": "B",
             "title": "U", "length": 0.0, "position": None, "url": "file:///m/u.mp3"},
        ])

    def test_missing_playerctl_gives_no_players(self):
        with mock.patch.object(player.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(player.list_players(), [])

    def test_choose_prefers_playing_then_previous(self):
        players = [p("mpv", "Paused"), p("spotify"), p("firefox.1")]
        self.assertEqual(player.choose_player(players, None, None)["instance"], "spotify")
        self.assertEqual(player.choose_player(players, None, "firefox.1")["instance"], "firefox.1")
        self.assertEqual(player.choose_player(players, None, "mpv")["instance"], "spotify")
        paused = [p("mpv", "Paused"), p("vlc", "Paused")]
        self.assertEqual(player.choose_player(paused, None, "vlc")["instance"], "vlc")

    def test_choose_with_wanted_prefix(self):
        players = [p("spotify"), p("firefox.1", "Paused")]
        self.assertEqual(player.choose_player(players, "firefox", None)["instance"], "firefox.1")
        self.assertIsNone(player.choose_player(players, "mpv", None))
        self.assertIsNone(player.choose_player([], None, None))


class ClockTest(unittest.TestCase):
    def setUp(self):
        self.t = 100.0
        patcher = mock.patch("sylla.clock.time.monotonic", lambda: self.t)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.clock = SongClock()

    def test_counts_on_its_own_while_playing(self):
        self.assertIsNone(self.clock.now())
        self.clock.update(10.0, True)
        self.t += 2
        self.clock.update(10.0, True)  # stuck report: ignored
        self.assertAlmostEqual(self.clock.now(), 12.0)

    def test_small_lag_is_ignored_and_seek_is_followed(self):
        self.clock.update(10.0, True)
        self.t += 2
        self.clock.update(11.8, True)  # new value, but within 0.3s
        self.assertAlmostEqual(self.clock.now(), 12.0)
        self.t += 1
        self.clock.update(12.5, True)  # 0.5s behind our clock: follow it
        self.assertAlmostEqual(self.clock.now(), 12.5)
        self.clock.update(60.0, True)  # seek
        self.assertAlmostEqual(self.clock.now(), 60.0)

    def test_pause_freezes_and_resume_continues(self):
        self.clock.update(10.0, True)
        self.t += 1
        self.clock.update(None, False)
        self.t += 5
        self.assertAlmostEqual(self.clock.now(), 11.0)
        self.clock.update(None, True)
        self.t += 1
        self.assertAlmostEqual(self.clock.now(), 12.0)

    def test_reset(self):
        self.clock.update(10.0, True)
        self.clock.reset()
        self.assertIsNone(self.clock.now())


if __name__ == "__main__":
    unittest.main()
