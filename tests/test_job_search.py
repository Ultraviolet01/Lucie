import unittest

import datetime as _dt
import httpx

from luice.chat import ChatClient
from luice.config import Provider
from luice.jobs.model import Job
from luice.jobs.model import is_recent, workplace
from luice.jobs.search import Pick, choose, format_pick, search
from luice.jobs.sources import Board, Source

TODAY = _dt.date.today().isoformat()


def job(i, title, **kw):
    base = dict(id=f"j{i}", title=title, company=f"Co{i}", location="Remote", url=f"https://a.example/{i}",
                source="T", remote=True, posted=TODAY)
    return Job(**{**base, **kw})


def chat(text=None, status=200):
    def handler(req):
        if status != 200:
            return httpx.Response(status)
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})
    return ChatClient([Provider("p", "https://p.example", "k", "m")], retry_delay=0, transport=httpx.MockTransport(handler))


JOBS = [job(1, "Data Analyst"), job(2, "Nurse"), job(3, "Data Scientist")]


class ChooseTest(unittest.IsolatedAsyncioTestCase):
    async def test_picks_by_number_with_reasons_and_never_modifies_jobs(self):
        c = chat('{"picks": [{"n": 3, "why": "your SQL \u2014 fits"}, {"n": 1, "why": "x"}, {"n": 3, "why": "dup"}, {"n": 99}]}')
        out = await choose(c, {}, JOBS, n=5)
        self.assertEqual([p.job.id for p in out], ["j3", "j1"])
        self.assertEqual(out[0].why, "your SQL, fits")
        self.assertEqual(JOBS[2], job(3, "Data Scientist"))  # untouched

    async def test_falls_back_to_matching_order(self):
        for c in (chat(status=500), chat("not json"), chat('{"picks": "x"}')):
            self.assertEqual([p.job.id for p in await choose(c, {}, JOBS, n=2)], ["j1", "j2"])

    async def test_model_may_pick_none(self):
        self.assertEqual(await choose(chat('{"picks": []}'), {}, JOBS, n=2), [])

    async def test_no_model_configured(self):
        self.assertEqual(len(await choose(ChatClient([]), {}, JOBS, n=2)), 2)


class SearchTest(unittest.IsolatedAsyncioTestCase):
    async def test_search_matches_filters_and_skips_seen(self):
        class Fixed(Source):
            name = "fixed"

            async def fetch(self, http):
                return [job(1, "Data Analyst"), job(2, "Nurse"), job(3, "Data Scientist"),
                        job(4, "Data Analyst", id="dup", company="Co1"), job(5, "Data Engineer", posted="2020-01-01")]

        board = Board([Fixed()], httpx.AsyncClient())
        profile = {"keywords": ["data"]}
        out = await search(board, ChatClient([]), profile, "data", n=5)
        self.assertEqual([p.job.id for p in out], ["j1", "j3"])  # no nurse, no duplicate, no stale listing
        again = await search(board, ChatClient([]), profile, "data", n=5, skip_ids={"j1"})
        self.assertEqual([p.job.id for p in again], ["j3"])

    def test_future_dated_listings_are_rejected_but_a_day_or_two_ahead_is_fine(self):
        today = _dt.date(2026, 12, 18)
        ok = lambda d: is_recent(job(1, "A", posted=d), 30, today)
        self.assertTrue(ok("2026-12-18"))
        self.assertTrue(ok("2026-12-20"))          # time zones
        self.assertFalse(ok("2026-12-21"))
        self.assertFalse(ok("2099-01-01"))
        self.assertFalse(ok("2026-11-01"))         # too old
        self.assertTrue(ok(""))                    # no date: kept
        self.assertFalse(ok("2099-99-99"))         # looks like a date, is not one
        self.assertFalse(ok("2026-13-45"))
        self.assertTrue(ok("last week"))           # free text is not a date: kept

    def test_workplace_is_not_forced_to_on_site(self):
        self.assertEqual(workplace(job(1, "A")), "Remote")
        self.assertEqual(workplace(job(1, "Designer (Hybrid)", remote=False)), "Hybrid")
        self.assertEqual(workplace(job(1, "A", remote=False, location="Lagos, hybrid")), "Hybrid")
        self.assertEqual(workplace(job(1, "A", remote=False, job_type="On-site")), "On-site")
        self.assertEqual(workplace(job(1, "A", remote=True, location="Lagos (Hybrid)")), "Hybrid")  # conflicting metadata
        self.assertEqual(workplace(job(1, "A", remote=False, location="Lagos, Nigeria")), "")
        text = format_pick(1, Pick(job(1, "Data Analyst", remote=False, location="Lagos, Nigeria"), ""))
        self.assertIn("**Job 1: Data Analyst**", text)     # no label when the listing does not say
        self.assertNotIn("On-site", text)

    def test_format(self):
        text = format_pick(2, Pick(job(1, "Data Analyst", salary="USD 50,000"), "fits your SQL"))
        self.assertIn("**Job 2: Data Analyst (Remote)**", text)
        self.assertIn("Apply: https://a.example/1", text)
        self.assertIn("Why: fits your SQL", text)


if __name__ == "__main__":
    unittest.main()
