import json
import unittest

from tests.test_core import send
from tests.test_features_jobs import make


class UpdateTest(unittest.IsolatedAsyncioTestCase):
    async def test_update_adds_facts_and_clears_cached_profile_text(self):
        a, store = make([], json.dumps({"skills": ["react", "python"], "experience": "Intern at Paystack",
                                        "location": "Abuja", "remote_ok": True}))
        store.update_session("test:1", {"profile_text": "old"})
        out = await send(a, "/update I also know React and was an intern at Paystack")
        p = store.profile("test:1")
        self.assertIn("react", p["skills"])
        self.assertIn("python", p["skills"])  # the original skill is kept
        self.assertEqual(p["experience"], "Intern at Paystack")
        self.assertEqual(p["location"], "Lagos, Nigeria")   # the model guessed Abuja; they never said it
        self.assertIsNone(store.session("test:1").get("profile_text"))
        self.assertIn("Added to your profile", out[0])

    async def test_update_takes_place_and_remote_only_from_their_words(self):
        a, store = make([], json.dumps({"location": "Abuja, Nigeria", "remote_ok": False}))
        await send(a, "/update I moved to Abuja, Nigeria and I'm not open to remote work")
        p = store.profile("test:1")
        self.assertEqual(p["location"], "Abuja, Nigeria")
        self.assertFalse(p["remote_ok"])

    async def test_update_keeps_a_link_only_if_they_wrote_it(self):
        a, store = make([], json.dumps({"skills": ["figma"], "portfolio": "https://fake.example"}))
        await send(a, "/update I know figma, see github.com/ada")
        self.assertEqual(store.profile("test:1")["portfolio"], "https://github.com/ada")
        a2, store2 = make([], json.dumps({"skills": ["figma"], "portfolio": "https://fake.example"}))
        await send(a2, "/update I know figma")
        self.assertNotIn("portfolio", store2.profile("test:1"))

    async def test_update_with_nothing_new_or_nothing_given(self):
        a, _ = make([], json.dumps({"skills": ["python"]}))
        self.assertIn("Tell me what's new", (await send(a, "/update"))[0])
        self.assertIn("couldn't find anything new", (await send(a, "/update I like python"))[0])


class TalkTest(unittest.IsolatedAsyncioTestCase):
    async def test_ordinary_message_is_answered_with_profile_and_history(self):
        a, store = make([], "Start with two projects. See https://invented.example", "Second answer.")
        out = await send(a, "How do I make my CV stand out?")
        self.assertIn("Start with two projects", out[0])
        self.assertNotIn("invented.example", out[0])
        await send(a, "And what about LinkedIn?")
        history = store.recent_messages("test:1", 10)
        self.assertEqual([m["role"] for m in history], ["user", "assistant", "user", "assistant"])

    async def test_model_down_gives_the_busy_message(self):
        a, _ = make([])
        self.assertIn("busy", (await send(a, "how do I negotiate pay?"))[0])

    async def test_command_word_in_a_sentence_is_a_conversation(self):
        a, _ = make([], "Sure.")
        self.assertEqual(await send(a, "Can you find me a way to learn SQL faster, I am stuck?"), ["Sure."])
