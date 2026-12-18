import json
import unittest

from luice.core import Lucie
from luice.jobs.model import Job
from tests.test_core import send
from tests.test_features_jobs import job
from tests.test_features_jobs import make as make_base
from tests.test_research_pages import ABOUT, HOME, researcher

PAGES = {"acme.com/": HOME, "acme.com/about-us": ABOUT}


def make(*replies, researcher_=None):
    a, store = make_base([], *replies)
    j = Job(id="x1", title="Data Analyst", company="Acme", location="Lagos", url="https://jobs.example/x1",
            source="stub", description="Analyse farm data with python.")
    store.update_session("test:1", {"shown": {"1": j.to_dict()}, "counter": 1})
    a.researcher = researcher_
    return a, store


class WritingFeatureTest(unittest.IsolatedAsyncioTestCase):
    async def test_proposal_for_a_numbered_job(self):
        a, _ = make("Hello Acme, I know python.")
        out = await send(a, "proposal 1")
        self.assertIn("Your application for Data Analyst", out[0])
        self.assertTrue(out[0].endswith("Apply here: https://jobs.example/x1"))

    async def test_proposal_unknown_and_missing(self):
        a, _ = make()
        self.assertIn("don't have a job 9", (await send(a, "proposal 9"))[0])
        self.assertIn("Which job?", (await send(a, "proposal"))[0])

    async def test_pasted_description_gets_no_apply_link_and_no_invented_links(self):
        a, _ = make("Hi. See https://fake.example now.")
        out = await send(a, "/proposal We need a junior analyst who knows python and sql for our team")
        self.assertNotIn("fake.example", out[0])

    async def test_email_reads_the_site_and_writes(self):
        brief = json.dumps({"what_they_do": "Farm robots", "needs": ["python"],
                            "matches": [{"they_need": "python", "you_have": "python"}]})
        a, _ = make(brief, "Hello Acme team, I like your farm robots.", researcher_=researcher(PAGES))
        out = await send(a, "email 1 acme.com")
        joined = "\n".join(out)
        self.assertIn("Your cold email to Acme", joined)
        self.assertIn("I read 2 pages in depth", joined)
        self.assertIn("Job link: https://jobs.example/x1", joined)

    async def test_email_needs_a_number_and_a_researcher(self):
        a, _ = make()
        self.assertIn("Which company?", (await send(a, "email"))[0])
        self.assertIn("isn't set up", (await send(a, "email 1"))[0])

    async def test_portfolio_set_decline_and_show(self):
        a, store = make()
        self.assertIn("haven't given", (await send(a, "portfolio"))[0])
        self.assertIn("doesn't look", (await send(a, "portfolio hello there"))[0])
        self.assertIn("Saved", (await send(a, "portfolio https://ada.dev"))[0])
        self.assertEqual(store.profile("test:1")["portfolio"], "https://ada.dev")
        self.assertIn("https://ada.dev", (await send(a, "portfolio"))[0])
        await send(a, "no portfolio")
        p = store.profile("test:1")
        self.assertNotIn("portfolio", p)
        self.assertTrue(p["portfolio_declined"])
        await send(a, "portfolio ada.dev")
        self.assertNotIn("portfolio_declined", store.profile("test:1"))


BRIEF = json.dumps({"what_they_do": "Farm robots", "needs": ["python"]})


class CompanyEmailTest(unittest.IsolatedAsyncioTestCase):
    async def test_company_and_site_in_one_message(self):
        a, store = make(BRIEF, "Hello Acme team.", researcher_=researcher(PAGES))
        out = "\n".join(await send(a, "email Acme Robotics acme.com"))
        self.assertIn("Your cold email to Acme Robotics", out)
        self.assertEqual(store.session("test:1")["mode"], "ready")

    async def test_asks_for_the_site_then_writes(self):
        a, store = make(BRIEF, "Hello Acme team.", researcher_=researcher(PAGES))
        self.assertIn("What's Acme's website", (await send(a, "email Acme"))[0])
        self.assertEqual(store.session("test:1")["mode"], "awaiting_email")
        self.assertIn("What's Acme's website", (await send(a, "no idea what that is"))[0])   # not a link: asks again
        out = "\n".join(await send(a, "acme.com"))
        self.assertIn("Your cold email to Acme", out)
        self.assertEqual(store.session("test:1")["mode"], "ready")

    async def test_skip_then_paste_lines_about_them(self):
        a, store = make(BRIEF, "Hello Acme team.", researcher_=researcher(PAGES))
        await send(a, "email Acme")
        self.assertIn("Paste a few lines", (await send(a, "skip"))[0])
        self.assertIn("a bit short", (await send(a, "they build robots"))[0])
        out = "\n".join(await send(a, "Acme builds farm robots in Kano and is hiring a junior python data analyst now"))
        self.assertIn("Your cold email to Acme", out)

    async def test_any_command_leaves_the_question(self):
        a, store = make(researcher_=researcher(PAGES))
        await send(a, "email Acme")
        out = await send(a, "help")
        self.assertIn("everything I can do", out[0])
        self.assertEqual(store.session("test:1")["mode"], "ready")
        await send(a, "email Acme")
        self.assertIn("left that email", (await send(a, "cancel"))[0])
