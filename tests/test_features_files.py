import json
import unittest

from tests.test_cv import LONG, make_docx, make_pdf
from tests.test_features_jobs import make

EXTRACTED = json.dumps({"name": "Someone Else", "skills": ["excel"], "background": "Computer science",
                        "location": "Mars", "roles": ["analyst"]})


REVIEW = json.dumps({"field": "Data analysis", "roles": ["data analyst"],
                     "skills_to_build": [{"skill": "Power BI", "why": "build dashboards people use"}],
                     "add_if_true": ["data cleaning"], "cv_tips": ["Add a short summary at the top."]})


async def send_file(a, name, data, who="1"):
    return await a.handle_file("test", who, name, data)


class FilesTest(unittest.IsolatedAsyncioTestCase):
    async def test_cv_refreshes_the_profile_without_touching_name_or_place(self):
        a, store = make([], EXTRACTED)
        out = await send_file(a, "cv.pdf", make_pdf(LONG))
        p = store.profile("test:1")
        self.assertIn("excel", p["skills"])
        self.assertIn("python", p["skills"])
        self.assertEqual(p["name"], "Ada")
        self.assertEqual(p["location"], "Lagos, Nigeria")
        self.assertIn("updated your profile", out[0])

    async def test_cv_is_never_stored(self):
        a, store = make([], EXTRACTED)
        await send_file(a, "cv.docx", make_docx(LONG, "A second paragraph of the CV text"))
        stored = " ".join(m["content"] for m in store.recent_messages("test:1", 20))
        self.assertNotIn("University of Ilorin", stored)
        self.assertNotIn("University of Ilorin", str(store.session("test:1")))

    async def test_unreadable_file_gets_a_friendly_message(self):
        a, _ = make([])
        out = await send_file(a, "cv.png", b"\x89PNG....")
        self.assertIn("PDF and Word", out[0])

    async def test_cv_during_onboarding_answers_the_introduction(self):
        a, store = make([], REVIEW, EXTRACTED, "Profile text.")
        from tests.test_core import send
        store.update_session("test:1", {"mode": "new"})
        await send(a, "hi"); await send(a, "Ada")
        out = await send_file(a, "cv.pdf", make_pdf(LONG))
        self.assertIn("read your CV", out[0])
        self.assertIn("Skills to build", out[1])
        self.assertIn("city and country", out[2])
        done = await send(a, "Ilorin, Nigeria, yes remote")
        self.assertEqual(done[1], "Profile text.")
        p = store.profile("test:1")
        self.assertEqual(p["name"], "Ada")
        self.assertEqual(p["location"], "Ilorin, Nigeria")
        self.assertIn("excel", p["skills"])
        self.assertNotIn("University of Ilorin", str(store.session("test:1")))

    async def test_cv_before_name_asks_for_the_name(self):
        a, store = make([])
        store.update_session("test:1", {"mode": "new"})
        from tests.test_core import send
        await send(a, "hi")
        self.assertIn("what's your name", (await send_file(a, "cv.pdf", make_pdf(LONG)))[0])

    async def test_cv_while_practising(self):
        a, store = make([])
        store.update_session("test:1", {"mode": "practice"})
        self.assertIn("practice session", (await send_file(a, "cv.pdf", make_pdf(LONG)))[0])
