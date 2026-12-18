"""Check-ins: Luice asks, once a day at most, whether you applied to the jobs it sent or sent the proposal it wrote.

What is waiting is kept in the session:
  followups.jobs    the last list of jobs shown ("Did you apply to any of these?")
  followups.action  the last proposal or email written ("How did it go?")
  asked             the question last put to the person, so their answer can be understood
"""
from __future__ import annotations

import datetime as dt
import re
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .. import texts

if TYPE_CHECKING:
    from ..core import Luice, Turn

JOBS_AFTER = 20 * 3600       # ask about jobs the next day, not minutes later
ACTION_AFTER = 24 * 3600
DAY_START, DAY_END = 9, 21   # a stand-alone check-in is never sent at night
QUIET_AFTER_CHAT = 2 * 3600  # nor right after they were chatting
NEAR_DIGEST = 60             # minutes either side of the daily update, which asks instead
ANSWER_WINDOW = 48 * 3600
MAX_WORDS = 6

NO = re.compile(r"^(?:none|no|nope|nah|not yet|not really|not today|haven'?t|i haven'?t|later|nothing)\b[\s.!]*", re.I)
YES = re.compile(r"^(?:sent|yes|yep|yeah|done|i sent it|sent it|i did|applied|i applied)\b[\s.!]*", re.I)


def zone(app: "Luice", session: dict) -> ZoneInfo:
    for name in (str(session.get("timezone") or ""), app.settings.timezone, "UTC"):
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            continue
    raise RuntimeError("no time zone")  # pragma: no cover


# -- noting what to ask about later -------------------------------------------------------------
def note_jobs(app: "Luice", key: str, listing: list[dict[str, Any]]) -> None:
    now = app.clock()
    app.store.update_session(key, {"followups": {**(app.store.session(key).get("followups") or {}),
                                                 "jobs": {"at": now, "list": listing}}})


def note_action(app: "Luice", key: str, what: str, label: str, job_id: str = "") -> None:
    now = app.clock()
    app.store.update_session(key, {"followups": {**(app.store.session(key).get("followups") or {}),
                                                 "action": {"at": now, "what": what, "label": label, "id": job_id}}})


def clear(app: "Luice", key: str, *parts: str) -> None:
    followups = dict(app.store.session(key).get("followups") or {})
    for part in parts:
        followups.pop(part, None)
    app.store.update_session(key, {"followups": followups or None, "asked": None})


# -- deciding what to ask -------------------------------------------------------------------------
def due_parts(session: dict, now: float) -> dict[str, dict]:
    followups = session.get("followups") or {}
    out = {}
    if (j := followups.get("jobs")) and j.get("list") and now - j.get("at", 0) >= JOBS_AFTER:
        out["jobs"] = j
    if (a := followups.get("action")) and now - a.get("at", 0) >= ACTION_AFTER:
        out["action"] = a
    return out


def question_text(parts: dict[str, dict], name: str, standalone: bool) -> str:
    lines = []
    if action := parts.get("action"):
        lines.append(f"How did it go with your {action['what']} {action['label']}? "
                     "Reply \"sent\" if you sent it, or \"not yet\".")
    if jobs := parts.get("jobs"):
        listing = "\n".join(f"{j['n']}. {j['title']} at {j['company']}" for j in jobs["list"])
        lines.append(f"Did you apply to any of the jobs I sent you?\n{listing}\n"
                     "Reply \"applied 1\" (or \"applied 1 3\"), or \"none\".")
    text = "\n\n".join(lines)
    return (f"Hi {name}, quick check-in.\n\n" + text) if standalone and name else text


def prepare(app: "Luice", key: str, now: float, *, in_digest: bool = False) -> tuple[str, dict] | None:
    """(question, what it asked about) if one is due now, else None. Does not change anything."""
    session = app.store.session(key)
    if session.get("mode") != "ready":
        return None
    local = dt.datetime.fromtimestamp(now, zone(app, session))
    today = local.date().isoformat()
    if session.get("last_checkin_date") == today:
        return None
    parts = due_parts(session, now)
    daily = session.get("daily")
    if not in_digest:
        if not DAY_START <= local.hour < DAY_END:
            return None
        if now - float(session.get("last_inbound_at") or 0) < QUIET_AFTER_CHAT:
            return None
        if daily:
            if session.get("daily_sent") != today:
                parts.pop("jobs", None)               # today's update will ask
            if _near_digest(daily, local):
                return None
    if not parts:
        return None
    name = str(app.store.profile(key).get("name") or "").split(" ")[0]
    return question_text(parts, name, standalone=not in_digest), parts


def _near_digest(daily: str, local: dt.datetime) -> bool:
    m = re.fullmatch(r"(\d{2}):(\d{2})", daily or "")
    if not m:
        return False
    return abs(local.hour * 60 + local.minute - (int(m.group(1)) * 60 + int(m.group(2)))) <= NEAR_DIGEST


def confirm(app: "Luice", key: str, now: float, text: str, parts: dict[str, dict]) -> None:
    """Record that the question went out, so it is not repeated today and the answer can be understood."""
    session = app.store.session(key)
    today = dt.datetime.fromtimestamp(now, zone(app, session)).date().isoformat()
    app.store.update_session(key, {"last_checkin_date": today,
                                   "asked": {"at": now, "text": text, "parts": sorted(parts),
                                             "action_id": (parts.get("action") or {}).get("id", "")}})


# -- understanding the answer -----------------------------------------------------------------
def answer(app: "Luice", t: "Turn") -> list[str] | None:
    """A short reply to a check-in question ("none", "sent"). None when the message is something else."""
    asked = t.session.get("asked")
    if not asked or t.now - asked.get("at", 0) > ANSWER_WINDOW or len(t.text.split()) > MAX_WORDS:
        return None
    parts = set(asked.get("parts") or [])
    if YES.match(t.text) and "action" in parts:
        done = list(t.session.get("applied") or [])
        job = (t.session.get("shown") or {})
        found = next((j for j in job.values() if j.get("id") == asked.get("action_id")), None)
        if found and all(d.get("id") != found["id"] for d in done):
            done.append({"id": found["id"], "title": found["title"], "company": found["company"], "url": found["url"]})
            app.store.update_session(t.key, {"applied": done[-100:]})
        clear(app, t.key, "action")
        return [texts.CHECKIN_SENT]
    if NO.match(t.text):
        clear(app, t.key, *(["jobs"] if "jobs" in parts else []), *(["action"] if "action" in parts else []))
        return [texts.CHECKIN_NO]
    return None
