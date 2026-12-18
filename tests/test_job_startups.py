import asyncio
import unittest

import httpx

from luice.jobs.sources import Board
from luice.jobs.startups import StartupBoard, parse_boards


def run(sources, handler):
    return asyncio.run(Board(sources, httpx.AsyncClient(transport=httpx.MockTransport(handler))).all_jobs())


class StartupTest(unittest.TestCase):
    def test_greenhouse(self):
        data = {"jobs": [{"id": 5, "title": "Engineer", "absolute_url": "https://boards.example/5",
                          "location": {"name": "Remote, Europe"}, "first_published": "2026-01-02T00:00:00Z",
                          "departments": [{"name": "Eng"}], "content": "&lt;p&gt;Hello&lt;/p&gt;"}]}
        j = run([StartupBoard("greenhouse", "gitlab", "GitLab")], lambda r: httpx.Response(200, json=data))[0]
        self.assertEqual((j.id, j.company, j.remote, j.posted, j.tags, j.description, j.source),
                         ("greenhouse:gitlab:5", "GitLab", True, "2026-01-02", ("Eng",), "Hello", "GitLab careers page"))

    def test_lever(self):
        data = [{"id": "a1", "text": "Designer", "hostedUrl": "https://jobs.example/a1", "createdAt": 1767225600000,
                 "categories": {"location": "London", "commitment": "Full-time"}, "workplaceType": "hybrid",
                 "descriptionPlain": "Design"}]
        j = run([StartupBoard("lever", "palantir", "Palantir")], lambda r: httpx.Response(200, json=data))[0]
        self.assertEqual((j.remote, j.posted, j.job_type, j.location), (False, "2026-01-01", "Full-time", "London"))

    def test_ashby_skips_unlisted_and_does_not_call_hybrid_remote(self):
        data = {"jobs": [
            {"id": "1", "title": "PM", "jobUrl": "https://ashby.example/1", "workplaceType": "Hybrid", "isRemote": True,
             "employmentType": "FullTime", "publishedAt": "2026-01-03T00:00:00Z"},
            {"id": "2", "title": "Hidden", "jobUrl": "https://ashby.example/2", "isListed": False}]}
        jobs = run([StartupBoard("ashby", "linear", "Linear")], lambda r: httpx.Response(200, json=data))
        self.assertEqual([(j.title, j.remote, j.job_type) for j in jobs], [("PM", False, "Full time")])

    def test_each_company_is_cached_separately(self):
        calls = []

        def handler(r):
            calls.append(r.url.path)
            return httpx.Response(200, json={"jobs": []})

        run([StartupBoard("ashby", "a", "A"), StartupBoard("ashby", "b", "B")], handler)
        self.assertEqual(sorted(calls), ["/posting-api/job-board/a", "/posting-api/job-board/b"])

    def test_config_parsing_rejects_unsafe_entries(self):
        boards = parse_boards("greenhouse:gitlab=GitLab, ashby:linear, lever:../x=Bad, other:y, nonsense")
        self.assertEqual([(b.ats, b.slug, b.company) for b in boards], [("greenhouse", "gitlab", "GitLab"), ("ashby", "linear", "Linear")])


if __name__ == "__main__":
    unittest.main()
