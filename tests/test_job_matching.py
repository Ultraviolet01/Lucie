import unittest

from luice.jobs.matching import (filter_remote, has_word, kinds_of, nearness, prefer_kinds, rank, score,
                                 search_terms, wanted_kinds)
from luice.jobs.model import Job


def job(title="Data Analyst", **kw):
    base = dict(id=title, title=title, company="Acme", location="Remote", url="https://a.example/1", source="T")
    return Job(**{**base, **kw})


class MatchingTest(unittest.TestCase):
    def test_whole_words_only(self):
        self.assertFalse(has_word("Manager", "r"))
        self.assertTrue(has_word("R Developer", "r"))
        self.assertTrue(has_word("C++ Engineer", "c++"))
        self.assertFalse(has_word("Internet Marketing", "intern"))

    def test_kinds(self):
        self.assertEqual(kinds_of(job("Internet Marketing Manager")), set())
        self.assertEqual(kinds_of(job("International Sales")), set())
        self.assertEqual(kinds_of(job("Data Intern")), {"internship"})
        self.assertEqual(kinds_of(job(job_type="Part time")), {"part-time"})

    def test_wanted_kinds_request_beats_profile(self):
        p = {"job_types": ["full-time"]}
        self.assertEqual(wanted_kinds(p, "design internship"), {"internship"})
        self.assertEqual(wanted_kinds(p, "design"), {"full-time"})

    def test_search_terms(self):
        p = {"keywords": ["ui designer"], "roles": ["Product Designer"], "skills": ["Figma", "ui designer"]}
        self.assertEqual(search_terms(p, "remote design jobs"), ["design", "ui designer", "product designer", "figma"])

    def test_one_letter_skill_does_not_match_everything(self):
        self.assertEqual(score(job("Accountant"), ["r"], {}), 0)
        self.assertGreater(score(job("R Developer"), ["r"], {}), 0)

    def test_score_order_title_beats_description(self):
        in_title = score(job("Python Developer"), ["python"], {})
        in_body = score(job("Developer", description="we use python"), ["python"], {})
        self.assertGreater(in_title, in_body)

    def test_entry_level_prefers_junior_over_senior(self):
        p = {"experience_level": "graduate"}
        self.assertGreater(score(job("Junior Data Analyst"), ["data analyst"], p),
                           score(job("Senior Data Analyst"), ["data analyst"], p))

    def test_remote_filter_and_prefer_kinds(self):
        a, b = job("A", remote=True), job("B", remote=False)
        self.assertEqual(filter_remote([a, b], False), [b])
        self.assertEqual(filter_remote([a, b], None), [a, b])
        intern, plain = job("Data Intern"), job("Data Analyst")
        self.assertEqual(prefer_kinds([plain, intern], {"internship"}, minimum=1), [intern, plain])
        # too few of the wanted kind: nothing is hidden, order is kept
        self.assertEqual(prefer_kinds([plain, intern], {"full-time"}, minimum=5), [plain, intern])

    def test_nearness_and_local_rank(self):
        lagos = job("Data Analyst", id="1", location="Lagos, Nigeria", remote=False)
        ng = job("Data Analyst II", id="2", location="Abuja, Nigeria", remote=False)
        elsewhere = job("Data Analyst III", id="3", location="Berlin", remote=False)
        self.assertEqual([nearness(j, "Lagos", "Nigeria") for j in (lagos, ng, elsewhere)], [2, 1, 0])
        out = rank([elsewhere, ng, lagos], ["data analyst"], {}, remote=False, near=("Lagos", "Nigeria"))
        self.assertEqual([j.id for j in out], ["1", "2"])


if __name__ == "__main__":
    unittest.main()
