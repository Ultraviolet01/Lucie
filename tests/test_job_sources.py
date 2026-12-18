import asyncio
import unittest

import httpx

from luice.jobs.sources import Arbeitnow, Board, Remotive, Source


def board(handler, sources):
    return Board(sources, httpx.AsyncClient(transport=httpx.MockTransport(handler)))


REMOTIVE = {"jobs": [
    {"id": 1, "title": "Data Analyst", "company_name": "Acme", "url": "https://remotive.com/j/1",
     "publication_date": "2026-01-05T10:00:00", "description": "<p>SQL</p>", "category": "Data", "tags": ["sql"],
     "job_type": "full_time"},
    {"id": 2, "title": "No link", "company_name": "X", "url": "javascript:alert(1)"},
]}


class SourcesTest(unittest.IsolatedAsyncioTestCase):
    async def test_remotive_parsing_and_bad_links_dropped(self):
        b = board(lambda r: httpx.Response(200, json=REMOTIVE), [Remotive()])
        jobs = await b.all_jobs()
        self.assertEqual([j.id for j in jobs], ["remotive:1"])
        j = jobs[0]
        self.assertEqual((j.remote, j.job_type, j.posted, j.description, j.tags), (True, "full time", "2026-01-05", "SQL", ("Data", "sql")))

    async def test_arbeitnow_reads_two_pages(self):
        pages = []

        def handler(req):
            pages.append(req.url.params["page"])
            return httpx.Response(200, json={"data": [{"slug": f"s{req.url.params['page']}", "title": "T", "company_name": "C",
                                                       "url": "https://a.example/j", "created_at": 1767225600, "remote": False}]})

        jobs = await board(handler, [Arbeitnow()]).all_jobs()
        self.assertEqual((pages, [j.id for j in jobs], jobs[0].posted), (["1", "2"], ["arbeitnow:s1", "arbeitnow:s2"], "2026-01-01"))

    async def test_result_is_cached(self):
        calls = []

        def handler(req):
            calls.append(1)
            return httpx.Response(200, json=REMOTIVE)

        b = board(handler, [Remotive()])
        await b.all_jobs()
        await b.all_jobs()
        self.assertEqual(len(calls), 1)

    async def test_simultaneous_searches_fetch_once(self):
        calls = []

        class Slow(Source):
            name, ttl = "slow", 100

            async def fetch(self, http):
                calls.append(1)
                await asyncio.sleep(0.05)
                return []

        b = board(lambda r: httpx.Response(200), [Slow()])
        await asyncio.gather(*(b.all_jobs() for _ in range(5)))
        self.assertEqual(len(calls), 1)

    async def test_failing_source_is_skipped_and_old_result_kept(self):
        state = {"fail": False}

        def handler(req):
            return httpx.Response(500) if state["fail"] else httpx.Response(200, json=REMOTIVE)

        class Quick(Remotive):
            ttl = 0

        b = board(handler, [Quick()])
        self.assertEqual(len(await b.all_jobs()), 1)
        state["fail"] = True
        self.assertEqual(len(await b.all_jobs()), 1)  # the last good list is kept
        self.assertIn("failed", b.status["Remotive"])


if __name__ == "__main__":
    unittest.main()


class QuerySourceTest(unittest.IsolatedAsyncioTestCase):
    async def test_query_sources_are_cached_per_search_and_skipped_without_one(self):
        from luice.jobs.model import Job
        from luice.jobs.sources import Query, QuerySource
        asked = []

        class Searchy(QuerySource):
            name, ttl = "searchy", 100

            async def fetch_for(self, http, query):
                asked.append(query.words)
                return [Job(id=query.words, title="T", company="C", location="", url="https://a.example", source="s")]

        b = board(lambda r: httpx.Response(200), [Searchy()])
        self.assertEqual(await b.all_jobs(), [])                       # no query: not asked
        self.assertEqual(await b.all_jobs(Query(())), [])              # nothing to search for: not asked
        await b.all_jobs(Query(("python",)))
        await b.all_jobs(Query(("python",)))
        await b.all_jobs(Query(("design",)))
        self.assertEqual(asked, ["python", "design"])
