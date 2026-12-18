import os
import tempfile
import unittest

from luice.store import Store


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.s = Store()
        self.s.ensure_user("t:1")

    def test_profile_updates_merge_and_remove(self):
        self.assertEqual(self.s.update_profile("t:1", {"name": "Ada", "city": "Lagos"}), {"name": "Ada", "city": "Lagos"})
        self.assertEqual(self.s.update_profile("t:1", {"city": None, "age": 30}), {"name": "Ada", "age": 30})
        self.assertEqual(self.s.profile("t:1"), {"name": "Ada", "age": 30})

    def test_session_is_separate_from_the_profile(self):
        self.s.update_profile("t:1", {"name": "Ada"})
        self.assertEqual(self.s.update_session("t:1", {"mode": "ready", "n": 1}), {"mode": "ready", "n": 1})
        self.assertEqual(self.s.update_session("t:1", {"n": None}), {"mode": "ready"})
        self.assertEqual(self.s.profile("t:1"), {"name": "Ada"})
        self.assertEqual(self.s.update_session("t:9", {"a": 1}), {})

    def test_unknown_user_has_empty_profile_and_ignores_updates(self):
        self.assertEqual(self.s.profile("t:9"), {})
        self.assertEqual(self.s.update_profile("t:9", {"a": 1}), {})
        self.assertFalse(self.s.exists("t:9"))

    def test_messages_come_back_oldest_first_and_limited(self):
        for i in range(5):
            self.s.add_message("t:1", "user", f"m{i}")
        self.assertEqual([m["content"] for m in self.s.recent_messages("t:1", 3)], ["m2", "m3", "m4"])

    def test_long_message_is_cut(self):
        self.s.add_message("t:1", "user", "x" * 9000)
        self.assertEqual(len(self.s.recent_messages("t:1")[0]["content"]), 4000)

    def test_delete_removes_everything_and_blocks_late_messages(self):
        self.s.add_message("t:1", "user", "hello")
        self.assertTrue(self.s.delete_user("t:1"))
        self.assertEqual(self.s.recent_messages("t:1"), [])
        self.assertFalse(self.s.add_message("t:1", "assistant", "late reply"))  # nothing comes back after deletion
        self.assertEqual(self.s.recent_messages("t:1"), [])
        self.assertFalse(self.s.delete_user("t:1"))

    def test_prune_only_removes_old_messages(self):
        self.s.add_message("t:1", "user", "old", now=0)
        self.s.add_message("t:1", "user", "new", now=100 * 86400)
        self.assertEqual(self.s.prune_messages(30, now=101 * 86400), 1)
        self.assertEqual([m["content"] for m in self.s.recent_messages("t:1")], ["new"])

    def test_survives_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.db")
            a = Store(path)
            a.ensure_user("t:2")
            a.update_profile("t:2", {"k": "v"})
            a.close()
            self.assertEqual(Store(path).profile("t:2"), {"k": "v"})


if __name__ == "__main__":
    unittest.main()
