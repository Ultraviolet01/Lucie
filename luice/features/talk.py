"""/update, and answering ordinary messages."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .. import texts
from ..profile import FIELDS, brief, find_portfolio, merge, remote_preference
from ..rules import clean_dashes, remove_unknown_links
from ..writing import prompts

if TYPE_CHECKING:
    from ..core import Lucie, Turn

HISTORY = 8
LABELS = {"background": "background", "skills": "skills", "experience_level": "experience level",
          "experience": "experience", "roles": "wanted roles", "job_types": "kinds of work", "goals": "goals",
          "location": "location", "remote_ok": "remote preference", "keywords": "search terms", "notes": "notes",
          "portfolio": "portfolio link"}


def said(place: str, text: str) -> bool:
    """True when every part of a place the model reports is really in what the person wrote."""
    parts = [p.strip().lower() for p in re.split(r"[,/]", place) if p.strip()]
    return bool(parts) and all(p in text.lower() for p in parts)


def learn(app: "Lucie", t: "Turn", data: dict, text: str) -> list[str]:
    """Save the facts a model found in what the person wrote. Returns the fields that changed.
    Where they live and whether they take remote work come from their own words, never from a guess,
    and a link is kept only if they wrote it."""
    facts = {k: v for k, v in data.items() if k in FIELDS and k != "portfolio"}
    if not (isinstance(facts.get("location"), str) and said(facts["location"], text)):
        facts.pop("location", None)
    stated = remote_preference(text)
    if stated is None:
        facts.pop("remote_ok", None)
    else:
        facts["remote_ok"] = stated
    new = merge(t.profile, facts)
    if link := find_portfolio(text):
        new = merge(new, {"portfolio": link}, allow_links=True)
    changed = [k for k in new if new[k] != t.profile.get(k)]
    if changed:
        app.store.update_profile(t.key, {k: new[k] for k in changed})
        app.store.update_session(t.key, {"profile_text": None})
    return changed


async def update(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    if not arg.strip():
        return [texts.UPDATE_ASK]
    text = arg.strip()[:1500]
    data = await app.chat.complete_json([{"role": "system", "content": prompts.UPDATE},
                                         {"role": "user", "content": text}], temperature=0.1, max_tokens=500)
    changed = learn(app, t, data, text)
    if not changed:
        return [texts.UPDATE_NOTHING]
    return [texts.UPDATE_LIST.format(fields=", ".join(LABELS.get(k, k) for k in changed)) + " " + texts.UPDATE_DONE]


async def talk(app: "Lucie", t: "Turn") -> list[str]:
    """A message that is not a command: answer it as a career coach who knows the person."""
    history = [m for m in app.store.recent_messages(t.key, HISTORY)]
    messages = [{"role": "system", "content": prompts.CHAT.format(profile=brief(t.profile))}, *history,
                {"role": "user", "content": t.text[:1500]}]
    reply = await app.chat.complete(messages, temperature=0.6, max_tokens=400)
    reply = remove_unknown_links(clean_dashes(reply), [], t.text).strip()
    return [reply or texts.CHAT_FALLBACK]
