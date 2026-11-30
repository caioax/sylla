import os
import tempfile
import time
import types
import unittest
from unittest import mock

from sylla import lyrics
from sylla.net import Offline

LRC = "[00:01.00]hello world"


def provider(result=None, error=None):
    def find(query):
        provider.queries.append(query)
        if error:
            raise error
        return result
    provider = types.SimpleNamespace(NAME="fake", find=find, queries=[])
    return provider


class CleanTest(unittest.TestCase):
    def test_clean_title(self):
        self.assertEqual(lyrics.clean_title("Song (Official Video) | Channel"), "Song")
        self.assertEqual(lyrics.clean_title("Música (Ao Vivo) [Lyric Video]"), "Música")
        self.assertEqual(lyrics.clean_title("Song (feat. X)"), "Song (feat. X)")

    def test_clean_artist(self):
        for a in ("Adele - Topic", "AdeleVEVO", "Adele Official"):
            self.assertEqual(lyrics.clean_artist(a), "Adele")

    def test_query_guesses_youtube_title_first(self):
        q = lyrics.make_query("Some Channel", "Artist - Song (Official Video)", 100)
        self.assertEqual(q.pairs, (("Artist", "Song"), ("Some Channel", "Artist - Song")))
        self.assertEqual((q.clean_artist, q.clean_title), ("Some Channel", "Artist - Song"))
        self.assertEqual(lyrics.make_query("", "Song", None).pairs, ())
        self.assertEqual(lyrics.make_query("", "Song", None).length, 0.0)


class SearchTest(unittest.TestCase):
    Q = lyrics.make_query("A", "S", 100)

    def test_first_provider_with_lyrics_wins(self):
        first, second = provider(None), provider(LRC)
        third = provider("other")
        self.assertEqual(lyrics.search(self.Q, (first, second, third)), LRC)
        self.assertEqual(len(third.queries), 0)

    def test_broken_or_offline_provider_is_skipped(self):
        broken, down = provider(error=KeyError("id")), provider(error=Offline("dns"))
        self.assertEqual(lyrics.search(self.Q, (broken, down, provider(LRC))), LRC)

    def test_offline_only_when_every_provider_is(self):
        down = (provider(error=Offline("x")), provider(error=Offline("y")))
        with self.assertRaises(Offline):
            lyrics.search(self.Q, down)
        self.assertIsNone(lyrics.search(self.Q, (provider(error=Offline("x")), provider(None))))

    def test_real_providers_build_their_searches(self):
        q = lyrics.make_query("Chan", "Art - Song", 100)
        with mock.patch.object(lyrics.netease, "lyrics", return_value=None) as ne:
            self.assertIsNone(lyrics.netease.find(q))
        self.assertEqual([c.args for c in ne.call_args_list],
                         [("Art", "Song", 100), ("Chan", "Art - Song", 100)])
        with mock.patch.object(lyrics.lrclib, "lyrics", return_value=LRC) as lr:
            self.assertEqual(lyrics.lrclib.find(q), LRC)
        self.assertEqual(lr.call_args.args[0], [
            {"track_name": "Song", "artist_name": "Art"},
            {"track_name": "Art - Song", "artist_name": "Chan"},
            {"q": "Art - Song"}, {"q": "Chan Art - Song"}])


class FetchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        patcher = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_cache_follows_xdg(self):
        self.assertEqual(lyrics.cache_dir(), os.path.join(self.tmp, "sylla"))
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": ""}):
            self.assertEqual(lyrics.cache_dir(), os.path.expanduser("~/.cache/sylla"))

    def test_found_lyrics_are_cached(self):
        online = []

        def search(query, providers=lyrics.PROVIDERS):
            if providers is lyrics.PROVIDERS:
                online.append(query)
                return LRC
            return None
        with mock.patch.object(lyrics, "search", search):
            self.assertEqual(lyrics.fetch_lyrics("A", "S", 100), LRC)
            self.assertEqual(lyrics.fetch_lyrics("A", "S", 100), LRC)
        self.assertEqual(len(online), 1)  # the second time came from the cache
        self.assertTrue(os.path.exists(lyrics.cache_path("A", "S")))

    def test_not_found_is_not_cached(self):
        with mock.patch.object(lyrics, "search", return_value=None):
            self.assertIsNone(lyrics.fetch_lyrics("A", "S", 100))
        self.assertFalse(os.path.exists(lyrics.cache_path("A", "S")))

    def test_unwritable_cache_still_returns_lyrics(self):
        with open(os.path.join(self.tmp, "sylla"), "w"):  # a file where the dir should be
            pass
        with mock.patch.object(lyrics, "search", return_value=LRC):
            self.assertEqual(lyrics.fetch_lyrics("A", "S", 100), LRC)


class LoaderTest(unittest.TestCase):
    def wait(self, loader, song):
        for _ in range(200):
            state, words = loader.get(song, 100)
            if state != "loading":
                return state, words
            time.sleep(0.01)
        self.fail("loader never finished")

    def test_found(self):
        loader = lyrics.LyricsLoader(fetch=lambda a, t, length, url: LRC)
        self.assertEqual(loader.get(("A", "S"), 100), ("loading", None))
        state, words = self.wait(loader, ("A", "S"))
        self.assertEqual(state, "ok")
        self.assertEqual([w[1] for w in words], ["hello", "world"])

    def test_missing_is_retried_later(self):
        calls = []
        loader = lyrics.LyricsLoader(fetch=lambda a, t, length, url: calls.append(1))
        self.assertEqual(self.wait(loader, ("A", "S"))[0], "missing")
        self.assertEqual(loader.get(("A", "S"), 100)[0], "missing")
        self.assertEqual(len(calls), 1)
        when, why = loader.failed[("A", "S")]
        loader.failed[("A", "S")] = (when - loader.RETRY_AFTER["missing"], why)
        self.assertEqual(loader.get(("A", "S"), 100)[0], "loading")

    def test_offline_is_its_own_state(self):
        def fetch(a, t, length, url):
            raise Offline("no network")
        loader = lyrics.LyricsLoader(fetch=fetch)
        self.assertEqual(self.wait(loader, ("A", "S"))[0], "offline")
        self.assertLess(loader.RETRY_AFTER["offline"], loader.RETRY_AFTER["missing"])

    def test_a_crash_does_not_leave_it_loading(self):
        loader = lyrics.LyricsLoader(fetch=lambda a, t, length, url: 1 / 0)
        self.assertEqual(self.wait(loader, ("A", "S"))[0], "missing")


if __name__ == "__main__":
    unittest.main()
