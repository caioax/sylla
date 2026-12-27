import unittest

from sylla.font import GLYPH_H, GLYPH_W, glyph, normalize
from sylla.render import make_sizes, pick_size, render_big


class CyrillicFont(unittest.TestCase):
    def test_every_russian_letter_has_a_glyph(self):
        for c in "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ":
            g = glyph(c)
            self.assertIsNotNone(g, c)
            self.assertEqual(len(g), GLYPH_H, c)
            self.assertTrue(all(len(r) == GLYPH_W for r in g), c)

    def test_lowercase_is_upper_cased(self):
        self.assertEqual(normalize("молчат дома"), "МОЛЧАТ ДОМА")
        self.assertEqual(normalize("ёлка"), "ЁЛКА")
        self.assertEqual(normalize("йод"), "ЙОД")

    def test_cyrillic_is_not_dropped(self):
        self.assertEqual(normalize("Судно!"), "СУДНО!")

    def test_big_letters_are_drawn(self):
        sizes = make_sizes(1.5)
        size = pick_size(sizes, 100, 24, 14)
        art = render_big("Судно", size, sizes, 100, 24)
        self.assertTrue(art)
        self.assertTrue(any("█" in line or "▌" in line for line in art))


if __name__ == "__main__":
    unittest.main()
