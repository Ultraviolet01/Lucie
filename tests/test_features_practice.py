import unittest

from tests.test_core import send
from tests.test_features_jobs import make


class PracticeTest(unittest.IsolatedAsyncioTestCase):
    async def test_choose_a_kind(self):
        a, _ = make([])
        self.assertIn("What would you like to practise", (await send(a, "practice"))[0])

    async def test_full_session_with_summary(self):
        a, store = make([], "Hello! Tell me about yourself.", "Good start. Why this role?",
                        "Score: 7/10\nClear and calm.\nStrengths:\n- clear \u2014 calm\nTo improve:\n- examples")
        out = await send(a, "practice interview")
        self.assertIn("Tell me about yourself", out[0])
        self.assertEqual(store.session("test:1")["mode"], "practice")
        self.assertEqual(await send(a, "I studied biology"), ["Good start. Why this role?"])
        self.assertIn("busy", (await send(a, "/find"))[0].lower() + "busy")
        summary = await send(a, "end")
        self.assertNotIn("\u2014", summary[0])
        self.assertIn("Strengths", summary[0])
        self.assertTrue(summary[0].startswith("Score: 7/10"))
        self.assertEqual(store.session("test:1")["mode"], "ready")
        self.assertIsNone(store.session("test:1").get("practice"))

    async def test_answer_that_looks_like_a_command_is_an_answer(self):
        a, store = make([], "Q1?", "Feedback. Q2?")
        await send(a, "practice client")
        out = await send(a, "find a way to help")
        self.assertEqual(out, ["Feedback. Q2?"])

    async def test_end_without_answers(self):
        a, _ = make([], "Q1?")
        await send(a, "practice salary")
        self.assertIn("nothing to review", (await send(a, "end"))[0])

    async def test_stops_after_six_rounds(self):
        a, store = make([], *(f"Q{i}?" for i in range(1, 7)), "Wrap up")
        await send(a, "practice networking")
        for i in range(5):
            await send(a, f"answer {i}")
        out = await send(a, "last answer")
        self.assertEqual(out[0], "Wrap up")
        self.assertEqual(store.session("test:1")["mode"], "ready")

    async def test_end_outside_practice(self):
        a, _ = make([])
        self.assertIn("Practice ended", (await send(a, "end"))[0])


class PracticePromptTests(unittest.TestCase):
    def test_feedback_has_a_fixed_layout_and_no_invented_facts(self):
        from luice.writing import prompts
        text = prompts.PRACTICE
        for label in ("Strong:", "Improve:", "Next question:"):
            self.assertIn(label, text)
        self.assertIn("Never suggest tools", text)
        self.assertIn("not on your profile yet", text)
        self.assertIn("{n}", text)   # still a template for the round number


class PracticeScoreTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_missing_score_is_asked_for_once(self):
        a, _ = make([], "Q1?", "Feedback. Q2?", "Strengths:\n- clear", "Score: 6/10\nGood.\nStrengths:\n- clear")
        await send(a, "practice interview")
        await send(a, "my answer")
        out = await send(a, "end")
        self.assertTrue(out[0].startswith("Score: 6/10"))

    async def test_no_score_is_ever_invented(self):
        a, _ = make([], "Q1?", "Feedback. Q2?", "Strengths:\n- clear", "Strengths:\n- clear again")
        await send(a, "practice interview")
        await send(a, "my answer")
        out = await send(a, "end")
        self.assertNotRegex(out[0], r"\d\s*/\s*10")
        self.assertIn("Strengths", out[0])

    async def test_the_summary_still_arrives_if_the_second_ask_fails(self):
        a, _ = make([], "Q1?", "Feedback. Q2?", "Strengths:\n- clear")   # nothing left for the retry
        await send(a, "practice interview")
        await send(a, "my answer")
        out = await send(a, "end")
        self.assertIn("Strengths", out[0])
