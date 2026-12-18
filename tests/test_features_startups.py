import json
import unittest

from luice.jobs.model import Job
from luice.jobs.sources import Board
from tests.test_core import send
from tests.test_features_jobs import Stub, make

TODAY = 1797552000   # 2026-12-18


def fund(i, company, posted="2026-12-17", about="builds data tools for shops."):
    return Job(id=f"funding:{i}", title="Seed, $1M", company=company, location="", url=f"https://news.example/{i}",
               source="Tech News", job_type="Seed", posted=posted, description=f"{company} {about}")


def app(items, *replies):
    a, store = make([], *replies)
    a.funding = Board([Stub(items)])
    a.clock = lambda: TODAY
    return a, store


class StartupsTest(unittest.IsolatedAsyncioTestCase):
    async def test_picks_fresh_startups_for_the_person_and_numbers_them(self):
        items = [fund(1, "Acme"), fund(2, "Old Co", posted="2026-12-01"), fund(3, "Zed")]
        a, store = app(items, json.dumps({"picks": [{"n": 1, "why": "Your SQL fits their data tools"}]}))
        out = await send(a, "startups")
        self.assertEqual(len(out), 1)
        self.assertIn("last 5 days", out[0])
        self.assertIn("**Startup S1:", out[0])
        self.assertIn("Why you: Your SQL fits", out[0])
        self.assertIn("Read: https://news.example/", out[0])
        self.assertNotIn("Old Co", out[0])
        self.assertIn("does not mean they are hiring", out[0])
        first = store.session("test:1")["shown"]["s1"]
        self.assertTrue(first["url"].startswith("https://news.example/"))

    async def test_nothing_fresh(self):
        a, _ = app([fund(1, "Old", posted="2026-12-01")])
        out = await send(a, "startups")
        self.assertIn("didn't find any", out[0])
        self.assertIn("last 5 days", out[0])

    async def test_none_fit(self):
        a, _ = app([fund(1, "Acme")], json.dumps({"picks": []}))
        out = await send(a, "startups")
        self.assertIn("none look like a close fit", out[0])
        self.assertIn("startups all", out[0])

    async def test_all_skips_the_filter(self):
        a, _ = app([fund(1, "Acme"), fund(2, "Zed")])
        out = await send(a, "startups all")
        self.assertIn("**Startup S1: Acme", out[0])
        self.assertIn("**Startup S2: Zed", out[0])
        self.assertIn("not filtered for you", out[0])

    async def test_more_skips_ones_already_shown(self):
        a, _ = app([fund(1, "Acme"), fund(2, "Zed")], json.dumps({"picks": [{"n": 1, "why": "x"}]}))
        await send(a, "startups all")
        self.assertIn("all the new startups", (await send(a, "startups more"))[0])

    async def test_no_feeds_configured(self):
        a, _ = make([])
        self.assertIn("can't read startup news", (await send(a, "startups"))[0])

    async def test_a_startup_number_works_with_email(self):
        a, store = app([fund(1, "Acme")], json.dumps({"picks": [{"n": 1, "why": "x"}]}))
        await send(a, "startups")
        out = await send(a, "email s1")
        self.assertTrue(out)   # reaches the cold email path (no researcher here), not "unknown number"
        self.assertNotIn("don't have a job", out[0])


class FormatTest(unittest.TestCase):
    def test_a_long_description_is_cut_at_a_word(self):
        from luice.features.startups import format_startup
        from luice.jobs.search import Pick
        text = format_startup(1, Pick(fund(1, "Acme", about="builds " + "tools for shops " * 30)))
        line = text.split("\n")[1]
        self.assertTrue(line.strip().endswith("..."))
        self.assertLess(len(line), 190)


class NumberingTest(unittest.IsolatedAsyncioTestCase):
    async def test_startups_have_their_own_numbers_after_a_job_search(self):
        from tests.test_features_jobs import job
        a, store = make([job(i) for i in range(1, 7)], json.dumps({"picks": [{"n": n, "why": "x"} for n in range(1, 7)]}),
                        json.dumps({"picks": [{"n": 1, "why": "Fits"}]}))
        a.funding = Board([Stub([fund(1, "Acme")])])
        a.clock = lambda: TODAY
        await send(a, "find 6")
        out = await send(a, "startups")
        self.assertIn("**Startup S1: Acme", out[0])
        session = store.session("test:1")
        self.assertEqual(session["counter"], 6)                       # job numbers untouched
        self.assertEqual(session["shown"]["1"]["company"], "Co1")      # job 1 still job 1
        self.assertEqual(session["shown"]["s1"]["company"], "Acme")
        again = await send(a, "startups all")
        self.assertIn("**Startup S1:", again[0])                      # numbers restart on every search


class MoreTest(unittest.IsolatedAsyncioTestCase):
    async def test_more_after_startups_continues_startups_and_after_jobs_continues_jobs(self):
        from tests.test_features_jobs import job
        a, store = make([job(i) for i in range(1, 9)], json.dumps({"picks": [{"n": 1, "why": "x"}]}), "{}")
        a.funding = Board([Stub([fund(1, "Acme"), fund(2, "Zed")])])
        a.clock = lambda: TODAY
        await send(a, "startups all")
        self.assertIn("all the new startups", (await send(a, "more"))[0])     # not "No new matches" for jobs
        await send(a, "find")
        self.assertIn("**Job", (await send(a, "more"))[0])
