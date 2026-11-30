import os
import tempfile
import time
import unittest
from unittest import mock

from sylla import lyrics

LRC = "[00:01.00]hello world"


class CleanTest(unittest.TestCase):
    def test_clean_title(self):
        self.assertEqual(lyrics.clean_title("Song (Official Video) | Channel"), "Song")
        self.assertEqual(lyrics.clean_title("Música (Ao Vivo) [Lyric Video]"), "Música")
        self.assertEqual(lyrics.clean_title("Song (feat. X)"), "Song (feat. X)")

    def test_clean_artist(self):
        for a in ("Adele - Topic", "AdeleVEVO", "Adele Official"):
            self.assertEqual(lyrics.clean_artist(a), "Adele")

    def test_guesses_youtube_title_first(self):
        a, t, pairs = lyrics.guesses("Some Channel", "Artist - Song (Official Video)")
        self.assertEqual(pairs, [("Artist", "Song"), ("Some Channel", "Artist - Song")])
        self.assertEqual(lyrics.guesses("", "Song")[2], [])


class FetchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = mock.patch.object(lyrics, "CACHE_DIR", tmp.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_netease_first_then_cached(self):
        with mock.patch.object(lyrics.netease, "lyrics", return_value=LRC) as ne, \
             mock.patch.object(lyrics.lrclib, "lyrics") as lr:
            self.assertEqual(lyrics.fetch_lyrics("A", "S", 100), LRC)
            self.assertEqual(lyrics.fetch_lyrics("A", "S", 100), LRC)
        self.assertEqual(ne.call_count, 1)  # the second time came from the cache
        lr.assert_not_called()
        self.assertTrue(os.path.exists(lyrics.cache_path("A", "S")))

    def test_falls_back_to_lrclib(self):
        with mock.patch.object(lyrics.netease, "lyrics", return_value=None), \
             mock.patch.object(lyrics.lrclib, "lyrics", return_value=LRC) as lr:
            self.assertEqual(lyrics.fetch_lyrics("A", "S", 100), LRC)
        attempts = lr.call_args[0][0]
        self.assertEqual(attempts, [{"track_name": "S", "artist_name": "A"},
                                    {"q": "S"}, {"q": "A S"}])

    def test_not_found_is_not_cached(self):
        with mock.patch.object(lyrics.netease, "lyrics", return_value=None), \
             mock.patch.object(lyrics.lrclib, "lyrics", return_value=None):
            self.assertIsNone(lyrics.fetch_lyrics("A", "S", 100))
        self.assertFalse(os.path.exists(lyrics.cache_path("A", "S")))


class LoaderTest(unittest.TestCase):
    def wait(self, loader, song):
        for _ in range(200):
            state, words = loader.get(song, 100)
            if state != "loading":
                return state, words
            time.sleep(0.01)
        self.fail("loader never finished")

    def test_found(self):
        loader = lyrics.LyricsLoader(fetch=lambda a, t, length: LRC)
        self.assertEqual(loader.get(("A", "S"), 100), ("loading", None))
        state, words = self.wait(loader, ("A", "S"))
        self.assertEqual(state, "ok")
        self.assertEqual([w[1] for w in words], ["hello", "world"])

    def test_missing_is_retried_later(self):
        calls = []
        loader = lyrics.LyricsLoader(fetch=lambda a, t, length: calls.append(1))
        self.assertEqual(self.wait(loader, ("A", "S"))[0], "missing")
        self.assertEqual(loader.get(("A", "S"), 100)[0], "missing")
        self.assertEqual(len(calls), 1)
        loader.failed_at[("A", "S")] -= loader.RETRY_AFTER
        self.assertEqual(loader.get(("A", "S"), 100)[0], "loading")


if __name__ == "__main__":
    unittest.main()
