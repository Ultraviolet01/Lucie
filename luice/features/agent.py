"""Free-form messages. The model answers, and may also act: search, write, practise, set daily updates.

It can only choose from a short list of actions, each run through the same code as the matching command,
so nothing it says can do more than the person could do by typing the command.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import TYPE_CHECKING, Any

from .. import texts
from ..chat import parse_json_object
from ..profile import brief
from ..rules import clean_dashes, remove_unknown_links
from ..writing import prompts
from . import account, jobs, practice, review, startups, talk, writing

if TYPE_CHECKING:
    from ..core import Lucie, Turn

HISTORY = 8


def last_jobs(session: dict) -> str:
    lines = []
    for number in (session.get("last_batch") or [])[-10:]:
        if job := jobs.shown_job(session, number):
            lines.append(f"{number}. {job.title[:60]} at {job.company[:40]}")
    return "\n".join(lines) or "(none yet)"


def number_of(args: dict) -> str:
    value = args.get("job_number")
    return str(value) if isinstance(value, (int, str)) and str(value).isdigit() else ""


async def run_action(app: "Lucie", t: "Turn", action: str, args: dict[str, Any]) -> list[str]:
    if action == "find_jobs":
        query = re.sub(r"\s+", " ", str(args.get("query") or "")).strip()[:100]
        mode = str(args.get("work_mode") or "").lower()
        if mode == "remote" and not re.search(r"\bremote\b", query, re.I):
            query = f"{query} remote".strip()
        elif mode in ("local", "onsite", "on-site") and not re.search(r"\b(?:local|on-?site)\b", query, re.I):
            query = f"{query} local".strip()
        return await jobs.find(app, t, query)
    if action == "show_profile":
        return await account.profile(app, t, "")
    if action == "write_proposal":
        if number_of(args):
            return await writing.proposal(app, t, number_of(args))
        return await writing.proposal(app, t, str(args.get("job_text") or "")[:3000])
    if action == "write_email":
        site = str(args.get("website") or "").strip()
        who = number_of(args) or str(args.get("company") or "").strip()[:80]
        return await writing.email(app, t, f"{who} {site}".strip())
    if action == "start_practice":
        return await practice.start(app, t, str(args.get("practice_type") or "interview"))
    if action == "find_startups":
        return await startups.startups(app, t, "")
    if action == "skills_gap":
        return await review.skills(app, t, "")
    if action == "cv_tips":
        return await review.cvtips(app, t, "")
    if action == "set_daily":
        return await jobs.daily(app, t, str(args.get("time") or ""))
    return []


async def act(app: "Lucie", t: "Turn") -> list[str]:
    asked = (t.session.get("asked") or {}).get("text") or "(none)"
    system = prompts.AGENT   # filled by replace: the JSON example in it contains braces
    for field, value in (("today", dt.date.fromtimestamp(t.now).isoformat()), ("profile", brief(t.profile)),
                         ("jobs", last_jobs(t.session)), ("asked", asked[:600])):
        system = system.replace("{" + field + "}", value)
    messages = [{"role": "system", "content": system}, *app.store.recent_messages(t.key, HISTORY),
                {"role": "user", "content": t.text[:1500]}]
    raw = await app.chat.complete(messages, temperature=0.5, max_tokens=700, json_mode=True)
    data = parse_json_object(raw)
    if not data:   # a model that ignored the format: its words are still the answer
        reply = remove_unknown_links(clean_dashes(raw), [], t.text).strip()
        return [reply or texts.CHAT_FALLBACK]
    if isinstance(data.get("remember"), dict) and data["remember"]:
        if talk.learn(app, t, data["remember"], t.text):
            t.profile = app.store.profile(t.key)
    reply = remove_unknown_links(clean_dashes(str(data.get("reply") or "")), [], t.text).strip()
    args = data.get("args") if isinstance(data.get("args"), dict) else {}
    out = [reply] if reply else []
    out += await run_action(app, t, str(data.get("action") or "none"), args)
    return out or [texts.CHAT_FALLBACK]
