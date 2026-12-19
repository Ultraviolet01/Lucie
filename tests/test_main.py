import os
import unittest
from unittest import mock

from luice import main as app_main
from luice.config import Settings

ENV = {"LLM_1_API_KEY": "k", "LLM_1_BASE_URL": "https://p.example", "LLM_1_MODEL": "m"}


class MainTest(unittest.IsolatedAsyncioTestCase):
    async def test_build_wires_everything(self):
        parts = app_main.build(Settings.from_env({**ENV, "LUICE_DB_PATH": ":memory:"}))
        self.assertIsNotNone(parts.luice.board)
        self.assertIsNotNone(parts.luice.researcher)
        self.assertTrue(parts.chat.ready)
        await parts.close()

    async def test_terminal_chat(self):
        lines = iter(["hi", "Ada", "quit"])
        out = []
        await app_main.run_terminal(Settings.from_env({**ENV, "LUICE_DB_PATH": ":memory:"}),
                                    read=lambda prompt: next(lines), write=out.append)
        text = "\n".join(out)
        self.assertIn("What's your name?", text)
        self.assertIn("Nice to meet you, Ada", text)
        self.assertNotIn("**", text)


class EntryPointTest(unittest.TestCase):
    def run_main(self, env, args=()):
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(app_main, "setup_logging"):
            with mock.patch("luice.config.read_env_file", return_value={}):
                return app_main.main(list(args))

    def test_missing_model_settings(self):
        self.assertEqual(self.run_main({}), 2)

    def test_missing_telegram_token(self):
        self.assertEqual(self.run_main(ENV), 2)

    def test_whatsapp_alone_is_enough_to_start(self):
        with mock.patch.object(app_main, "run_bot", mock.AsyncMock()) as run:
            self.assertEqual(self.run_main({**ENV, "WHATSAPP_ENABLED": "1"}), 0)
        run.assert_awaited_once()

    def test_incomplete_provider(self):
        self.assertEqual(self.run_main({"LLM_1_API_KEY": "k"}), 2)
