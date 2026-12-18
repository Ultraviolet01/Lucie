import json
import logging
import unittest

import httpx

from luice import checks
from luice.config import Settings
from luice.jobs.model import Job
from luice.jobs.sources import Board
from tests.test_features_jobs import Stub, job


def settings():
    return Settings.from_env({"LLM_1_API_KEY": "sk-secret", "LLM_1_BASE_URL": "https://good.example/v1", "LLM_1_MODEL": "m",
                              "LLM_1_NAME": "good", "LLM_2_API_KEY": "sk-other", "LLM_2_BASE_URL": "https://bad.example/v1",
                              "LLM_2_MODEL": "m2", "LLM_2_NAME": "bad"})


class ChecksTest(unittest.IsolatedAsyncioTestCase):
    async def test_models_are_checked_one_by_one_and_keys_never_logged(self):
        def handler(req):
            if req.url.host == "bad.example":
                return httpx.Response(401)
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
        with self.assertLogs("luice.checks", "INFO") as logs:
            result = await checks.check_models(settings(), transport=httpx.MockTransport(handler))
        self.assertEqual(result, {"good": True, "bad": False})
        text = "\n".join(logs.output)
        self.assertIn("good.example", text)
        self.assertNotIn("sk-secret", text)
        self.assertNotIn("sk-other", text)

    async def test_job_sources_are_fetched_and_reported(self):
        class Broken(Stub):
            name = "broken"

            async def fetch(self, http):
                raise RuntimeError("down")
        board = Board([Stub([job(1)]), Broken([])])
        with self.assertLogs("luice.checks", "INFO") as logs:
            status = await checks.check_job_sources(board)
        self.assertEqual(status["stub"], "1 jobs")
        self.assertTrue(status["broken"].startswith("failed"))
        self.assertTrue(any(r.levelno == logging.WARNING for r in logs.records))
