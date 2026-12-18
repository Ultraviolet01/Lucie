import unittest

from luice.config import Settings
from luice.jobs import build_sources


def names(env):
    return [s.name for s in build_sources(Settings.from_env(env))]


class FactoryTest(unittest.TestCase):
    def test_keyed_sources_need_keys(self):
        n = names({})
        self.assertNotIn("Jooble", n)
        self.assertNotIn("JSearch", n)
        self.assertEqual(names({"JOOBLE_API_KEY": "k", "JSEARCH_API_KEY": "k"})[:3], ["Jooble", "JSearch", "MyJobMag"])

    def test_sources_can_be_turned_off(self):
        self.assertEqual(names({"JOB_SOURCES": "remotive,hn"}), ["Remotive", "Hacker News: Who is hiring"])

    def test_default_startup_pages_and_custom_ones(self):
        self.assertIn("GitLab careers page", names({"JOB_SOURCES": "startups"}))
        self.assertEqual(names({"JOB_SOURCES": "startups", "STARTUP_BOARDS": "ashby:acme=Acme"}), ["Acme careers page"])


if __name__ == "__main__":
    unittest.main()
