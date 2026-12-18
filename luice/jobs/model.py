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


def is_recent(job: Job, max_age_days: int, today: dt.date | None = None) -> bool:
    """False only when the listing has a date and it is older than the limit."""
    try:
        posted = dt.date.fromisoformat(job.posted[:10])
    except ValueError:
        return True
    return ((today or dt.date.today()) - posted).days <= max_age_days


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
