import json
import unittest

import httpx

from luice.chat import ChatClient
from luice.config import Provider
from luice.writing.documents import Writer


def chat(*replies):
    queue, seen = list(replies), []

    def handler(req):
        seen.append(json.loads(req.content))
        if not queue:
            return httpx.Response(500)
        return httpx.Response(200, json={"choices": [{"message": {"content": queue.pop(0)}}]})

    client = ChatClient([Provider("p", "https://p.example", "k", "m")], retry_delay=0, transport=httpx.MockTransport(handler))
    return client, seen


class DocumentsTest(unittest.IsolatedAsyncioTestCase):
    async def test_proposal_is_cleaned_and_keeps_only_known_links(self):
        client, seen = chat("Hi \u2014 I built things. See https://fake.example/me or https://me.dev.\nTips:\n- Check the name")
        text = await Writer(client).proposal({"name": "Ada", "portfolio": "https://me.dev"}, "Data job", "https://jobs.example/1")
        self.assertNotIn("\u2014", text)
        self.assertNotIn("fake.example", text)
        self.assertEqual(text.count("https://me.dev"), 1)
        self.assertTrue(text.endswith("Apply here: https://jobs.example/1"))
        self.assertIn("PORTFOLIO: https://me.dev", seen[0]["messages"][1]["content"])

    async def test_no_portfolio_known_tells_the_model_not_to_invent_one(self):
        client, seen = chat("Hello.")
        await Writer(client).proposal({"name": "Ada"}, "Job")
        self.assertIn("PORTFOLIO: not known", seen[0]["messages"][1]["content"])

    async def test_opportunity_text_is_cut(self):
        client, seen = chat("Hello.")
        await Writer(client).proposal({}, "x" * 10000)
        self.assertLess(len(seen[0]["messages"][1]["content"]), 3300)

    async def test_forbidden_word_is_retried_then_dropped(self):
        client, seen = chat("I studied in Nigeria. I code.", "I studied hard in Nigeria. I code well.")
        text = await Writer(client, ["Nigeria"]).proposal({}, "Job")
        self.assertEqual(len(seen), 2)  # one rewrite asked for
        self.assertEqual(text, "I code well.")
        self.assertIn("these words, even inside a name (describe it instead): Nigeria", seen[0]["messages"][0]["content"])

    async def test_no_placeholder_text_reaches_the_model(self):
        for words in ([], ["Nigeria"]):
            client, seen = chat("Hello.")
            await Writer(client, words).proposal({}, "Job")
            self.assertNotIn("{", seen[0]["messages"][0]["content"])

    async def test_profile_text(self):
        client, seen = chat("Headline: x")
        self.assertEqual(await Writer(client).profile_text({"name": "Ada", "skills": ["SQL"]}), "Headline: x")
        self.assertIn("skills: SQL", seen[0]["messages"][1]["content"])


if __name__ == "__main__":
    unittest.main()
