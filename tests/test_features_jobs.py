import json
import datetime as _dt
import unittest

from luice.core import Lucie
from luice.jobs.model import Job
from luice.jobs.sources import Board, Source
from tests.test_core import send
from tests.test_writing_documents import chat
from luice.config import Settings
from luice.store import Store

TODAY = _dt.date.today().isoformat()


def job(i, title="Data Analyst", remote=True, **kw):
    return Job(id=f"j{i}", title=title, company=f"Co{i}", location="Remote", url=f"https://jobs.example/{i}",
               source="stub", remote=remote, description="python sql data analysis", posted=TODAY, **kw)


class Stub(Source):
    name = "stub"

    def __init__(self, jobs):
        self.jobs = jobs

    async def fetch(self, http):
        return self.jobs


def make(jobs, *replies):
    client, seen = chat(*replies)
    settings = Settings.from_env({"LLM_1_API_KEY": "k", "LLM_1_BASE_URL": "https://p.example", "LLM_1_MODEL": "m"})
    store = Store()
    store.ensure_user("test:1")
    store.update_profile("test:1", {"name": "Ada", "skills": ["python", "sql"], "roles": ["data analyst"],
                                     "location": "Lagos, Nigeria", "remote_ok": True})
    store.update_session("test:1", {"mode": "ready"})
    return Lucie(store, client, settings, board=Board([Stub(jobs)])), store


class JobsFeatureTest(unittest.IsolatedAsyncioTestCase):
    async def test_find_numbers_jobs_and_more_skips_seen(self):
        a, store = make([job(i) for i in range(1, 9)], json.dumps({"picks": [{"n": 1, "why": "Fits you"}]}), "{}")
        first = await send(a, "find")
        self.assertIn("**Job 1:", first[0])
        self.assertIn("Apply: https://jobs.example/", first[0])
        self.assertEqual(store.session("test:1")["counter"], 1)
        again = await send(a, "find more")
        self.assertIn("**Job 2:", again[0])
        ids = [s for s in store.session("test:1")["seen"]]
        self.assertEqual(len(ids), len(set(ids)))

    async def test_nothing_found(self):
        a, _ = make([])
        self.assertIn("couldn't find", (await send(a, "find"))[0])

    async def test_applied_flow(self):
        a, store = make([job(1), job(2)])
        self.assertIn("haven't told me", (await send(a, "applied"))[0])
        await send(a, "find")
        self.assertIn("Noted", (await send(a, "applied 1"))[0])
        self.assertIn("don't have a job 99", (await send(a, "applied 99"))[0])
        await send(a, "applied 1")
        listing = (await send(a, "applied"))[0]
        self.assertEqual(listing.count("- "), 1)

    async def test_daily_and_timezone(self):
        a, store = make([])
        self.assertIn("08:00", (await send(a, "daily 08:00"))[0])
        self.assertEqual(store.session("test:1")["daily"], "08:00")
        self.assertIn("18:30", (await send(a, "daily 6:30pm"))[0])
        self.assertIn("like this", (await send(a, "daily 25:00"))[0])
        self.assertIn("off", (await send(a, "daily off"))[0])
        self.assertIsNone(store.session("test:1").get("daily"))
        self.assertIn("Africa/Lagos", (await send(a, "timezone Africa/Lagos"))[0])
        self.assertEqual(store.session("test:1")["timezone"], "Africa/Lagos")
        self.assertIn("don't know", (await send(a, "timezone Mars/Base"))[0])

    async def test_no_board(self):
        a, _ = make([])
        a.board = None
        self.assertIn("isn't set up", (await send(a, "find"))[0])


