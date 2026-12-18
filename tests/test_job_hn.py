import asyncio
import unittest

import httpx

from luice.jobs.hn import HackerNewsHiring, post_to_job
from luice.jobs.sources import Board


def post(text, oid="123", **kw):
    return {"objectID": oid, "comment_text": text, "created_at_i": 1767225600, "parent_id": 1, **kw}


class HNTest(unittest.TestCase):
    def test_reads_the_first_line(self):
        j = post_to_job(post("Acme (YC S20) | Backend Engineer | Remote (EU) | Full-time<p>We build things"))
        self.assertEqual((j.company, j.title, j.location, j.remote, j.job_type, j.posted, j.url),
                         ("Acme", "Backend Engineer", "Remote (EU)", True, "Full-time", "2026-01-01",
                          "https://news.ycombinator.com/item?id=123"))

    def test_unreadable_posts_are_skipped(self):
        self.assertIsNone(post_to_job(post("We are hiring, email us")))
        self.assertIsNone(post_to_job(post("Acme | Remote")))   # only a place, no role
        self.assertIsNone(post_to_job(post("A | B engineer", oid="not-a-number")))

    def test_no_remote_is_not_remote(self):
        self.assertFalse(post_to_job(post("Acme | Data Analyst | ONSITE, no remote")).remote)

    def test_thread_fetch_ignores_replies(self):
        def handler(req):
            tags = req.url.params["tags"]
            if tags.startswith("story"):
                return httpx.Response(200, json={"hits": [{"objectID": "1", "title": "Ask HN: Who is hiring? (January 2026)"}]})
            return httpx.Response(200, json={"nbPages": 1, "hits": [
                post("Acme | Data Engineer | Remote"), post("Re: nice | Data Engineer | Remote", oid="124", parent_id=123)]})

        board = Board([HackerNewsHiring()], httpx.AsyncClient(transport=httpx.MockTransport(handler)))
        self.assertEqual([j.id for j in asyncio.run(board.all_jobs())], ["hn:123"])


if __name__ == "__main__":
    unittest.main()
