import os
import tempfile
import unittest
import urllib.parse
from unittest import mock

from sylla import lyrics
from sylla.providers import local, lrclib, netease


class YrcTest(unittest.TestCase):
    def test_syllables_are_glued_into_words(self):
        yrc = ('{"t":0,"c":[{"tx":"credits"}]}\n'
               "[1000,3000](1000,300,0)Hel(1300,200,0)lo (1500,500,0)world\n"
               "[65000,100]")
        self.assertEqual(netease.yrc_to_lrc(yrc),
                         "[00:01.000]<00:01.000>Hello <00:01.500>world\n[01:05.000]")

    def test_no_word_timing_gives_none(self):
        self.assertIsNone(netease.yrc_to_lrc("[1000,100]\nnot a line"))


SONGS = [
    {"id": 1, "name": "Hello", "artists": [{"name": "Adele"}], "duration": 295000},
    {"id": 2, "name": "Hello (Live)", "artists": [{"name": "Adele"}], "duration": 295000},
    {"id": 3, "name": "Hello", "artists": [{"name": "Someone"}], "duration": 295000},
    {"id": 4, "name": "Hello", "artists": [{"name": "Adele"}], "duration": 200000},
    {"id": 5, "name": "Hello Again", "artists": [{"name": "Adele"}], "duration": 295000},
]


class NeteasePickTest(unittest.TestCase):
    def pick(self, artist, track, length):
        song = netease.pick(SONGS, artist, track, length)
        return song and song["id"]

    def test_same_name_artist_and_duration(self):
        self.assertEqual(self.pick("Adele", "Hello", 296), 1)

    def test_live_only_when_asked(self):
        self.assertEqual(self.pick("Adele", "Hello (Live)", 295), 2)

    def test_wrong_duration_is_skipped(self):
        self.assertEqual(self.pick("Adele", "Hello", 200), 4)
        self.assertIsNone(self.pick("Adele", "Hello", 100))

    def test_artist_must_match(self):
        self.assertIsNone(self.pick("Nobody", "Hello", 295))
        self.assertEqual(self.pick("", "Hello", 0), 1)

    def test_simple(self):
        self.assertEqual(netease.simple("Coração, Vol. 2!"), "coracaovol2")


class LrclibTest(unittest.TestCase):
    RESULTS = [{"syncedLyrics": "a", "duration": 100},
               {"syncedLyrics": "b", "duration": 200},
               {"syncedLyrics": None, "duration": 150}]

    def test_pick_best_closest_duration(self):
        self.assertEqual(lrclib.pick_best(self.RESULTS, 190), "b")
        self.assertEqual(lrclib.pick_best(self.RESULTS, 0), "a")
        self.assertEqual(lrclib.pick_best(self.RESULTS, 500), "b")  # nothing close
        self.assertIsNone(lrclib.pick_best([], 100))

    def test_lyrics_tries_attempts_in_order(self):
        answers = {"x": [], "y": self.RESULTS}
        with mock.patch.object(lrclib, "search", side_effect=lambda p: answers[p["q"]]) as s:
            self.assertEqual(lrclib.lyrics([{"q": "x"}, {"q": "y"}, {"q": "z"}], 100), "a")
        self.assertEqual(s.call_count, 2)


class LocalTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.join(tmp.name, "Música boa")
        os.mkdir(self.dir)
        self.audio = os.path.join(self.dir, "01 canção.mp3")
        self.url = "file://" + urllib.parse.quote(self.audio)

    def query(self, url):
        return lyrics.make_query("A", "S", 100, url)

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
            f.write(text)

    def test_lrc_next_to_the_audio_file(self):
        self.assertIsNone(local.find(self.query(self.url)))
        self.write("01 canção.lrc", "\ufeff[00:01.00]olá")
        self.assertEqual(local.find(self.query(self.url)), "[00:01.00]olá")  # BOM dropped

    def test_upper_case_extension_and_unsynced(self):
        self.write("01 canção.LRC", "just text, no times")
        self.assertIsNone(local.find(self.query(self.url)))
        self.write("01 canção.LRC", "[00:02.00]x")
        self.assertEqual(local.find(self.query(self.url)), "[00:02.00]x")

    def test_only_file_urls(self):
        self.write("01 canção.lrc", "[00:01.00]x")
        for url in ("", "https://example.com/01%20can%C3%A7%C3%A3o.mp3", None):
            self.assertIsNone(local.find(self.query(url)))

    def test_local_wins_over_cache_and_is_not_cached(self):
        self.write("01 canção.lrc", "[00:01.00]local")
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": self.dir}), \
             mock.patch.object(lyrics, "PROVIDERS", ()):
            self.assertEqual(lyrics.fetch_lyrics("A", "S", 100, self.url), "[00:01.00]local")
            self.assertFalse(os.path.exists(lyrics.cache_path("A", "S")))


if __name__ == "__main__":
    unittest.main()
