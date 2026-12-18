import json
import unittest

from tests.test_core import send
from tests.test_features_jobs import job, make
from tests.test_features_writing import PAGES, make as make_writing
from tests.test_research_pages import researcher


def reply(text="", action="none", args=None, remember=None):
    return json.dumps({"reply": text, "action": action, "args": args or {}, "remember": remember or {}})


class AgentTest(unittest.IsolatedAsyncioTestCase):
    async def test_plain_answer(self):
        a, _ = make([], reply("Start with two small projects."))
        self.assertEqual(await send(a, "how do I get my first data job without experience"),
                         ["Start with two small projects."])

    async def test_asking_for_jobs_runs_the_search(self):
        a, store = make([job(i, "Data Analyst") for i in range(1, 4)],
                        reply("Sure, looking.", "find_jobs", {"query": "data analyst", "work_mode": "remote"}), "{}")
        out = await send(a, "I want a remote data analyst job please")
        self.assertEqual(out[0], "Sure, looking.")
        self.assertTrue(any(m.startswith("**Job 1:") for m in out))
        self.assertEqual(store.session("test:1")["last_query"], "data analyst remote")

    async def test_local_work_mode_searches_near_the_person(self):
        near = job(1, "Data Analyst", remote=False)
        far = job(2, "Data Analyst", remote=True)
        near = type(near)(**{**near.__dict__, "location": "Lagos, Nigeria"})
        a, store = make([near, far], reply("", "find_jobs", {"query": "data analyst", "work_mode": "local"}), "{}")
        out = await send(a, "I need something near me in data work")
        cards = [m for m in out if m.startswith("**Job")]
        self.assertEqual(len(cards), 1)
        self.assertNotIn("(Remote)", cards[0])   # not marked remote, but the board does not say on-site either
        self.assertNotIn("(On-site)", cards[0])

    async def test_proposal_by_number_and_invented_numbers_are_refused(self):
        a, _ = make_writing(reply("On it.", "write_proposal", {"job_number": 1}), "Dear Acme, hello.")
        out = await send(a, "please write an application for the first one")
        self.assertEqual(out[0], "On it.")
        self.assertIn("Your application for Data Analyst", out[1])
        a2, _ = make_writing(reply("", "write_proposal", {"job_number": 77}))
        self.assertIn("don't have a job 77", (await send(a2, "write one for job seventy seven"))[0])

    async def test_email_action_reads_the_site(self):
        brief = json.dumps({"what_they_do": "Farm robots", "needs": ["python"]})
        a, _ = make_writing(reply("", "write_email", {"job_number": 1, "website": "acme.com"}), brief,
                            "Hello Acme team.", researcher_=researcher(PAGES))
        out = "\n".join(await send(a, "cold email to the first company, their site is acme.com"))
        self.assertIn("Your cold email to Acme", out)

    async def test_practice_and_daily_actions(self):
        a, store = make([], reply("Ready.", "start_practice", {"practice_type": "salary"}), "First question?")
        out = await send(a, "I want to practise asking for more money")
        self.assertIn("First question?", out[-1])
        self.assertEqual(store.session("test:1")["mode"], "practice")
        a2, store2 = make([], reply("", "set_daily", {"time": "07:30"}))
        await send(a2, "send me jobs every morning at half seven")
        self.assertEqual(store2.session("test:1")["daily"], "07:30")

    async def test_unknown_actions_do_nothing_and_cannot_delete(self):
        a, store = make([], reply("Done.", "delete_everything"))
        self.assertEqual(await send(a, "please wipe me"), ["Done."])
        self.assertTrue(store.exists("test:1"))

    async def test_remember_follows_the_same_safety_rules_as_update(self):
        a, store = make([], reply("Noted.", remember={"skills": ["figma"], "location": "Mars",
                                                      "portfolio": "https://fake.example"}))
        await send(a, "by the way I also know figma")
        p = store.profile("test:1")
        self.assertIn("figma", p["skills"])
        self.assertEqual(p["location"], "Lagos, Nigeria")
        self.assertNotIn("portfolio", p)

    async def test_model_that_ignores_the_format_still_gets_a_clean_answer(self):
        a, _ = make([], "Just write a short summary \u2014 see https://invented.example")
        out = await send(a, "tips for a CV summary?")
        self.assertNotIn("invented.example", out[0])
        self.assertNotIn("\u2014", out[0])

    async def test_job_listing_text_is_shown_as_data_with_only_titles(self):
        from luice.features.agent import last_jobs
        a, store = make([job(1)])
        await send(a, "find")
        listing = last_jobs(store.session("test:1"))
        self.assertEqual(listing, "1. Data Analyst at Co1")


class NewActionsTest(unittest.IsolatedAsyncioTestCase):
    async def test_asking_what_to_learn_shows_the_skills_gap(self):
        from tests.test_features_review import REVIEW
        a, _ = make([], reply("Let me check.", "skills_gap"), REVIEW)
        out = await send(a, "what skills should I add to keep up with other data analysts?")
        self.assertEqual(out[0], "Let me check.")
        self.assertIn("Skills to build", out[1])

    async def test_asking_for_funded_startups_runs_that_search(self):
        a, _ = make([], reply("On it.", "find_startups"))
        out = await send(a, "any startups that just got funding?")
        self.assertEqual(out[0], "On it.")
        self.assertIn("can't read startup news", out[1])   # no feeds in the test app

    async def test_cv_tips_without_a_cv_asks_for_one(self):
        a, _ = make([], reply("", "cv_tips"))
        out = await send(a, "how can I improve my CV?")
        self.assertIn("Send me your CV", out[-1])
