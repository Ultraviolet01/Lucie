import unittest

import httpx

from luice.jobs.feeds import Jobicy, MyJobMag, RemoteOK, WeWorkRemotely, parse_xml, salary_text
from luice.jobs.sources import Board, Query


def run(source, handler, query=None):
    import asyncio
    board = Board([source], httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return asyncio.run(board.all_jobs(query))


RSS = """<?xml version="1.0"?><rss><channel>
<item><title>Acme: Backend Developer</title><link>https://wwr.example/1</link><guid>g1</guid>
<pubDate>Mon, 05 Jan 2026 10:00:00 +0000</pubDate><region>Anywhere</region><type>Full-Time</type>
<category>Programming</category><description>&lt;p&gt;Build things&lt;/p&gt;</description></item>
<item><title>No colon title</title><link>https://wwr.example/2</link></item></channel></rss>"""

JOBMAG = """<?xml version="1.0"?><rss><channel><item><title>Data Analyst at Zenith Bank</title>
<link>https://myjobmag.example/9</link><pubDate>Tue, 06 Jan 2026 08:00:00 +0000</pubDate>
<industry>Banking</industry><description>Analyse</description></item></channel></rss>"""


class FeedsTest(unittest.TestCase):
    def test_remoteok_skips_legal_notice(self):
        data = [{"legal": "notice"}, {"id": "7", "position": "Dev", "company": "Co", "url": "https://remoteok.example/7",
                                      "salary_min": 40000, "salary_max": 60000, "date": "2026-01-05T00:00:00", "tags": ["python"]}]
        jobs = run(RemoteOK(), lambda r: httpx.Response(200, json=data))
        self.assertEqual([(j.id, j.salary, j.posted, j.tags) for j in jobs],
                         [("remoteok:7", "USD 40,000 - 60,000 a year", "2026-01-05", ("python",))])

    def test_jobicy_handles_list_or_string_fields(self):
        data = {"jobs": [{"id": 1, "jobTitle": "Dev &amp; Ops", "companyName": "Co", "url": "https://jobicy.example/1",
                          "jobType": ["Full-Time"], "jobIndustry": "Tech", "pubDate": "2026-01-04 10:00:00"}]}
        j = run(Jobicy(), lambda r: httpx.Response(200, json=data))[0]
        self.assertEqual((j.title, j.job_type, j.tags, j.posted), ("Dev & Ops", "Full-Time", ("Tech",), "2026-01-04"))

    def test_wwr_rss(self):
        jobs = run(WeWorkRemotely(), lambda r: httpx.Response(200, content=RSS))
        self.assertEqual((jobs[0].company, jobs[0].title, jobs[0].posted, jobs[0].description), ("Acme", "Backend Developer", "2026-01-05", "Build things"))
        self.assertEqual((jobs[1].company, jobs[1].title), ("", "No colon title"))

    def test_myjobmag_is_nigerian_and_splits_company(self):
        j = run(MyJobMag(), lambda r: httpx.Response(200, content=JOBMAG), Query(("data",), "Lagos", "Nigeria"))[0]
        self.assertEqual(run(MyJobMag(), lambda r: httpx.Response(200, content=JOBMAG), Query(("data",), "Accra", "Ghana")), [])  # not for people elsewhere
        self.assertEqual((j.title, j.company, j.location, j.remote), ("Data Analyst", "Zenith Bank", "Nigeria", False))

    def test_xml_with_entities_is_refused(self):
        bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>'
        with self.assertRaises(ValueError):
            parse_xml(bomb)
        self.assertEqual(parse_xml(b"<x><y/></x>").tag, "x")

    def test_a_refused_feed_just_yields_nothing(self):
        self.assertEqual(run(WeWorkRemotely(), lambda r: httpx.Response(200, content=b'<!DOCTYPE x [<!ENTITY a "b">]><x/>')), [])

    def test_salary_text(self):
        self.assertEqual(salary_text(None, None), "")
        self.assertEqual(salary_text(50000, 50000, "USD", "monthly"), "USD 50,000 a month")
        self.assertEqual(salary_text(True, 0), "")


if __name__ == "__main__":
    unittest.main()
