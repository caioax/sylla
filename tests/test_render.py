import unittest

from sylla.font import ABOVE, BODY_H, FONT, GLYPH_H, GLYPH_W, glyph, normalize
from sylla.render import (art_height, letters_per_line, make_sizes, pick_size,
                          render_big, render_with, rows_needed, word_width)


class FontTest(unittest.TestCase):
    def test_every_glyph_is_5x7(self):
        for ch, rows in FONT.items():
            self.assertEqual(len(rows), BODY_H, ch)
            for row in rows:
                self.assertEqual(len(row), GLYPH_W, ch)
                self.assertLessEqual(set(row), {".", "#"}, ch)

    def test_normalize_keeps_drawable_accents(self):
        self.assertEqual(normalize("coração"), "CORAÇÃO")
        self.assertEqual(normalize("¿qué? über ñandú"), "¿QUÉ? ÜBER ÑANDÚ")
        self.assertEqual(normalize("cafe\u0301"), "CAFÉ")  # decomposed input
        self.assertEqual(normalize("Ångström"), "ANGSTRÖM")  # no ring: plain A
        self.assertEqual(normalize("don’t"), "DON'T")
        self.assertEqual(normalize("日本"), "")
        self.assertEqual(normalize("a+b"), "AB")

    def test_glyphs_have_the_same_height(self):
        for c in "AÃÁÀÂÄÇÑÉ¿¡?":
            g = glyph(c)
            self.assertEqual(len(g), GLYPH_H, c)
        self.assertEqual(glyph("Ã")[ABOVE:ABOVE + BODY_H], FONT["A"])
        self.assertNotIn("#", "".join(glyph("A")[:ABOVE]))
        self.assertIn("#", "".join(glyph("Ã")[:ABOVE]))
        self.assertIn("#", "".join(glyph("Ç")[-2:]))
        self.assertIsNone(glyph("Å"))
        self.assertIsNone(glyph("+"))


class SizesTest(unittest.TestCase):
    def test_sizes_go_from_biggest_to_smallest(self):
        sizes = make_sizes(1.5)
        self.assertEqual(sizes[0], (36, 12))
        self.assertEqual(sizes[-1], (3, 1))
        self.assertEqual(sizes, sorted(sizes, reverse=True))

    def test_sizes_have_no_duplicates_when_narrow(self):
        sizes = make_sizes(0.1)
        self.assertEqual(len(sizes), len(set(sizes)))

    def test_pick_size_fits_the_reference_word(self):
        sizes = make_sizes(1.5)
        qx, qy = pick_size(sizes, 200, 60, 14)
        self.assertLessEqual(word_width(14, qx), 198)
        self.assertLessEqual(art_height(qy), 58)
        bigger = sizes[sizes.index((qx, qy)) - 1]
        self.assertGreater(word_width(14, bigger[0]), 198)

    def test_pick_size_forced_and_tiny_window(self):
        sizes = make_sizes(1.5)
        self.assertEqual(pick_size(sizes, 80, 24, 14, forced=1), sizes[-1])
        self.assertEqual(pick_size(sizes, 80, 24, 14, forced=12), sizes[0])
        self.assertEqual(pick_size(sizes, 3, 2, 14), sizes[-1])


class RenderTest(unittest.TestCase):
    def test_single_letter_at_smallest_size(self):
        # qx=2, qy=2: one font pixel = one terminal cell
        art = render_with("I", 2, 2, 80, 24)
        self.assertEqual(len(art), GLYPH_H)
        self.assertEqual(art[:ABOVE], [""] * ABOVE)  # room for accents
        self.assertEqual(art[ABOVE], " ███")
        self.assertEqual(art[ABOVE + 1], "  █")

    def test_single_line_keeps_full_height_wrapped_words_trim(self):
        self.assertEqual(len(render_with("A", 2, 2, 80, 24)), GLYPH_H)
        self.assertEqual(len(render_with("Ã", 2, 2, 80, 24)), GLYPH_H)
        self.assertEqual(rows_needed("AB"), range(ABOVE, GLYPH_H - 2))
        self.assertEqual(rows_needed("Ç"), range(ABOVE, GLYPH_H))
        self.assertEqual(rows_needed("CORAÇÃO"), range(0, GLYPH_H))
        cols = 2 + 6 * 2  # two letters per line at qx=2
        art = render_with("ABCD", 2, 2, cols, 100)
        self.assertEqual(len(art), 2 * BODY_H + 1)

    def test_output_fits_the_window(self):
        sizes = make_sizes(1.5)
        for cols, rows in [(40, 12), (80, 24), (200, 60)]:
            size = pick_size(sizes, cols, rows, 14)
            for word in ["hi", "coração", "supercalifragilistic", "x" * 50]:
                art = render_big(word, size, sizes, cols, rows)
                if art is None:  # must wrap even at the smallest size and still
                    # doesn't fit: the screen falls back to plain text
                    self.assertGreater(len(normalize(word)), letters_per_line(cols, sizes[-1][0]))
                    continue
                self.assertLessEqual(len(art), rows)
                self.assertLessEqual(max(len(l) for l in art), cols)

    def test_long_word_wraps_onto_more_lines(self):
        cols = 40
        per_line = letters_per_line(cols, 3)
        art = render_with("X" * (per_line + 1), 3, 1, cols, 100)
        self.assertIn("", art)  # the gap between the two lines of letters

    def test_does_not_fit_returns_none(self):
        self.assertIsNone(render_with("WORD", 36, 12, 80, 5))

    def test_nothing_to_draw(self):
        sizes = make_sizes(1.5)
        self.assertIsNone(render_big("日本語", sizes[0], sizes, 80, 24))


if __name__ == "__main__":
    unittest.main()
