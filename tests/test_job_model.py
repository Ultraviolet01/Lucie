import datetime as dt
import unittest

from luice.jobs.model import Job, dedupe, is_recent, is_web_link, strip_html


def job(**kw):
    base = dict(id="x:1", title="Data Analyst", company="Acme", location="Remote", url="https://a.example/1", source="T")
    return Job(**{**base, **kw})


class ModelTest(unittest.TestCase):
    def test_jobs_cannot_be_changed(self):
        with self.assertRaises(Exception):
            job().title = "other"

    def test_round_trip(self):
        j = job(tags=("sql", "bi"), description="d" * 3000)
        back = Job.from_dict(j.to_dict())
        self.assertEqual(back.tags, ("sql", "bi"))
        self.assertEqual(len(back.description), 1500)

    def test_strip_html(self):
        self.assertEqual(strip_html("<p>Hello&nbsp;<b>there</b></p><ul><li>A</li><li>B</li></ul>"), "Hello there A B")

    def test_links(self):
        self.assertTrue(is_web_link("https://a.example/x"))
        for bad in ("", "javascript:alert(1)", "ftp://x", "a.example"):
            self.assertFalse(is_web_link(bad))

    def test_recent(self):
        today = dt.date(2026, 1, 31)
        self.assertTrue(is_recent(job(posted="2026-01-10"), 45, today))
        self.assertFalse(is_recent(job(posted="2025-11-01"), 45, today))
        self.assertTrue(is_recent(job(posted=""), 45, today))  # no date: keep

    def test_dedupe_keeps_first(self):
        a, b = job(id="1", source="A"), job(id="2", title="data  analyst!", source="B")
        self.assertEqual(dedupe([a, b, job(company="Other")]), [a, job(company="Other")])


if __name__ == "__main__":
    unittest.main()
