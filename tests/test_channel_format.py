import unittest

from luice.channels.format import messages, split, to_html


class FormatTest(unittest.TestCase):
    def test_bold_and_escaping(self):
        self.assertEqual(to_html("**Job 1: A & B <x>**"), "<b>Job 1: A &amp; B &lt;x&gt;</b>")

    def test_listing_text_cannot_inject_tags(self):
        self.assertEqual(to_html("<b>hi</b> <script>"), "&lt;b&gt;hi&lt;/b&gt; &lt;script&gt;")

    def test_unpaired_markers_stay_literal(self):
        self.assertEqual(to_html("a ** b"), "a ** b")

    def test_every_piece_fits_after_escaping(self):
        text = "\n\n".join("Tom & Jerry <3 " * 40 for _ in range(30))
        for out in messages([text]):
            self.assertLessEqual(len(out), 4096)
        # nothing is lost
        words = lambda t: t.replace("\n", " ").split()
        self.assertEqual(sum(len(words(p)) for p in split(text)), len(words(text)))

    def test_escape_heavy_text_still_fits(self):
        for out in messages(["<" * 9000]):
            self.assertLessEqual(len(out), 4096)

    def test_one_long_word_is_cut(self):
        pieces = split("x" * 10000)
        self.assertGreater(len(pieces), 2)
        self.assertEqual("".join(pieces), "x" * 10000)

    def test_short_text_is_one_piece(self):
        self.assertEqual(split("hello"), ["hello"])
        self.assertEqual(split("   "), [])
