import asyncio
import json
import unittest

import httpx

from luice.jobs.searched import Himalayas, Jooble, JSearch
from luice.jobs.sources import Board, Query


def run(source, handler, query):
    board = Board([source], httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return asyncio.run(board.all_jobs(query)), board


class SearchedTest(unittest.TestCase):
    def test_himalayas_retries_without_an_unknown_country(self):
        seen = []

        def handler(req):
            seen.append(dict(req.url.params))
            if "country" in req.url.params:
                return httpx.Response(400)
            return httpx.Response(200, json={"jobs": [{"guid": "g", "title": "Dev", "companyName": "C", "applicationLink": "https://h.example/1",
                                                       "pubDate": 1767225600, "locationRestrictions": ["Nigeria", "Ghana"]}]})

        jobs, _ = run(Himalayas(), handler, Query(("python",), country="Mars"))
        self.assertEqual(len(seen), 2)
        self.assertEqual((jobs[0].location, jobs[0].posted, jobs[0].remote), ("Nigeria, Ghana", "2026-01-01", True))

    def test_jooble_needs_a_key_and_a_place(self):
        calls = []
        jobs, _ = run(Jooble(""), lambda r: calls.append(1) or httpx.Response(200, json={}), Query(("dev",), "Lagos", "Nigeria"))
        self.assertEqual((jobs, calls), ([], []))
        jobs, _ = run(Jooble("k"), lambda r: calls.append(1) or httpx.Response(200, json={}), Query(("dev",)))
        self.assertEqual((jobs, calls), ([], []))

    def test_jooble_widens_to_the_country_and_adds_it_to_locations(self):
        bodies = []

        def handler(req):
            body = json.loads(req.content)
            bodies.append(body["location"])
            jobs = [{"id": "1", "title": "Dev", "company": "C", "location": "Lagos", "link": "https://j.example/1", "updated": "2026-01-02T00:00:00"}]
            return httpx.Response(200, json={"jobs": jobs if body["location"] == "Lagos, Nigeria" else []})

        jobs, _ = run(Jooble("secret"), handler, Query(("dev",), "Lagos", "Nigeria"))
        self.assertEqual(bodies, ["Lagos, Nigeria", "Nigeria"])
        self.assertEqual(jobs[0].location, "Lagos, Nigeria")

    def test_jooble_failure_does_not_leak_the_key(self):
        _, board = run(Jooble("topsecret"), lambda r: httpx.Response(500), Query(("dev",), country="Nigeria"))
        self.assertNotIn("topsecret", str(board.status))

    def test_jsearch_daily_limit_and_low_quota(self):
        calls = []

        def handler(req):
            calls.append(1)
            return httpx.Response(200, json={"data": {"jobs": []}}, headers={"X-RateLimit-Requests-Remaining": "50"})

        source = JSearch("k", daily_limit=2)
        board = Board([source], httpx.AsyncClient(transport=httpx.MockTransport(handler)))
        for word in ("a", "b", "c"):
            asyncio.run(board.all_jobs(Query((word,), "Lagos", "Nigeria")))
        self.assertEqual(len(calls), 2)  # the third search is over the daily limit
        low = JSearch("k")
        low._left = 5
        self.assertFalse(low._may_ask())

    def test_jsearch_parsing(self):
        data = {"data": {"jobs": [{"job_id": "x", "job_title": "Analyst", "employer_name": "Co", "job_city": "Lagos", "job_state": "Lagos",
                                   "job_country": "Nigeria", "job_apply_link": "https://g.example/x", "job_publisher": "MyJobMag",
                                   "job_employment_types": ["FULLTIME"], "job_posted_at_datetime_utc": "2026-01-03T00:00:00Z"}]}}
        j = run(JSearch("k"), lambda r: httpx.Response(200, json=data), Query(("analyst",), "Lagos", "Nigeria"))[0][0]
        self.assertEqual((j.location, j.source, j.job_type, j.posted), ("Lagos, Nigeria", "MyJobMag", "Fulltime", "2026-01-03"))


if __name__ == "__main__":
    unittest.main()
