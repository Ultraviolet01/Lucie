import unittest
from datetime import datetime, timezone

from luice.scheduler import Scheduler
from tests.test_core import send
from tests.test_features_jobs import job, make
from tests.test_features_writing import make as make_writing
from tests.test_scheduler import at


def day(n, h):
    return datetime(2030, 1, n, h, 0, tzinfo=timezone.utc).timestamp()


def sched(a, now, sent=None):
    sent = [] if sent is None else sent

    async def send_(channel, chat_id, replies):
        sent.append(replies)
    s = Scheduler(a, send_, clock=lambda: now[0], pause=0, backoff=0)
    return s, sent


class CheckinTest(unittest.IsolatedAsyncioTestCase):
    async def test_asks_next_day_about_unapplied_jobs_then_not_again(self):
        now = [day(10, 10)]
        a, store = make([job(1), job(2)])
        a.clock = lambda: now[0]
        await send(a, "find")
        s, sent = sched(a, now)
        now[0] = day(10, 14)
        self.assertEqual(await s.tick(), 0)          # same day: too soon
        now[0] = day(11, 12)                          # next day, midday, and they have been quiet
        self.assertEqual(await s.tick(), 1)
        self.assertIn("Did you apply to any of the jobs", sent[0][0])
        self.assertIn("1. Data Analyst at Co1", sent[0][0])
        self.assertEqual(await s.tick(), 0)           # once a day
        now[0] = day(12, 12)
        self.assertEqual(await s.tick(), 1)           # still unanswered: asks again the next day

    async def test_not_at_night_and_not_right_after_chatting(self):
        now = [day(10, 10)]
        a, store = make([job(1)])
        a.clock = lambda: now[0]
        await send(a, "find")
        s, sent = sched(a, now)
        now[0] = day(11, 23)
        self.assertEqual(await s.tick(), 0)
        now[0] = day(11, 12)
        store.update_session("test:1", {"last_inbound_at": day(11, 11) + 1800})
        self.assertEqual(await s.tick(), 0)

    async def test_answers_none_and_applied(self):
        now = [day(10, 10)]
        a, store = make([job(1), job(2)])
        a.clock = lambda: now[0]
        await send(a, "find")
        s, sent = sched(a, now)
        now[0] = day(11, 12)
        await s.tick()
        self.assertIn("no rush", (await send(a, "none"))[0])
        self.assertIsNone(store.session("test:1").get("followups"))
        self.assertEqual(await s.tick(), 0)

    async def test_applied_clears_the_question(self):
        now = [day(10, 10)]
        a, store = make([job(1)])
        a.clock = lambda: now[0]
        await send(a, "find")
        await send(a, "applied 1")
        self.assertIsNone((store.session("test:1").get("followups") or {}).get("jobs"))

    async def test_proposal_followup_and_sent_marks_applied(self):
        now = [day(10, 10)]
        a, store = make_writing("Hello Acme.")
        a.clock = lambda: now[0]
        await send(a, "proposal 1")
        s, sent = sched(a, now)
        now[0] = day(11, 12)
        self.assertEqual(await s.tick(), 1)
        self.assertIn("How did it go with your proposal for Data Analyst at Acme", sent[0][0])
        self.assertIn("Well done", (await send(a, "sent"))[0])
        self.assertEqual([j["id"] for j in store.session("test:1")["applied"]], ["x1"])

    async def test_a_message_that_is_not_an_answer_is_just_chat(self):
        now = [day(10, 10)]
        a, store = make([job(1)], "{}", "Sure, here is advice.")
        a.clock = lambda: now[0]
        await send(a, "find")
        s, _ = sched(a, now)
        now[0] = day(11, 12)
        await s.tick()
        self.assertEqual(await send(a, "how do I answer tell me about yourself"), ["Sure, here is advice."])

    async def test_digest_carries_the_question_and_no_standalone_follows(self):
        now = [day(10, 10)]
        a, store = make([job(i) for i in range(1, 12)])
        a.clock = lambda: now[0]
        await send(a, "find")
        store.update_session("test:1", {"daily": "08:00", "daily_sent": "2030-01-10"})
        s, sent = sched(a, now)
        now[0] = day(11, 8)
        await s.tick()
        text = "\n".join(sent[0])
        self.assertIn("Good morning", text)
        self.assertIn("Did you apply to any of the jobs", text)
        now[0] = day(11, 13)
        self.assertEqual(await s.tick(), 0)
