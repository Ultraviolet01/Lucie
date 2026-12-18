"""A company's own public job page on Greenhouse, Lever or Ashby.

These boards are open APIs, one request per company. The link is the company's own job page,
which also suits a cold email. Configure companies as "ats:board=Company", e.g. "greenhouse:gitlab=GitLab".
"""
from __future__ import annotations

import html
import re

import httpx

from .feeds import salary_text, unix_date
from .model import Job, strip_html
from .sources import Source

DEFAULT_BOARDS = ("greenhouse:gitlab=GitLab,greenhouse:vercel=Vercel,greenhouse:figma=Figma,"
                  "lever:palantir=Palantir,ashby:supabase=Supabase,ashby:linear=Linear,ashby:posthog=PostHog")
SLUG = re.compile(r"[A-Za-z0-9._-]{1,80}")


class StartupBoard(Source):
    def __init__(self, ats: str, slug: str, company: str):
        if ats not in ("greenhouse", "lever", "ashby") or not SLUG.fullmatch(slug):
            raise ValueError(f"unsupported job board: {ats}:{slug}")
        self.ats, self.slug, self.company = ats, slug, company
        self.name = f"{company} careers page"

    @property
    def key(self) -> str:
        return f"{self.ats}:{self.slug}"

    async def fetch(self, http: httpx.AsyncClient) -> list[Job]:
        return await getattr(self, f"_{self.ats}")(http)

    async def _greenhouse(self, http: httpx.AsyncClient) -> list[Job]:
        r = await http.get(f"https://boards-api.greenhouse.io/v1/boards/{self.slug}/jobs", params={"content": "true"})
        r.raise_for_status()
        jobs = []
        for j in r.json().get("jobs", []):
            place = ((j.get("location") or {}).get("name") or "").strip()
            jobs.append(Job(
                id=f"greenhouse:{self.slug}:{j.get('id')}", title=j.get("title") or "",
                company=j.get("company_name") or self.company, location=place, url=j.get("absolute_url") or "",
                source=self.name, remote="remote" in place.lower(),
                posted=str(j.get("first_published") or j.get("updated_at") or "")[:10],
                tags=tuple(d.get("name", "") for d in j.get("departments") or [] if isinstance(d, dict)),
                description=strip_html(html.unescape(j.get("content") or ""))[:3000]))  # sent as escaped HTML
        return jobs

    async def _lever(self, http: httpx.AsyncClient) -> list[Job]:
        r = await http.get(f"https://api.lever.co/v0/postings/{self.slug}", params={"mode": "json"})
        r.raise_for_status()
        jobs = []
        for j in r.json():
            cats = j.get("categories") or {}
            place = cats.get("location") or ", ".join(cats.get("allLocations") or [])
            pay = j.get("salaryRange") or {}
            mode = (j.get("workplaceType") or "").lower()
            jobs.append(Job(
                id=f"lever:{self.slug}:{j.get('id')}", title=j.get("text") or "", company=self.company,
                location=place, url=j.get("hostedUrl") or "", source=self.name,
                remote=mode == "remote" or "remote" in place.lower(), job_type=cats.get("commitment") or "",
                salary=salary_text(pay.get("min"), pay.get("max"), pay.get("currency"), pay.get("interval")),
                posted=unix_date(j.get("createdAt"), 1000),
                tags=tuple(t for t in (cats.get("team"), cats.get("department")) if t),
                description=(j.get("descriptionPlain") or "")[:3000]))
        return jobs

    async def _ashby(self, http: httpx.AsyncClient) -> list[Job]:
        r = await http.get(f"https://api.ashbyhq.com/posting-api/job-board/{self.slug}",
                           params={"includeCompensation": "true"})
        r.raise_for_status()
        kinds = {"FullTime": "Full time", "PartTime": "Part time", "Intern": "Internship",
                 "Contract": "Contract", "Temporary": "Temporary"}
        jobs = []
        for j in r.json().get("jobs", []):
            if j.get("isListed") is False:  # reachable only by direct link; the company keeps it off its board
                continue
            pay = j.get("compensation") or {}
            mode = j.get("workplaceType") or ""
            jobs.append(Job(
                id=f"ashby:{self.slug}:{j.get('id') or j.get('jobUrl')}", title=j.get("title") or "",
                company=self.company, location=j.get("location") or "", url=j.get("jobUrl") or "",
                source=self.name,
                remote=mode == "Remote" or (j.get("isRemote") is True and not mode),  # hybrid is not remote
                job_type=kinds.get(j.get("employmentType") or "", j.get("employmentType") or ""),
                salary=pay.get("compensationTierSummary") or pay.get("scrapeableCompensationSalarySummary") or "",
                posted=str(j.get("publishedAt") or "")[:10],
                tags=tuple(t for t in (j.get("department"), j.get("team")) if t),
                description=(j.get("descriptionPlain") or "")[:3000]))
        return jobs


def parse_boards(text: str) -> list[StartupBoard]:
    """'greenhouse:gitlab=GitLab, ashby:linear' -> boards. Entries that make no sense are skipped."""
    boards = []
    for item in text.split(","):
        ats, _, rest = item.strip().partition(":")
        slug, _, company = rest.partition("=")
        try:
            boards.append(StartupBoard(ats.strip().lower(), slug.strip(), company.strip() or slug.strip().replace("-", " ").title()))
        except ValueError:
            continue
    return boards
