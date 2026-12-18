"""find, find more, daily, timezone, applied."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .. import texts
from ..jobs.model import Job, job_key
from ..jobs.search import Pick, format_pick, search
from ..profile import parse_place
from . import checkins

if TYPE_CHECKING:
    from ..core import Lucie, Turn

SHOWN_KEPT = 40      # job numbers remembered so "proposal 3" still works
SEEN_KEPT = 800      # ids not shown again by "find more"
PER_SEARCH = 5
MAX_PER_SEARCH = 10


def shown_job(session: dict, number: str) -> Job | None:
    data = (session.get("shown") or {}).get(str(number).strip())
    return Job.from_dict(data) if isinstance(data, dict) else None


def remember(app: "Lucie", t: "Turn", picks, query: str = "", *, check_in: bool = True) -> None:
    """Number the jobs shown, and keep them so later commands can refer to them."""
    session = app.store.session(t.key)
    shown, seen = dict(session.get("shown") or {}), list(session.get("seen") or [])
    counter = int(session.get("counter") or 0)
    batch: list[int] = []
    for pick in picks:
        counter += 1
        shown[str(counter)] = {**pick.job.to_dict(), "why": pick.why}
        seen += [pick.job.id, job_key(pick.job)]
        batch.append(counter)
    for old in sorted((k for k in shown if k.isdigit()), key=int)[:-SHOWN_KEPT]:   # startups ("s1") are kept apart
        del shown[old]
    app.store.update_session(t.key, {"shown": shown, "seen": seen[-SEEN_KEPT:], "counter": counter,
                                     "last_batch": batch, "last_query": query, "last_kind": "jobs"})
    if check_in:
        checkins.note_jobs(app, t.key, [{"n": n, "id": shown[str(n)]["id"], "title": shown[str(n)]["title"][:60],
                                     "company": shown[str(n)]["company"]} for n in batch])


async def find_jobs(app: "Lucie", t: "Turn", query: str = "", *, more: bool = False,
                    n: int = PER_SEARCH) -> tuple[list[str], list]:
    """(messages, picks). Numbers continue from the person's last search."""
    profile = t.profile
    local = re.search(r"\b(?:local|on-?site)\b", query, re.I) is not None
    if local:
        query = re.sub(r"\b(?:local|on-?site)\b", " ", query, flags=re.I).strip()
    remote = True if re.search(r"\bremote\b", query, re.I) else (False if local or not profile.get("remote_ok") else None)
    near = parse_place(str(profile.get("location") or "")) if (local or not (remote or profile.get("remote_ok"))) else None
    if near is not None and not any(near):
        # The search needs a place and they never gave one: ask, then carry on with the same search.
        app.store.update_session(t.key, {"mode": "awaiting_place",
                                         "pending": {"query": query + (" local" if local else ""), "n": n, "more": more}})
        return [texts.PLACE_ASK], []
    seen = set((app.store.session(t.key).get("seen") or []))
    picks = await search(app.board, app.chat, profile, query, n=n, remote=remote, near=near,
                         skip_ids=seen, max_age_days=app.settings.max_job_age_days)
    if not picks:
        return [texts.NO_MORE if (more or seen) else texts.NO_JOBS], []
    start = int(app.store.session(t.key).get("counter") or 0)
    remember(app, t, picks, query)
    cards = [format_pick(start + i, p) for i, p in enumerate(picks, 1)]
    return ["\n\n".join(cards + [texts.JOBS_FOOTER])], picks


def not_applied_note(session: dict) -> str:
    """The jobs from the last search that the person has not marked as applied."""
    done = {j.get("id") for j in session.get("applied") or []}
    lines = []
    for number in session.get("last_batch") or []:
        job = shown_job(session, number)
        if job and job.id not in done:
            lines.append(f"{number}. {job.title[:60]} at {job.company}")
    if not lines:
        return ""
    return (texts.UNAPPLIED_HEAD + "\n" + "\n".join(lines[:PER_SEARCH]) + "\n" + texts.UNAPPLIED_TAIL)


def parse_find(arg: str) -> tuple[int, str]:
    """"10 data jobs" -> (10, "data jobs"). The count is between 1 and 10."""
    m = re.match(r"(\d{1,2})\b\s*(?:jobs?\b)?\s*(.*)", arg.strip(), re.I)
    if not m:
        return PER_SEARCH, arg.strip()
    return max(1, min(int(m.group(1)), MAX_PER_SEARCH)), m.group(2).strip()


