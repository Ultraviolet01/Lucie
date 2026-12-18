import datetime as dt
import unittest

import httpx

from luice.jobs.funding import FundingFeed, company_of, item_to_job, parse_feeds, stage_of, within
from luice.jobs.model import Job
from luice.jobs.sources import Board

RSS = """<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Acme raises $1.2M pre-seed to build payments</title><link>https://news.example/acme</link>
<pubDate>Wed, 17 Dec 2026 09:00:00 +0000</pubDate><description>&lt;p&gt;Acme builds payments for small shops. More.&lt;/p&gt;</description></item>
<item><title>Foo secures $20M Series A</title><link>https://news.example/foo</link>
<pubDate>Wed, 17 Dec 2026 09:00:00 +0000</pubDate><description>Foo grows.</description></item>
<item><title>How seed funding works</title><link>https://news.example/how</link>
<pubDate>Wed, 17 Dec 2026 09:00:00 +0000</pubDate><description>A guide.</description></item>
</channel></rss>"""


def fund(posted, link="https://news.example/x"):
    return Job(id="f", title="Seed", company="Zed", location="", url=link, source="S", posted=posted)


class FundingTest(unittest.IsolatedAsyncioTestCase):
    def test_stage(self):
        self.assertEqual(stage_of("raises pre-seed"), "Pre-seed")
        self.assertEqual(stage_of("closes seed round"), "Seed")
        self.assertEqual(stage_of("is bootstrapped"), "Bootstrapped")
        self.assertEqual(stage_of("raises Series A"), "")

    def test_company_name_comes_from_the_headline(self):
        self.assertEqual(company_of("Exclusive: Lagos-based Kora lands $500K seed round"), "Kora")
        self.assertEqual(company_of("Nigerian startup Zed raises $2m in seed funding"), "Zed")
        self.assertEqual(company_of("How seed funding works"), "")

    def test_only_early_stage_dated_announcements_become_items(self):
        ok = item_to_job("Acme raises $1.2M pre-seed", "https://n.example/a", "Acme builds payments.", "2026-12-17", "TC")
        self.assertEqual((ok.company, ok.title, ok.job_type), ("Acme", "Pre-seed, $1.2M", "Pre-seed"))
        self.assertIsNone(item_to_job("Foo raises Series A", "https://n.example/f", "", "2026-12-17", "TC"))
        self.assertIsNone(item_to_job("Foo raises seed", "https://n.example/f", "Follows its Series A", "2026-12-17", "TC"))
        self.assertIsNone(item_to_job("Acme raises seed", "https://n.example/a", "", "", "TC"))   # undated

    def test_investors_and_funds_are_not_startups(self):
        self.assertIsNone(item_to_job("Wonder Ventures raises $102M pre-seed fund", "https://n.example/w", "", "2026-12-17", "TC"))
        self.assertIsNone(item_to_job("First Circle Capital closes $26 million fund for seed startups", "https://n.example/c", "", "2026-12-17", "TC"))

    def test_window_is_five_days(self):
        today = dt.date(2026, 12, 18)
        self.assertTrue(within(fund("2026-12-13"), 5, today))
        self.assertFalse(within(fund("2026-12-12"), 5, today))
        self.assertFalse(within(fund(""), 5, today))

    async def test_a_feed_is_read_and_filtered(self):
        transport = httpx.MockTransport(lambda r: httpx.Response(200, content=RSS.encode()))
        board = Board([FundingFeed("News", "https://news.example/feed")], httpx.AsyncClient(transport=transport))
        jobs = await board.all_jobs()
        self.assertEqual([j.company for j in jobs], ["Acme"])
        self.assertEqual(jobs[0].url, "https://news.example/acme")
        self.assertEqual(jobs[0].posted, "2026-12-17")
        self.assertIn("Acme builds payments", jobs[0].description)

    def test_feed_list_is_read_from_settings(self):
        feeds = parse_feeds("A|https://a.example/feed, B|http://insecure.example, bad")
        self.assertEqual([f.name for f in feeds], ["A"])