class FindExtrasTest(unittest.IsolatedAsyncioTestCase):
    async def test_count_and_query(self):
        from luice.features.jobs import parse_find
        self.assertEqual(parse_find("10 data jobs"), (10, "data jobs"))
        self.assertEqual(parse_find("50"), (10, ""))
        self.assertEqual(parse_find("0 jobs"), (1, ""))
        self.assertEqual(parse_find("remote design"), (5, "remote design"))
        self.assertEqual(parse_find(""), (5, ""))

    async def test_find_ten_shows_ten(self):
        a, store = make([job(i) for i in range(1, 14)])
        out = await send(a, "find 10")
        self.assertEqual(sum(m.count("**Job") for m in out), 10)

    async def test_five_jobs_and_the_note_arrive_as_one_message(self):
        a, store = make([job(i) for i in range(1, 8)])
        out = await send(a, "find")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].count("**Job"), 5)
        self.assertIn("never pay", out[0])

    async def test_find_more_repeats_the_last_search(self):
        a, store = make([job(i, "Data Analyst") for i in range(1, 7)] + [job(i, "Nurse Assistant") for i in range(7, 12)])
        await send(a, "find data analyst")
        self.assertEqual(store.session("test:1")["last_query"], "data analyst")
        await send(a, "find more")
        self.assertEqual(store.session("test:1")["last_query"], "data analyst")

    async def test_unapplied_note_and_last_list(self):
        a, store = make([job(i) for i in range(1, 12)])
        await send(a, "find")
        await send(a, "applied 1")
        again = await send(a, "find")
        self.assertIn("haven't marked as applied", again[0])
        self.assertNotIn("1. Data Analyst at Co1", again[0])
        self.assertIn("2. Data Analyst", again[0])
        last = await send(a, "last")
        self.assertIn("**Job 6:", last[0])
        sentence = await send(a, "which jobs did you show me last?")
        self.assertIn("**Job 6:", sentence[0])

    async def test_last_before_any_search_and_in_a_sentence(self):
        a, _ = make([])
        self.assertIn("haven't shown", (await send(a, "last"))[0])
        a2, _ = make([], "Sure.")
        self.assertEqual(await send(a2, "what was the last thing I should fix on my CV?"), ["Sure."])


class PlaceQuestionTest(unittest.IsolatedAsyncioTestCase):
    async def test_local_search_without_a_place_asks_then_searches(self):
        a, store = make([job(1, remote=False)])
        store.update_profile("test:1", {"location": None, "remote_ok": False})
        out = await send(a, "find")
        self.assertIn("which city and country", out[0].lower())
        self.assertEqual(store.session("test:1")["mode"], "awaiting_place")
        self.assertIn("couldn't tell", (await send(a, "I do not know where I am right now"))[0])
        done = await send(a, "Remote, Nigeria")
        self.assertEqual(store.profile("test:1")["location"], "Nigeria")
        self.assertIn("Searching now", done[0])
        self.assertEqual(store.session("test:1")["mode"], "ready")

    async def test_remote_people_are_not_asked(self):
        a, store = make([job(1)])
        store.update_profile("test:1", {"location": None})
        out = await send(a, "find")
        self.assertTrue(out[0].startswith("**Job 1"))

    async def test_a_command_cancels_the_place_question(self):
        a, store = make([])
        store.update_profile("test:1", {"location": None, "remote_ok": False})
        await send(a, "find")
        self.assertIn("everything I can do", (await send(a, "help"))[0])
        self.assertEqual(store.session("test:1")["mode"], "ready")


class NoRepeatsTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_second_find_does_not_show_the_same_jobs_again(self):
        jobs = [job(i) for i in range(1, 7)]
        pick = lambda *ns: json.dumps({"picks": [{"n": n, "why": "Fits"} for n in ns]})
        a, store = make(jobs, pick(1, 2, 3), pick(1, 2, 3))
        first = await send(a, "find")
        second = await send(a, "find")
        shown = [j["company"] for j in store.session("test:1")["shown"].values()]
        self.assertEqual(len(shown), len(set(shown)))      # no company twice in what was numbered
        cards = "".join(m for m in second if m.startswith("**Job"))
        self.assertTrue(cards)
        for old in ("Co1", "Co2", "Co3"):
            self.assertNotIn(old, cards)

    async def test_the_same_role_listed_under_another_id_is_not_shown_again(self):
        a, store = make([job(1)], json.dumps({"picks": [{"n": 1, "why": "Fits"}]}))
        await send(a, "find")
        a.board = Board([Stub([Job(id="other-id", title="Data Analyst", company="Co1", location="Remote",
                                   url="https://other.example/1", source="other", remote=True,
                                   description="python sql", posted=TODAY)])])
        out = await send(a, "find")
        self.assertIn("No new matches", out[-1])

    async def test_nothing_new_points_to_last(self):
        a, _ = make([job(1)], json.dumps({"picks": [{"n": 1, "why": "x"}]}))
        await send(a, "find")
        self.assertIn("\"last\"", (await send(a, "find"))[-1])