async def find(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    if app.board is None:
        return [texts.NO_BOARD]
    more = arg.lower() == "more"
    if more and t.session.get("last_kind") == "startups":   # "more" continues the list they just saw
        from .startups import startups
        return await startups(app, t, "more")
    note = "" if more else not_applied_note(t.session)   # worked out before this search replaces the last list
    n, query = (PER_SEARCH, t.session.get("last_query") or "") if more else parse_find(arg)
    messages, picks = await find_jobs(app, t, query, more=more, n=n)
    return ([note] if note and picks else []) + messages


async def last(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    """Show the jobs from the last search again."""
    cards = []
    for number in t.session.get("last_batch") or []:
        if job := shown_job(t.session, number):
            why = (t.session.get("shown") or {}).get(str(number), {}).get("why", "")
            cards.append(format_pick(int(number), Pick(job, why)))
    return cards + [texts.JOBS_FOOTER] if cards else [texts.NO_LAST]


def valid_zone(name: str) -> str | None:
    try:
        ZoneInfo(name.strip())
        return name.strip()
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return None


async def timezone(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    if not arg:
        return [texts.TZ_STATUS.format(zone=t.session.get("timezone") or app.settings.timezone)]
    if not (zone := valid_zone(arg)):
        return [texts.TZ_BAD]
    app.store.update_session(t.key, {"timezone": zone})
    return [texts.TZ_SET.format(zone=zone)]


async def daily(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    word = arg.strip().lower()
    if word in ("off", "stop", "no", "cancel"):
        app.store.update_session(t.key, {"daily": None})
        return [texts.DAILY_OFF]
    if not word:
        current = t.session.get("daily")
        return [texts.DAILY_STATUS.format(state=f"on at {current}" if current else "off")]
    m = re.fullmatch(r"(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", word)
    if not m:
        return [texts.DAILY_BAD]
    hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ampm:
        if not 1 <= hour <= 12:
            return [texts.DAILY_BAD]
        hour = hour % 12 + (12 if ampm == "pm" else 0)
    if hour > 23 or minute > 59:
        return [texts.DAILY_BAD]
    at = f"{hour:02d}:{minute:02d}"
    app.store.update_session(t.key, {"daily": at})
    return [texts.DAILY_ON.format(time=at, zone=t.session.get("timezone") or app.settings.timezone)]


async def applied(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    session = app.store.session(t.key)
    done = list(session.get("applied") or [])
    numbers = re.findall(r"\d+", arg)
    if not numbers:
        if not arg and not done:
            return [texts.APPLIED_EMPTY]
        if not done:
            return [texts.APPLIED_NONE]
        lines = [texts.APPLIED_HEAD] + [f"- {j['title'][:80]} at {j['company']}" for j in done[-20:]]
        return ["\n".join(lines)]
    out = []
    for n in dict.fromkeys(numbers):
        job = shown_job(session, n)
        if not job:
            out.append(texts.APPLIED_UNKNOWN.format(n=n))
            continue
        if all(j.get("id") != job.id for j in done):
            done.append({"id": job.id, "title": job.title, "company": job.company, "url": job.url})
        out.append(texts.APPLIED_OK.format(title=job.title[:80], company=job.company))
    app.store.update_session(t.key, {"applied": done[-100:]})
    if any(texts.APPLIED_OK.split("{")[0] in line for line in out):
        checkins.clear(app, t.key, "jobs")
    return ["\n".join(out)]


async def place_answer(app: "Lucie", t: "Turn") -> list[str]:
    """Their answer to "where are you?": save it and run the search that was waiting."""
    pending = dict(t.session.get("pending") or {})
    city, country = parse_place(t.text)
    if len(t.text) > 60 or len(t.text.split()) > 6 or re.search(r"https?://|\d", t.text) or not (city or country):
        return [texts.PLACE_BAD]
    place = ", ".join(x for x in (city, country) if x)
    app.store.update_profile(t.key, {"location": place})
    app.store.update_session(t.key, {"mode": "ready", "pending": None})
    t.profile = app.store.profile(t.key)
    messages, _ = await find_jobs(app, t, str(pending.get("query") or ""), more=bool(pending.get("more")),
                                  n=int(pending.get("n") or PER_SEARCH))
    return [texts.PLACE_SAVED.format(place=place)] + messages
