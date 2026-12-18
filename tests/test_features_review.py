import json
import datetime as _dt
import unittest

from luice.jobs.model import Job
from luice.jobs.sources import Board
from tests.test_core import send
from tests.test_features_files import LONG, make_pdf, send_file
from tests.test_features_jobs import Stub, make

TODAY = _dt.date.today().isoformat()

REVIEW = json.dumps({
    "field": "Data analysis", "roles": ["data analyst"],
    "skills_to_build": [{"skill": "Power BI", "why": "build dashboards \u2014 people use"}, {"skill": "Tableau", "why": "show trends"}],
    "add_if_true": ["data cleaning"], "cv_tips": ["Add a two line summary at the top.", "Put a number on each project."]})


def listing(i, text):
    return Job(id=f"j{i}", title="Senior Data Analyst" if i % 2 else "Data Analyst", company=f"Co{i}", location="Remote",
               url=f"https://jobs.example/{i}", source="stub", remote=True, description=text, posted=TODAY)


def with_listings(n, with_powerbi, *replies):
    jobs = [listing(i, "Power BI and SQL" if i < with_powerbi else "SQL only") for i in range(n)]
    a, store = make([], *replies)
    a.board = Board([Stub(jobs)])
    return a, store


class ReviewTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_cv_gets_skills_to_build_and_tips_in_one_message(self):
        a, store = make([], json.dumps({"fields": "x"}), REVIEW)   # first reply feeds the profile update
        out = await send_file(a, "cv.pdf", make_pdf(LONG))
        review = next(m for m in out if "Skills to build" in m)
        self.assertIn("Power BI: build dashboards, people use", review)   # dash from the model is removed
        self.assertNotIn("\u2014", review)
        self.assertIn("Skills you may already have", review)
        self.assertIn("data cleaning", review)
        self.assertIn("Make your CV stronger", review)
        self.assertIn("- Add a two line summary at the top.", review)
        self.assertIn("startups", review)

    async def test_counts_come_from_real_listings_when_there_are_enough(self):
        a, _ = with_listings(10, 6, json.dumps({}), REVIEW)
        out = await send_file(a, "cv.pdf", make_pdf(LONG))
        review = next(m for m in out if "Skills to build" in m)
        self.assertIn("Power BI: build dashboards, people use Mentioned in 6 of 10 current listings.", review)
        self.assertIn("Counted from 10 current listings", review)
        self.assertLess(review.index("Power BI"), review.index("Tableau"))   # most asked for first

    async def test_too_few_listings_means_no_counts(self):
        a, _ = with_listings(4, 4, json.dumps({}), REVIEW)
        review = next(m for m in await send_file(a, "cv.pdf", make_pdf(LONG)) if "Skills to build" in m)
        self.assertNotIn("Mentioned in", review)
        self.assertNotIn("Counted from", review)

    async def test_cvtips_shows_the_saved_advice_and_never_the_cv(self):
        a, store = make([], json.dumps({}), REVIEW)
        await send_file(a, "cv.pdf", make_pdf(LONG))
        saved = store.session("test:1")["cv_review"]
        self.assertEqual(saved["tips"][0], "Add a two line summary at the top.")
        self.assertNotIn("University of Ilorin", str(store.session("test:1")))
        tips = (await send(a, "cvtips"))[0]
        self.assertIn("Make your CV stronger", tips)
        self.assertNotIn("Skills to build", tips)

    async def test_cvtips_without_a_cv_asks_for_one(self):
        a, _ = make([])
        self.assertIn("Send me your CV", (await send(a, "cvtips"))[0])

    async def test_skills_command_works_from_the_profile(self):
        a, _ = make([], REVIEW)
        out = await send(a, "skills")
        self.assertIn("Skills to build", out[0])
        self.assertIn("Tableau", out[0])
        self.assertIn("only once you really have it", out[0])

    async def test_a_failed_review_never_breaks_cv_reading(self):
        a, _ = make([], json.dumps({}), "not json at all")
        out = await send_file(a, "cv.pdf", make_pdf(LONG))
        self.assertTrue(out)
        self.assertFalse(any("Skills to build" in m for m in out))
