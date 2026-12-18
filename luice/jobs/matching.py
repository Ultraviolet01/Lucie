"""Choosing which listings suit a person: search words, scoring, and filters.

Everything here matches whole words only, so the skill "R" never matches "Manager" and
"intern" never matches "Internet" or "International".
"""
from __future__ import annotations

import re
from typing import Any

from .model import Job

STOPWORDS = {"a", "an", "and", "or", "the", "of", "in", "for", "with", "to", "i", "my", "job", "jobs", "work",
             "opportunity", "opportunities", "role", "roles", "position", "positions", "opening", "openings"}
WORKPLACE = re.compile(r"\b(?:remote(?:ly)?|work from home|wfh|anywhere|on-?site|in-?person|hybrid|local|near me|nearby)\b", re.I)
ENTRY_LEVELS = {"student", "graduate", "entry", "junior", "beginner"}
KINDS = {
    "internship": ("intern", "internship", "trainee", "graduate programme", "graduate program"),
    "freelance": ("freelance", "contract", "contractor", "gig", "temporary"),
    "part-time": ("part-time", "part time"),
    "full-time": ("full-time", "full time", "permanent"),
}


def has_word(text: str, term: str) -> bool:
    """`term` appears in `text` as whole words (case-insensitive)."""
    return re.search(r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])", text.lower()) is not None


def search_terms(profile: dict[str, Any], query: str = "") -> list[str]:
    """What to look for, most important first: the request, then keywords, roles and skills."""
    raw = [WORKPLACE.sub(" ", query or "")]
    for key in ("keywords", "roles", "skills"):
        raw += [str(x) for x in profile.get(key) or []]
    out: list[str] = []
    for item in raw:
        term = re.sub(r"\s+", " ", item.lower()).strip(" ,.-")
        words = [w for w in term.split() if w not in STOPWORDS]
        term = " ".join(words)
        if term and term not in out:
            out.append(term)
    return out[:15]


def kinds_of(job: Job) -> set[str]:
    text = f"{job.job_type} {job.title}"
    return {kind for kind, words in KINDS.items() if any(has_word(text, w) for w in words)}


def wanted_kinds(profile: dict[str, Any], query: str = "") -> set[str]:
    """The kinds of work asked for. Naming one in the request overrides the profile."""
    for text in (query, " ".join(map(str, profile.get("job_types") or []))):
        found = {kind for kind, words in KINDS.items() if any(has_word(text, w) for w in words)}
        if found:
            return found
    return set()


def score(job: Job, terms: list[str], profile: dict[str, Any]) -> float:
    """How well a job fits the search words. 0 means it doesn't fit at all."""
    title, tags, body = job.title, " ".join(job.tags), job.description
    total = 0.0
    for rank, term in enumerate(terms):
        weight = 1.5 if rank < 3 else 1.0
        words = term.split()
        if has_word(title, term):
            total += 6 * weight
        elif all(has_word(title, w) for w in words):
            total += 4 * weight
        elif any(len(w) > 3 and has_word(title, w) for w in words):
            total += 1.5 * weight
        if has_word(tags, term):
            total += 2 * weight
        if has_word(body, term):
            total += weight
    if total == 0:
        return 0.0
    if str(profile.get("experience_level", "")).lower() in ENTRY_LEVELS:
        if re.search(r"\b(?:senior|lead|principal|staff|head of|director)\b", title, re.I):
            total *= 0.3
        if re.search(r"\b(?:intern|internship|junior|entry|graduate|trainee)\b", title, re.I):
            total *= 1.3
    return total


def filter_remote(jobs: list[Job], remote: bool | None) -> list[Job]:
    """True: only remote jobs. False: only jobs that aren't remote. None: all."""
    return jobs if remote is None else [j for j in jobs if j.remote == remote]


def prefer_kinds(jobs: list[Job], wanted: set[str], minimum: int = 3) -> list[Job]:
    """Jobs of the wanted kinds (or of unclear kind) first. If that leaves fewer than `minimum`,
    the others follow rather than showing nothing."""
    if not wanted:
        return jobs
    fits = [j for j in jobs if not kinds_of(j) or kinds_of(j) & wanted]
    exact = [j for j in fits if kinds_of(j) & wanted]
    if len(fits) >= minimum:
        return exact + [j for j in fits if j not in exact]
    return fits + [j for j in jobs if j not in fits]


def nearness(job: Job, city: str, country: str) -> int:
    """2: in their city. 1: in their country. 0: elsewhere or unknown."""
    where = job.location
    if city and has_word(where, city):
        return 2
    if country and has_word(where, country):
        return 1
    return 0


def rank(jobs: list[Job], terms: list[str], profile: dict[str, Any], query: str = "",
         remote: bool | None = None, near: tuple[str, str] | None = None) -> list[Job]:
    """Matching jobs, best first. `near=(city, country)` keeps only jobs there, closest first."""
    jobs = filter_remote(jobs, remote)
    closeness: dict[str, int] = {}
    if near and any(near):
        closeness = {j.id: nearness(j, *near) for j in jobs}
        jobs = [j for j in jobs if closeness[j.id]]
    scored = [(score(j, terms, profile) * (1 + closeness.get(j.id, 0)), j) for j in jobs]
    ordered = [j for s, j in sorted((p for p in scored if p[0] > 0), key=lambda p: -p[0])]
    return prefer_kinds(ordered, wanted_kinds(profile, query))
