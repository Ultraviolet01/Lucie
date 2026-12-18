import unittest

from luice.commands import button_text, parse
from luice.limits import RateLimiter


class ParseTest(unittest.TestCase):
    def test_commands(self):
        cases = {
            "find": ("find", ""), "/find data analyst": ("find", "data analyst"), "Find remote design": ("find", "remote design"),
            "find more": ("find", "more"), "more": ("find", "more"), "/more": ("find", "more"), "daily 08:00": ("daily", "08:00"),
            "applied 1 3": ("applied", "1 3"), "/start@luice_bot": ("start", ""), "/update I know React": ("update", "I know React"),
            "no portfolio": ("portfolio", "none"), "forget me": ("reset", ""), "Forget me confirm": ("reset", "confirm"),
            "🔍 Find jobs": ("find", ""), "❓ Help": ("help", ""), "🎤 Practice interview": ("practice", "interview"),
            "/jobs": ("find", ""), "/cover 2": ("proposal", "2"), "end": ("end", ""),
        }
        for text, expected in cases.items():
            self.assertEqual(parse(text), expected, text)

    def test_conversation_is_not_a_command(self):
        for text in ("update on my application?", "update I know React", "email me when you find something in the morning please",
                     "find out what a data analyst does day to day in a bank", "apply to jobs in Lagos", "more please, show me different ones", "add python to my skills",
                     "help me write a cv for a nursing job please thanks", "profile\nextra", "can you find me a job?", "hello world"):
            self.assertIsNone(parse(text), text)

    def test_button_text(self):
        self.assertEqual(button_text("⏰ Daily updates"), "daily")
        self.assertIsNone(button_text("daily updates please"))


class LimiterTest(unittest.TestCase):
    def test_minute_and_day(self):
        rl = RateLimiter(2, 3)
        self.assertEqual([rl.allow("a", t) for t in (0, 1, 2)], [True, True, False])
        self.assertTrue(rl.allow("a", 100))
        self.assertFalse(rl.allow("a", 200))      # a fourth in the day
        self.assertTrue(rl.allow("b", 200))       # others unaffected
        self.assertTrue(rl.allow("a", 100_000))   # a day later
        self.assertTrue(all(RateLimiter(0, 0).allow("x", t) for t in range(100)))


if __name__ == "__main__":
    unittest.main()


class NewCommandsTest(unittest.TestCase):
    def test_startups_skills_and_cv_commands(self):
        self.assertEqual(parse("startups"), ("startups", ""))
        self.assertEqual(parse("startups all"), ("startups", "all"))
        self.assertEqual(parse("/funded"), ("startups", ""))
        self.assertEqual(parse("skills"), ("skills", ""))
        self.assertEqual(parse("/cv"), ("cvtips", ""))
        self.assertEqual(parse("cvtips"), ("cvtips", ""))

    def test_a_sentence_starting_with_skills_is_conversation(self):
        self.assertIsNone(parse("skills I have are excel and python"))
        self.assertIsNone(parse("startups in lagos hiring designers?"))
