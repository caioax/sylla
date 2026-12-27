import unittest

from sylla.lrc import build_words, current_word, parse_lrc, split_tokens, syllables


class ParseTest(unittest.TestCase):
    def test_lines_are_sorted_and_repeated_tags_expand(self):
        lines = parse_lrc("[ar:Someone]\n[00:30.00]chorus\n[00:05.50][01:00]again\nno tag")
        self.assertEqual(lines, [(5.5, "again"), (30.0, "chorus"), (60.0, "again")])


class SyllablesTest(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(syllables("hello"), 2)
        self.assertEqual(syllables("coração"), 3)
        self.assertEqual(syllables("rhythm"), 1)  # "y" counts as a vowel
        self.assertEqual(syllables("hmm"), 1)     # never zero
        self.assertEqual(syllables("日本語"), 3)
        self.assertEqual(syllables("судно"), 2)    # Cyrillic: one per vowel
        self.assertEqual(syllables("молчат"), 2)
        self.assertEqual(syllables("йод"), 1)      # "й" is a consonant
        self.assertEqual(syllables("ёлка"), 2)

    def test_cjk_runs_become_chunks(self):
        self.assertEqual(split_tokens("hello world"), ["hello", "world"])
        self.assertEqual(split_tokens("日本語"), ["日本語"])
        chunks = split_tokens("日本語の歌詞です")
        self.assertEqual("".join(chunks), "日本語の歌詞です")
        self.assertTrue(all(2 <= len(c) <= 3 for c in chunks))


class BuildWordsTest(unittest.TestCase):
    def test_per_line_words_are_spread_in_order(self):
        words = build_words([(10.0, "hello my friend"), (20.0, "next")])
        first = [w for w in words if w[0] < 20]
        self.assertEqual([w[1] for w in first], ["hello", "my", "friend"])
        self.assertEqual(first[0][0], 10.0)
        self.assertEqual([w[3] for w in first], [0, 1, 2])
        self.assertEqual(first[0][2], ("hello", "my", "friend"))
        times = [w[0] for w in words]
        self.assertEqual(times, sorted(times))
        self.assertLess(first[-1][0], 20.0 - 0.15)

    def test_time_is_split_by_syllables(self):
        # hel-lo (2) my (1) friend (1): my starts 2/4 into the line, friend 3/4
        words = build_words([(10.0, "hello my friend"), (20.0, "next")])
        t0, t1, t2 = (w[0] for w in words[:3])
        self.assertAlmostEqual((t1 - t0) / (t2 - t0), 2 / 3)

    def test_empty_line_is_an_instrumental_gap(self):
        self.assertEqual(build_words([(3.0, "")]), [(3.0, "", (), -1)])

    def test_per_word_tags_are_used_exactly(self):
        words = build_words(parse_lrc("[00:01.00]<00:01.00>Hello <00:01.80>world"))
        self.assertEqual([(w[0], w[1]) for w in words], [(1.0, "Hello"), (1.8, "world")])
        self.assertEqual(words[1][2], ("Hello", "world"))

    def test_current_word(self):
        words = build_words(parse_lrc("[00:01.00]<00:01.00>a <00:02.00>b <00:03.00>c"))
        self.assertIsNone(current_word(words, 0.5))
        self.assertEqual(current_word(words, 1.0)[1], "a")
        self.assertEqual(current_word(words, 2.5)[1], "b")
        self.assertEqual(current_word(words, 99)[1], "c")
        self.assertIsNone(current_word([], 5))


if __name__ == "__main__":
    unittest.main()
