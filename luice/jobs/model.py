"""A job listing, and small helpers that work on listings."""
from __future__ import annotations

import datetime as dt
import html
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Job:
    """One listing exactly as a job board gave it. Frozen, so it is safe to share between users:
    anything personal (why it fits someone) lives next to a job, never on it."""
    id: str
    title: str
    company: str
    location: str
    url: str          # always the board's own link
    source: str
    remote: bool = False
    job_type: str = ""
    salary: str = ""
    posted: str = ""  # YYYY-MM-DD when known
    tags: tuple[str, ...] = field(default_factory=tuple)
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {**self.__dict__, "tags": list(self.tags), "description": self.description[:1500]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Job":
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        known["tags"] = tuple(known.get("tags") or ())
        return cls(**known)


def strip_html(text: str) -> str:
    text = re.sub(r"<(?:br|p|li|div)\b[^>]*>", " ", text or "", flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def is_web_link(url: str) -> bool:
    return bool(re.match(r"https?://[^\s]+$", url or ""))


FUTURE_GRACE_DAYS = 2  # boards and time zones can put a listing a day or two ahead; more than that is a bad date


def is_recent(job: Job, max_age_days: int, today: dt.date | None = None) -> bool:
    """False when the listing has a date and it is older than the limit or too far in the future, or when it has
    something shaped like a date that is not a real one. A listing with no date at all is kept."""
    raw = (job.posted or "")[:10]
    try:
        posted = dt.date.fromisoformat(raw)
    except ValueError:
        return not re.match(r"\d{4}-\d{2}-\d{2}", raw)  # "2099-99-99" looks like a date but is not one: drop it
    age = ((today or dt.date.today()) - posted).days
    return -FUTURE_GRACE_DAYS <= age <= max_age_days


def workplace(job: Job) -> str:
    """'Remote', 'Hybrid', 'On-site', or '' when the listing does not say. A job that is not marked remote is
    not necessarily on-site: it can be hybrid, or the board may simply not tell us."""
    text = " ".join([job.title, job.location, job.job_type, *job.tags]).lower()
    if "hybrid" in text:
        return "Hybrid"  # the listing's own words win over a board's blanket remote flag
    if job.remote:
        return "Remote"
    if re.search(r"\bon[\s-]?site\b|\bin[\s-]office\b", text):
        return "On-site"
    return ""


def job_key(job: Job) -> str:
    """The same role by title and company, whichever board listed it. Used to remember what was already shown."""
    return "k:" + "|".join(re.sub(r"\W+", " ", s.lower()).strip() for s in (job.title, job.company))


def dedupe(jobs: list[Job]) -> list[Job]:
    """The same role on two boards (same title and company) is shown once; the first copy wins."""
    seen: set[tuple[str, str]] = set()
    out = []
    for job in jobs:
        key = tuple(re.sub(r"\W+", " ", s.lower()).strip() for s in (job.title, job.company))
        if key not in seen:
            seen.add(key)  # type: ignore[arg-type]
            out.append(job)
    return out
