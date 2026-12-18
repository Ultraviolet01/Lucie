import json
import unittest

import httpx

from luice.chat import ChatClient
from luice.config import Provider
from luice.research.pages import Page, Research
from luice.writing.cold_email import clean_brief, write_cold_email
from luice.writing.documents import Writer

BRIEF = {"what_they_do": "Acme builds farm robots. See https://invented.example", "details": ["Robots weed fields"],
         "needs": ["a field data analyst"], "hooks": ["Robots weed fields"],
         "matches": [{"they_need": "data analysis", "you_have": "your SQL dashboards"}, {"they_need": "", "you_have": "x"}],
         "gaps": ["drone licence"], "contact": "Write to jobs@acme.example"}


def writer(*replies):
    queue, seen = list(replies), []

    def handler(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": queue.pop(0)}}]})

    return Writer(ChatClient([Provider("p", "https://p.example", "k", "m")], retry_delay=0, transport=httpx.MockTransport(handler))), seen


def research(text="Acme builds farm robots and hires analysts in Kano. Contact jobs@acme.example"):
    return Research(pages=[Page("https://acme.example/", "home", "Acme", text)])


class BriefTest(unittest.TestCase):
    def test_clean_brief_drops_invented_links_and_unknown_addresses(self):
        b = clean_brief(BRIEF, "Acme ... jobs@acme.example")
        self.assertNotIn("invented.example", b["what_they_do"])
        self.assertEqual(len(b["matches"]), 1)
        self.assertEqual(b["contact"], "Write to jobs@acme.example")
        self.assertEqual(clean_brief(BRIEF, "no address here")["contact"], "")
        self.assertEqual(clean_brief({"details": "not a list"}, ""), {})
        self.assertEqual(clean_brief("junk", ""), {})  # type: ignore[arg-type]


class EmailTest(unittest.IsolatedAsyncioTestCase):
    async def test_full_flow(self):
        w, seen = writer(json.dumps(BRIEF),
                         "Subject: Farm robots\nHi Acme team, I saw your robots \u2014 great. Mail ceo@fake.example or see https://fake.example.\nTips:\n- Check the name")
        out = await write_cold_email(w, {"name": "Ada", "skills": ["SQL"], "portfolio": "https://ada.dev"}, "Acme", research(),
                                     site_was_guessed=True, job_url="https://jobs.example/1")
        self.assertEqual(len(seen), 2)
        self.assertNotIn("{extra}", seen[1]["messages"][0]["content"])
        summary, email, notes = out.messages
        self.assertIn("What I learned about Acme from 1 page of their site:", summary)
        self.assertIn("How your CV fits:", summary)
        self.assertNotIn("\u2014", email)
        self.assertNotIn("fake.example", email)
        self.assertIn("https://ada.dev", email)
        self.assertIn("I found their website from the job listing: acme.example", notes)
        self.assertIn("Job link: https://jobs.example/1", notes)

    async def test_nothing_read_and_no_listing_refuses_without_calling_the_model(self):
        w, seen = writer()
        out = await write_cold_email(w, {}, "Acme", Research(failed=["https://nope.example/"]))
        self.assertIn("I couldn't open nope.example", out.messages[0])
        self.assertEqual(seen, [])

    async def test_listing_only_is_allowed_and_says_so(self):
        w, _ = writer("{}", "Subject: Hello\nHi team.")
        out = await write_cold_email(w, {"name": "Ada"}, "Acme", Research(failed=["https://nope.example/"]),
                                     about_job="JOB LISTING: Analyst")
        self.assertIn("based on the job listing only", out.messages[-1])


if __name__ == "__main__":
    unittest.main()


class ProjectBriefTest(unittest.TestCase):
    def test_the_project_is_kept_shown_and_given_to_the_writer(self):
        from luice.writing.cold_email import brief_for_person, brief_for_writer, clean_brief
        b = clean_brief({"what_they_do": "Farm robots", "project": "The Weeder cuts weeding time by 40 percent on 120 farms.",
                         "details": ["a"] * 8, "matches": []}, "")
        self.assertIn("40 percent", b["project"])
        self.assertEqual(len(b["details"]), 6)
        self.assertIn("Project: The Weeder", brief_for_writer(b))
        self.assertIn("The project: The Weeder", brief_for_person(b, "Acme", 5))

    def test_a_brief_with_only_a_project_still_counts(self):
        from luice.writing.cold_email import clean_brief
        self.assertTrue(clean_brief({"project": "A water sensor for farms"}, ""))
