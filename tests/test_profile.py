import unittest

from luice.profile import brief, merge, parse_place, remote_preference


class MergeTest(unittest.TestCase):
    def test_lists_union_without_duplicates_and_text_replaces(self):
        p = merge({"skills": ["Python"], "name": "Ada"}, {"skills": ["python", "SQL"], "name": "Ada B"})
        self.assertEqual(p, {"skills": ["Python", "SQL"], "name": "Ada B"})

    def test_unknown_keys_and_empty_values_are_ignored(self):
        p = merge({"name": "Ada"}, {"admin": True, "name": "  ", "skills": [], "goals": None})
        self.assertEqual(p, {"name": "Ada"})

    def test_links_only_when_the_user_wrote_them(self):
        self.assertNotIn("portfolio", merge({}, {"portfolio": "https://made.up"}))
        self.assertEqual(merge({}, {"portfolio": "https://me.dev"}, allow_links=True)["portfolio"], "https://me.dev")

    def test_flag_must_be_a_real_boolean(self):
        self.assertEqual(merge({}, {"remote_ok": "false"}), {})
        self.assertIs(merge({}, {"remote_ok": False})["remote_ok"], False)

    def test_brief(self):
        text = brief({"name": "Ada", "skills": ["Python", "SQL"], "remote_ok": False, "portfolio": "x"})
        self.assertEqual(text, "name: Ada\nskills: Python, SQL\nopen to remote: no")
        self.assertEqual(brief({}), "(nothing known yet)")


class PlaceTest(unittest.TestCase):
    def test_places(self):
        self.assertEqual(parse_place("Ilorin, Nigeria, yes remote"), ("Ilorin", "Nigeria"))
        self.assertEqual(parse_place("I live in Accra Ghana"), ("Accra", "Ghana"))
        self.assertEqual(parse_place("Kenya"), ("", "Kenya"))
        self.assertEqual(parse_place("Kano"), ("Kano", ""))
        self.assertEqual(parse_place("I'm in Port Harcourt, Nigeria"), ("Port Harcourt", "Nigeria"))
        self.assertEqual(parse_place(""), ("", ""))

    def test_remote_preference(self):
        self.assertIs(remote_preference("Lagos, yes remote"), True)
        self.assertIs(remote_preference("Kano, no remote"), False)
        self.assertIs(remote_preference("Kano, Nigeria"), None)
        self.assertIs(remote_preference("Nnewi, I'm not far from Onitsha, yes remote"), True)

    def test_remote_and_local_together_is_open_to_remote(self):
        self.assertIs(remote_preference("Ilorin, Nigeria\n\nI want remote work and also local onsite work"), True)
        self.assertIs(remote_preference("Lagos, I'm looking for remote or on-site roles"), True)
        self.assertIs(remote_preference("Remote"), True)

    def test_no_remote_in_other_words_stays_no(self):
        self.assertIs(remote_preference("Lagos, I don't want remote work"), False)
        self.assertIs(remote_preference("Kano, on-site only"), False)
        self.assertIs(remote_preference("Kano, not interested in remote"), False)
        self.assertIs(remote_preference("Enugu, no remote please"), False)


if __name__ == "__main__":
    unittest.main()


class PortfolioTest(unittest.TestCase):
    def test_find_portfolio(self):
        from luice.profile import find_portfolio
        self.assertEqual(find_portfolio("I code. github.com/ada and linkedin.com/in/ada"), "https://github.com/ada")
        self.assertEqual(find_portfolio("Portfolio: https://ada-designs.com"), "https://ada-designs.com")
        self.assertIsNone(find_portfolio("Find me on linkedin.com/in/ada or https://t.me/ada"))
        self.assertIsNone(find_portfolio("I studied at https://unilorin.edu.ng"))
        self.assertIsNone(find_portfolio(""))
