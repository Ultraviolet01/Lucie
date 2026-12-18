import json
import unittest

from luice.core import Luice
from luice.jobs.model import Job
from luice.jobs.sources import Board, Source
from tests.test_core import send
from tests.test_writing_documents import chat
from luice.config import Settings
from luice.store import Store


def job(i, title="Data Analyst", remote=True, **kw):
    return Job(id=f"j{i}", title=title, company=f"Co{i}", location="Remote", url=f"https://jobs.example/{i}",
               source="stub", remote=remote, description="python sql data analysis", posted="2099-01-01", **kw)


class Stub(Source):
    name = "stub"

    def __init__(self, jobs):
        self.jobs = jobs

    async def fetch(self, http):
        return self.jobs


def make(jobs, *replies):
    client, seen = chat(*replies)
    settings = Settings.from_env({"LLM_1_API_KEY": "k", "LLM_1_BASE_URL": "https://p.example", "LLM_1_MODEL": "m"})
    store = Store()
    store.ensure_user("test:1")
    store.update_profile("test:1", {"name": "Ada", "skills": ["python", "sql"], "roles": ["data analyst"],
                                     "location": "Lagos, Nigeria", "remote_ok": True})
    store.update_session("test:1", {"mode": "ready"})
    return Luice(store, client, settings, board=Board([Stub(jobs)])), store


class JobsFeatureTest(unittest.IsolatedAsyncioTestCase):
    async def test_find_numbers_jobs_and_more_skips_seen(self):
        a, store = make([job(i) for i in range(1, 9)], json.dumps({"picks": [{"n": 1, "why": "Fits you"}]}), "{}")
        first = await send(a, "find")
        self.assertIn("**Job 1:", first[0])
        self.assertIn("Apply: https://jobs.example/", first[0])
        self.assertEqual(store.session("test:1")["counter"], 1)
        again = await send(a, "find more")
        self.assertIn("**Job 2:", again[0])
        ids = [s for s in store.session("test:1")["seen"]]
        self.assertEqual(len(ids), len(set(ids)))

    async def test_nothing_found(self):
        a, _ = make([])
        self.assertIn("couldn't find", (await send(a, "find"))[0])

    async def test_applied_flow(self):
        a, store = make([job(1), job(2)])
        self.assertIn("haven't told me", (await send(a, "applied"))[0])
        await send(a, "find")
        self.assertIn("Noted", (await send(a, "applied 1"))[0])
        self.assertIn("don't have a job 99", (await send(a, "applied 99"))[0])
        await send(a, "applied 1")
        listing = (await send(a, "applied"))[0]
        self.assertEqual(listing.count("- "), 1)

    async def test_daily_and_timezone(self):
        a, store = make([])
        self.assertIn("08:00", (await send(a, "daily 08:00"))[0])
        self.assertEqual(store.session("test:1")["daily"], "08:00")
        self.assertIn("18:30", (await send(a, "daily 6:30pm"))[0])
        self.assertIn("like this", (await send(a, "daily 25:00"))[0])
        self.assertIn("off", (await send(a, "daily off"))[0])
        self.assertIsNone(store.session("test:1").get("daily"))
        self.assertIn("Africa/Lagos", (await send(a, "timezone Africa/Lagos"))[0])
        self.assertEqual(store.session("test:1")["timezone"], "Africa/Lagos")
        self.assertIn("don't know", (await send(a, "timezone Mars/Base"))[0])

    async def test_no_board(self):
        a, _ = make([])
        a.board = None
        self.assertIn("isn't set up", (await send(a, "find"))[0])
