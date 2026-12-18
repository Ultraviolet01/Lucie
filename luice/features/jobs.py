"""find, find more, daily, timezone, applied."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .. import texts
from ..jobs.model import Job
from ..jobs.search import format_pick, search
from ..profile import parse_place

if TYPE_CHECKING:
    from ..core import Luice, Turn

SHOWN_KEPT = 40      # job numbers remembered so "proposal 3" still works
SEEN_KEPT = 400      # ids not shown again by "find more"
PER_SEARCH = 5


def shown_job(session: dict, number: str) -> Job | None:
    data = (session.get("shown") or {}).get(str(number).strip())
    return Job.from_dict(data) if isinstance(data, dict) else None


def remember(app: "Luice", t: "Turn", picks) -> None:
    """Number the jobs shown, and keep them so later commands can refer to them."""
    session = app.store.session(t.key)
    shown, seen = dict(session.get("shown") or {}), list(session.get("seen") or [])
    counter = int(session.get("counter") or 0)
    for pick in picks:
        counter += 1
        shown[str(counter)] = pick.job.to_dict()
        seen.append(pick.job.id)
    for old in sorted(shown, key=int)[:-SHOWN_KEPT]:
        del shown[old]
    app.store.update_session(t.key, {"shown": shown, "seen": seen[-SEEN_KEPT:], "counter": counter})


async def find_jobs(app: "Luice", t: "Turn", query: str = "", *, more: bool = False) -> tuple[list[str], list]:
    """(messages, picks). Numbers continue from the person's last search."""
    profile = t.profile
    remote = True if re.search(r"\bremote\b", query, re.I) else (None if profile.get("remote_ok") else False)
    near = None if remote or profile.get("remote_ok") else parse_place(str(profile.get("location") or ""))
    seen = set((app.store.session(t.key).get("seen") or []))
    picks = await search(app.board, app.chat, profile, query, n=PER_SEARCH, remote=remote, near=near,
                         skip_ids=seen if more else None, max_age_days=app.settings.max_job_age_days)
    if not picks:
        return [texts.NO_MORE if more else texts.NO_JOBS], []
    start = int(app.store.session(t.key).get("counter") or 0)
    remember(app, t, picks)
    cards = [format_pick(start + i, p) for i, p in enumerate(picks, 1)]
    return cards + [texts.JOBS_FOOTER], picks


async def find(app: "Luice", t: "Turn", arg: str) -> list[str]:
    if app.board is None:
        return [texts.NO_BOARD]
    more = arg.lower() == "more"
    messages, _ = await find_jobs(app, t, "" if more else arg, more=more)
    return messages


def valid_zone(name: str) -> str | None:
    try:
        ZoneInfo(name.strip())
        return name.strip()
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return None


async def timezone(app: "Luice", t: "Turn", arg: str) -> list[str]:
    if not arg:
        return [texts.TZ_STATUS.format(zone=t.session.get("timezone") or app.settings.timezone)]
    if not (zone := valid_zone(arg)):
        return [texts.TZ_BAD]
    app.store.update_session(t.key, {"timezone": zone})
    return [texts.TZ_SET.format(zone=zone)]


async def daily(app: "Luice", t: "Turn", arg: str) -> list[str]:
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


async def applied(app: "Luice", t: "Turn", arg: str) -> list[str]:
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
    return ["\n".join(out)]
