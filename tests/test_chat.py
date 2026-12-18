import json
import unittest

import httpx

from luice.chat import ChatClient, ChatError, parse_json_object
from luice.config import Provider


def provider(name):
    return Provider(name, f"https://{name}.example/v1", "secret-" + name, "m")


def reply(text):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def client(handler, names=("a", "b")):
    return ChatClient([provider(n) for n in names], retry_delay=0, transport=httpx.MockTransport(handler))


MSG = [{"role": "user", "content": "hi"}]


class ChatTest(unittest.IsolatedAsyncioTestCase):
    async def test_first_provider_answers(self):
        seen = []

        def handler(req):
            seen.append(str(req.url.host))
            return reply("hello")

        self.assertEqual(await client(handler).complete(MSG), "hello")
        self.assertEqual(seen, ["a.example"])

    async def test_rate_limit_moves_to_next_provider(self):
        def handler(req):
            return httpx.Response(429) if req.url.host == "a.example" else reply("from b")

        self.assertEqual(await client(handler).complete(MSG), "from b")

    async def test_server_error_is_retried_once_on_the_same_provider(self):
        calls = []

        def handler(req):
            calls.append(req.url.host)
            return httpx.Response(503) if len(calls) == 1 else reply("ok")

        self.assertEqual(await client(handler).complete(MSG), "ok")
        self.assertEqual(calls, ["a.example", "a.example"])

    async def test_empty_reply_counts_as_failure(self):
        def handler(req):
            return reply("  ") if req.url.host == "a.example" else reply("real")

        self.assertEqual(await client(handler).complete(MSG), "real")

    async def test_all_fail_error_has_no_keys_or_urls(self):
        with self.assertRaises(ChatError) as ctx:
            await client(lambda req: httpx.Response(401)).complete(MSG)
        text = str(ctx.exception)
        self.assertIn("a: HTTP 401", text)
        self.assertNotIn("secret", text)
        self.assertNotIn("example", text)

    async def test_no_providers(self):
        with self.assertRaises(ChatError):
            await ChatClient([]).complete(MSG)

    async def test_json_mode_falls_back_when_model_rejects_it(self):
        bodies = []

        def handler(req):
            import json
            bodies.append(json.loads(req.content))
            return httpx.Response(400) if "response_format" in bodies[-1] else reply('```json\n{"x": 1}\n```')

        self.assertEqual(await client(handler, ("a",)).complete_json(MSG), {"x": 1})
        self.assertEqual(len(bodies), 2)


class ParseTest(unittest.TestCase):
    def test_shapes(self):
        self.assertEqual(parse_json_object('{"a": 1}'), {"a": 1})
        self.assertEqual(parse_json_object('Sure! {"a": 1} Hope that helps'), {"a": 1})
        self.assertEqual(parse_json_object("[1, 2]"), {})
        self.assertEqual(parse_json_object("no json"), {})


if __name__ == "__main__":
    unittest.main()


class ReasoningModelTest(unittest.IsolatedAsyncioTestCase):
    async def test_reasoning_models_are_asked_to_think_briefly_and_get_headroom(self):
        seen = []

        def handler(req):
            seen.append(json.loads(req.content))
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
        for model in ("openai/gpt-oss-120b", "gemini-3.5-flash-lite"):
            client = ChatClient([Provider("p", "https://p.example", "k", model)], retry_delay=0,
                                transport=httpx.MockTransport(handler))
            await client.complete([{"role": "user", "content": "hi"}], max_tokens=100)
        self.assertEqual(seen[0]["reasoning_effort"], "low")
        self.assertEqual(seen[0]["max_tokens"], 400)
        self.assertNotIn("reasoning_effort", seen[1])
        self.assertEqual(seen[1]["max_tokens"], 100)

    async def test_a_service_that_rejects_the_setting_is_asked_again_without_it(self):
        seen = []

        def handler(req):
            body = json.loads(req.content)
            seen.append(body)
            if "reasoning_effort" in body:
                return httpx.Response(400)
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
        client = ChatClient([Provider("p", "https://p.example", "k", "x/gpt-oss-20b")], retry_delay=0,
                            transport=httpx.MockTransport(handler))
        self.assertEqual(await client.complete([{"role": "user", "content": "hi"}]), "ok")
        self.assertEqual(len(seen), 2)
