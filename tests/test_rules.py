import unittest

from luice.rules import (clean_dashes, drop_sentences_with, enforce, forbidden_pattern, links_in,
                         remove_unknown_links, with_portfolio)


class RulesTest(unittest.TestCase):
    def test_dashes(self):
        self.assertEqual(clean_dashes("I built it \u2014 and it worked."), "I built it, and it worked.")
        self.assertEqual(clean_dashes("2019\u20132021"), "2019-2021")
        self.assertEqual(clean_dashes("a - b"), "a, b")
        self.assertEqual(clean_dashes("Tips:\n- first"), "Tips:\n- first")  # list bullets stay

    def test_links_in_ignores_email_domains(self):
        self.assertEqual(links_in("see https://a.dev/x, and mail me@b.com or visit c.io."), ["https://a.dev/x", "c.io"])

    def test_unknown_links_removed_known_kept(self):
        out = remove_unknown_links("Work: https://me.dev and https://fake.example/job, mail x@y.com or ceo@acme.com",
                                   ["me.dev"], known_text="contact ceo@acme.com")
        self.assertIn("https://me.dev", out)
        self.assertNotIn("fake.example", out)
        self.assertIn("ceo@acme.com", out)
        self.assertIn("the right contact", out)

    def test_forbidden_words_drop_only_their_sentences(self):
        pat = forbidden_pattern(["Nigeria"])
        out = drop_sentences_with("I studied in Nigeria. I like Python. Hire me.", pat)
        self.assertEqual(out, "I like Python. Hire me.")
        self.assertEqual(drop_sentences_with("anything", forbidden_pattern([])), "anything")

    def test_portfolio_inserted_before_tips_once(self):
        out = with_portfolio("Hello.\nTips:\n- one", "https://me.dev")
        self.assertEqual(out, "Hello.\n\nYou can see my work here: https://me.dev\nTips:\n- one")
        self.assertEqual(with_portfolio(out, "https://me.dev"), out)
        self.assertEqual(with_portfolio("Hi", None), "Hi")

    def test_enforce_everything(self):
        out = enforce("Hi \u2014 see https://fake.example now.", allowed_links=[], portfolio="https://me.dev")
        self.assertNotIn("\u2014", out)
        self.assertNotIn("fake.example", out)
        self.assertTrue(out.endswith("https://me.dev"))


if __name__ == "__main__":
    unittest.main()
