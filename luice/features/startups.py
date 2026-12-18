"""startups: companies that announced bootstrapping, pre-seed or seed funding in the last few days, picked for the person.

The announcements come from news feeds, so each one links to the article. Being funded does not mean a company is
hiring: Lucie says so, and offers a cold email ("email 3"), which is how you reach a startup that has no job post.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .. import texts
from ..jobs.funding import WINDOW_DAYS, within
from ..jobs.matching import has_word, search_terms
from ..jobs.model import Job, dedupe
from ..jobs.search import STARTUP_PROMPT, Pick, choose

if TYPE_CHECKING:
    from ..core import Lucie, Turn

PER_SEARCH = 5
MAX_ALL = 8
SEEN_KEPT = 200


def fit(job: Job, terms: list[str]) -> int:
    """How many of the person's skills and roles the announcement mentions."""
    text = f"{job.company} {job.description}"
    return sum(1 for term in terms if has_word(text, term))


def format_startup(number: str, pick: Pick) -> str:
    j = pick.job
    about = re.split(r"(?<=[.!?])\s", j.description.strip())[0] if j.description else ""
    if len(about) > 170:
        about = about[:170].rsplit(" ", 1)[0] + "..."
    lines = [f"**Startup {number}: {j.company} ({j.title})**"]   # number is "S1", "S2", ...
    if about:
        lines.append(f"   {about}")
    lines.append(f"   Announced {j.posted} · {j.source}")
    if pick.why:
        lines.append(f"   Why you: {pick.why}")
    lines.append(f"   Read: {j.url}")
    return "\n".join(lines)


async def startups(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    if app.funding is None:
        return [texts.NO_FUNDING]
    word = arg.strip().lower()
    show_all, more = word == "all", word == "more"
    found = [j for j in await app.funding.all_jobs() if within(j, WINDOW_DAYS, _today(app))]
    found = dedupe(sorted(found, key=lambda j: j.posted, reverse=True))
    if not found:
        return [texts.NO_STARTUPS.format(days=WINDOW_DAYS)]
    seen = set(t.session.get("seen_startups") or [])
    if more:
        found = [j for j in found if j.id not in seen]
        if not found:
            return [texts.NO_MORE_STARTUPS]
    terms = search_terms(t.profile)
    if show_all:
        picks = [Pick(j) for j in found[:MAX_ALL]]
    else:
        ranked = sorted(found, key=lambda j: -fit(j, terms))   # stable: newest first among equals
        picks = await choose(app.chat, t.profile, ranked, PER_SEARCH, "", STARTUP_PROMPT)
        if not picks:
            return [texts.NO_STARTUP_FIT.format(n=len(found), days=WINDOW_DAYS)]
    remember(app, t, picks)
    cards = [format_startup(f"S{i}", p) for i, p in enumerate(picks, 1)]
    head = texts.STARTUPS_HEAD.format(days=WINDOW_DAYS) if not show_all else texts.STARTUPS_HEAD_ALL.format(days=WINDOW_DAYS)
    return ["\n\n".join([head] + cards + [texts.STARTUPS_FOOTER])]


def remember(app: "Lucie", t: "Turn", picks: list[Pick]) -> None:
    """Startups are numbered S1, S2 ... on every search, apart from the job numbers, so job numbers keep their meaning
    ("email s1" and "proposal s1" work like "email 1")."""
    session = app.store.session(t.key)
    shown = {k: v for k, v in (session.get("shown") or {}).items() if not k.startswith("s")}
    for i, pick in enumerate(picks, 1):
        shown[f"s{i}"] = {**pick.job.to_dict(), "why": pick.why}
    seen = list(session.get("seen_startups") or []) + [p.job.id for p in picks]
    app.store.update_session(t.key, {"shown": shown, "seen_startups": seen[-SEEN_KEPT:], "last_kind": "startups"})


def _today(app: "Lucie"):
    import datetime as dt
    return dt.date.fromtimestamp(app.clock())
