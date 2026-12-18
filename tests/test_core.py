import json
import unittest

from luice.chat import ChatClient
from luice.config import Provider, Settings
from luice.core import Lucie
from luice.store import Store
from tests.test_writing_documents import chat

EXTRACTED = json.dumps({"name": "X", "background": "Computer science", "skills": ["python", "sql"],
                        "roles": ["data analyst"], "keywords": ["data analyst"]})


def app(*replies, clock=None):
    client, seen = chat(*replies)
    store = Store()
    settings = Settings.from_env({"LLM_1_API_KEY": "k", "LLM_1_BASE_URL": "https://p.example", "LLM_1_MODEL": "m"})
    kwargs = {"clock": clock} if clock else {}
    return Lucie(store, client, settings, **kwargs), store, seen


async def send(a, text, who="1"):
    return await a.handle("test", who, text)


class CoreTest(unittest.IsolatedAsyncioTestCase):
    async def test_onboarding_end_to_end(self):
        a, store, _ = app(EXTRACTED, "Ada is a data analyst.")
        first = await send(a, "hi")
        self.assertTrue(first[0].startswith("Welcome!"))                     # the commands come first
        for word in ("/find", "/startups", "/proposal 1", "/email 1", "/skills", "/cvtips", "/practice", "/reset"):
            self.assertIn(word, first[0])
        self.assertIn("What's your name", first[1])                          # then the introduction
        self.assertIn("Nice to meet you, Ada", (await send(a, "Ada"))[0])
        intro = await send(a, "I studied computer science, I know python and sql, I want remote data analyst work")
        self.assertIn("city and country", intro[0])
        out = await send(a, "Ilorin, Nigeria, yes remote")
        self.assertEqual(out[1], "Ada is a data analyst.")
        profile = store.profile("test:1")
        self.assertEqual(profile["name"], "Ada")
        self.assertEqual(profile["location"], "Ilorin, Nigeria")
        self.assertTrue(profile["remote_ok"])
        self.assertEqual(store.session("test:1")["mode"], "ready")

    async def test_start_for_a_known_user_sends_greeting_then_command_list(self):
        a, store, _ = app()
        store.ensure_user("test:1")
        store.update_profile("test:1", {"name": "Moshood Ade"})
        store.update_session("test:1", {"mode": "ready"})
        out = await send(a, "/start")
        self.assertTrue(out[0].startswith("Hi Moshood!"))                    # what it always sent
        self.assertIn("What can I help you with today?", out[0])
        self.assertTrue(out[1].startswith("**Lucie commands**"))             # plus the command list
        for line in ("/start — ", "/find — ", "/startups — ", "/proposal — ", "/email — ", "/help — "):
            self.assertIn(line, out[1])
        self.assertEqual(len(await send(a, "hello")), 1)                     # only /start adds the list

    async def test_commands_and_links_are_not_names(self):
        a, store, _ = app()
        await send(a, "hi")
        self.assertIn("call you", (await send(a, "https://example.com"))[0])
        self.assertIn("call you", (await send(a, "one two three four five six"))[0])
        self.assertIn("finish setting you up", (await send(a, "/find"))[0])

    async def test_link_only_intro_is_refused_and_short_intro_asked_once(self):
        a, store, _ = app()
        await send(a, "hi"); await send(a, "Ada")
        self.assertIn("can't open links", (await send(a, "https://linkedin.com/in/ada"))[0])
        self.assertIn("a bit more", (await send(a, "I code"))[0])
        self.assertIn("city and country", (await send(a, "I code"))[0])

    async def test_model_failure_keeps_location_and_still_finishes(self):
        a, store, _ = app()  # empty queue: every model call fails
        await send(a, "hi"); await send(a, "Ada")
        await send(a, "I studied biology, python and statistics, want data jobs")
        await send(a, "Lagos, Nigeria")
        self.assertEqual(store.profile("test:1")["location"], "Lagos, Nigeria")

    async def test_privacy_reset_and_confirm(self):
        a, store, _ = app()
        await send(a, "hi")
        self.assertIn("Chat messages are deleted", (await send(a, "privacy"))[0])
        self.assertIn("forget me confirm", (await send(a, "forget me"))[0])
        self.assertTrue(store.exists("test:1"))
        self.assertIn("deleted everything", (await send(a, "forget me confirm"))[0])
        self.assertFalse(store.exists("test:1"))

    async def test_tappable_reset_wipes_everything_and_start_begins_again(self):
        a, store, _ = app()
        store.ensure_user("test:1")
        store.update_profile("test:1", {"name": "Moshood"})
        store.update_session("test:1", {"mode": "ready", "shown": {"19": {}}, "counter": 23})
        asked = await send(a, "/reset")
        self.assertIn("/reset_confirm", asked[0])
        self.assertEqual(store.profile("test:1")["name"], "Moshood")         # asking deletes nothing
        self.assertIn("deleted everything", (await send(a, "/reset_confirm"))[0])
        self.assertFalse(store.exists("test:1"))
        out = await send(a, "/start")
        self.assertTrue(out[0].startswith("Welcome!"))                       # a fresh start, no "Hi Moshood"
        self.assertEqual(store.session("test:1").get("counter"), None)

    async def test_rate_limit_and_empty(self):
        a, _, _ = app()
        a.limiter.per_minute = 2
        await send(a, "hi"); await send(a, "x")
        self.assertIn("very fast", (await send(a, "y"))[0])
        self.assertIn("only read text", (await send(a, "  ", who="2"))[0])


class PrivacyNamesTest(unittest.IsolatedAsyncioTestCase):
    async def test_privacy_names_the_ai_services_without_web_addresses(self):
        from luice.features.account import providers
        from types import SimpleNamespace as NS
        app = NS(settings=NS(providers=[NS(name="groq", base_url="https://api.groq.com/openai/v1"),
                                        NS(name="gemini", base_url="https://generativelanguage.googleapis.com/v1beta/openai"),
                                        NS(name="Gemini", base_url="https://x")]))
        text = providers(app)
        self.assertEqual(text, "Groq and Gemini")
        self.assertNotIn(".", text)
        self.assertEqual(providers(NS(settings=NS(providers=[]))), "your configured AI service")
