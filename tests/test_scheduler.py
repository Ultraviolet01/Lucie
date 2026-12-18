import unittest
from datetime import datetime, timezone

from luice.scheduler import Scheduler, Undeliverable, is_due
from tests.test_features_jobs import job, make


def at(h, m=0, day=10):
    return datetime(2030, 1, day, h, m, tzinfo=timezone.utc).timestamp()


class IsDueTest(unittest.TestCase):
    def test_window_and_once_per_day(self):
        local = lambda h, m=0: datetime(2030, 1, 10, h, m)
        self.assertFalse(is_due("08:00", local(7, 59), None))
        self.assertTrue(is_due("08:00", local(8, 0), None))
        self.assertTrue(is_due("08:00", local(9, 59), None))
        self.assertFalse(is_due("08:00", local(10, 1), None))      # bot was off: not sent late
        self.assertFalse(is_due("08:00", local(8, 5), "2030-01-10"))
        self.assertTrue(is_due("08:00", local(8, 5), "2030-01-09"))
        self.assertFalse(is_due("bad", local(8), None))


class SchedulerTest(unittest.IsolatedAsyncioTestCase):
    def setup(self, jobs, clock):
        a, store = make(jobs)
        store.update_session("test:1", {"daily": "08:00"})
        sent = []

        async def send(channel, chat_id, replies):
            sent.append((channel, chat_id, replies))

        return Scheduler(a, send, clock=clock, pause=0, backoff=0), store, sent

    async def test_digest_sent_once_a_day_with_new_jobs_only(self):
        now = [at(8)]
        s, store, sent = self.setup([job(1), job(2)], lambda: now[0])
        self.assertEqual(await s.tick(), 1)
        self.assertEqual(sent[0][:2], ("test", "1"))
        self.assertIn("Good morning Ada", sent[0][2][0])
        self.assertIn("**Job 1:", sent[0][2][1])
        self.assertEqual(await s.tick(), 0)            # same day: nothing more
        now[0] = at(8, day=11)
        self.assertEqual(await s.tick(), 0)            # next day, but no job they haven't seen
        self.assertEqual(store.session("test:1")["daily_sent"], "2030-01-11")

    async def test_time_zone_is_respected(self):
        s, store, sent = self.setup([job(1)], lambda: at(7))   # 07:00 UTC = 08:00 in Lagos
        store.update_session("test:1", {"timezone": "Africa/Lagos"})
        self.assertEqual(await s.tick(), 1)

    async def test_not_due_yet_and_off(self):
        s, store, sent = self.setup([job(1)], lambda: at(6))
        self.assertEqual(await s.tick(), 0)
        store.update_session("test:1", {"daily": None})
        s.clock = lambda: at(8)
        self.assertEqual(await s.tick(), 0)

    async def test_blocked_user_is_switched_off(self):
        s, store, sent = self.setup([job(1)], lambda: at(8))

        async def refuse(*a):
            raise Undeliverable()
        s.send = refuse
        await s.tick()
        self.assertIsNone(store.session("test:1").get("daily"))

    async def test_one_failure_does_not_stop_the_others(self):
        s, store, sent = self.setup([job(1)], lambda: at(8))
        store.ensure_user("test:2")
        store.update_profile("test:2", {"name": "Bo", "skills": ["python"], "remote_ok": True})
        store.update_session("test:2", {"mode": "ready", "daily": "08:00"})
        calls = []

        async def flaky(channel, chat_id, replies):
            calls.append(chat_id)
            if chat_id == "1":
                raise RuntimeError("network")
        s.send = flaky
        await s.tick()
        self.assertEqual(sorted(set(calls)), ["1", "2"])

    async def test_old_messages_are_pruned(self):
        s, store, _ = self.setup([], lambda: at(12))
        store.add_message("test:1", "user", "old", at(12) - 40 * 86400)
        store.add_message("test:1", "user", "new", at(12))
        await s.tick()
        self.assertEqual([m["content"] for m in store.recent_messages("test:1")], ["new"])

    async def test_people_still_in_setup_get_no_digest(self):
        s, store, sent = self.setup([job(1)], lambda: at(8))
        store.update_session("test:1", {"mode": "onboarding"})
        self.assertEqual(await s.tick(), 0)


class RetryTest(unittest.IsolatedAsyncioTestCase):
    def setup(self, fail_times):
        a, store = make([job(1), job(2)])
        store.update_session("test:1", {"daily": "08:00"})
        calls = []

        async def send(channel, chat_id, replies):
            calls.append(1)
            if len(calls) <= fail_times:
                raise RuntimeError("network")
        return Scheduler(a, send, clock=lambda: at(8), pause=0, backoff=0), store, calls

    async def test_a_flaky_send_is_retried_in_the_same_pass(self):
        s, store, calls = self.setup(2)
        self.assertEqual(await s.tick(), 1)
        self.assertEqual(len(calls), 3)

    async def test_failed_digest_gives_the_jobs_back_and_is_tried_again(self):
        s, store, calls = self.setup(3)          # all 3 attempts of the first pass fail
        self.assertEqual(await s.tick(), 0)
        self.assertEqual(store.session("test:1").get("seen") or [], [])   # not marked as seen
        self.assertIsNone(store.session("test:1").get("daily_sent"))
        self.assertEqual(await s.tick(), 1)      # next pass delivers the same jobs
        self.assertTrue(store.session("test:1")["seen"])

    async def test_gives_up_for_the_day_after_repeated_failures(self):
        s, store, calls = self.setup(99)
        for _ in range(3):
            await s.tick()
        n = len(calls)
        await s.tick()
        self.assertEqual(len(calls), n)           # no fourth round
        self.assertEqual(store.session("test:1")["daily_sent"], "2030-01-10")
