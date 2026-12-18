"""First meeting: name, a free introduction (or a CV), and where the person is."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from .. import commands, texts
from ..chat import ChatError
from ..profile import find_portfolio, merge, parse_place, remote_preference
from ..writing import prompts

if TYPE_CHECKING:
    from ..core import Lucie, Turn

STEPS = ("name", "intro", "place")


def good_name(text: str) -> bool:
    """A real name: not a command, a link or a long message."""
    t = text.strip()
    return bool(t) and len(t) <= 60 and len(t.split()) <= 5 and "http" not in t.lower() \
        and not t.startswith("/") and commands.button_text(t) is None and any(c.isalpha() for c in t)


def question(step: str, name: str = "") -> str:
    return {"name": texts.ASK_NAME, "intro": texts.ASK_INTRO.format(name=name or "there"), "place": texts.ASK_PLACE}[step]


def start(app: "Lucie", t: "Turn") -> list[str]:
    app.store.update_session(t.key, {"mode": "onboarding", "step": 0, "answers": {}})
    return [texts.WELCOME, question("name")]


def resume(app: "Lucie", t: "Turn") -> list[str]:
    """/start in the middle of setting up: carry on from the next unanswered question."""
    answers = t.session.get("answers") or {}
    if not good_name(answers.get("name", "")):
        return start(app, t)
    step = STEPS[min(int(t.session.get("step", 1)), len(STEPS) - 1)]
    first = re.sub(r"^(?:Nice to meet you, [^!]*! |Last question: )", "", question(step, answers["name"]))
    return [f"Hi {answers['name']}, welcome back! Let's pick up where we left off.\n\n{first[0].upper()}{first[1:]}"]


async def answer(app: "Lucie", t: "Turn") -> list[str]:
    session, answers = t.session, dict(t.session.get("answers") or {})
    step = min(int(session.get("step", 0)), len(STEPS) - 1)
    name = answers.get("name", "")
    if t.text.startswith("/") or commands.button_text(t.text):
        return [texts.FINISH_SETUP + "\n\n" + question(STEPS[step], name)]
    if STEPS[step] == "name":
        if not good_name(t.text):
            return [texts.ASK_NAME_AGAIN]
        answers["name"] = t.text.split("\n")[0][:60].strip()
    elif STEPS[step] == "intro":
        words = re.sub(r"https?://\S+", " ", t.text).split()
        if re.search(r"https?://", t.text) and len(words) < 6:
            return [texts.LINK_ONLY]
        if len(words) < 6 and not session.get("asked_more"):
            app.store.update_session(t.key, {"asked_more": True})
            return [texts.ASK_MORE.format(name=name)]
        answers["intro"] = t.text
    else:
        answers["place"] = t.text
    if step + 1 < len(STEPS):
        app.store.update_session(t.key, {"step": step + 1, "answers": answers})
        return [question(STEPS[step + 1], answers.get("name", ""))]
    return await finish(app, t, answers)


async def extract(app: "Lucie", answers: dict[str, str]) -> dict[str, Any]:
    """Structured facts from the introduction. Location and remote preference come from what the person
    typed, never from the model."""
    intro = answers.get("intro", "")
    from_cv = bool(answers.get("from_cv"))
    facts: dict[str, Any] = {"name": answers.get("name", "")}
    if not from_cv:  # a CV's first lines are a header, not a background
        facts["background"] = intro[:300]
    try:
        data = await app.chat.complete_json([
            {"role": "system", "content": prompts.EXTRACT},
            {"role": "user", "content": "\n".join(f"{k}: {v}" for k, v in answers.items() if k != "from_cv")}],
            temperature=0.1, max_tokens=600)
        facts.update({k: v for k, v in data.items() if k != "name"})
    except ChatError:
        if not from_cv:
            facts["skills"] = [p.strip(" .") for p in re.split(r",|;|\band\b|\n", intro) if p.strip(" .")][:10]
    city, country = parse_place(answers.get("place", ""))
    facts["location"] = ", ".join(x for x in (city, country) if x)
    if (remote := remote_preference(answers.get("place", ""))) is not None:
        facts["remote_ok"] = remote
    return facts


async def finish(app: "Lucie", t: "Turn", answers: dict[str, str]) -> list[str]:
    facts = await extract(app, answers)
    profile = merge({}, facts)
    if link := find_portfolio(answers.get("intro", "")):
        profile = merge(profile, {"portfolio": link}, allow_links=True)  # a link they wrote, not one the model made
    app.store.update_profile(t.key, profile)
    app.store.update_session(t.key, {"mode": "ready", "step": None, "answers": None, "asked_more": None})
    text = await app.writer.profile_text(profile)
    app.store.update_session(t.key, {"profile_text": text})
    return [texts.PROFILE_READY, text, texts.NEXT_STEPS]


async def take_cv(app: "Lucie", t: "Turn", text: str) -> list[str]:
    """A CV sent during setup answers the introduction question."""
    answers = dict(t.session.get("answers") or {})
    step = int(t.session.get("step", 0))
    if STEPS[min(step, 2)] == "name" or not answers.get("name"):
        return ["Thanks! First, what's your name? Then send your CV again."]
    if STEPS[min(step, 2)] == "place":
        return [texts.ASK_PLACE]
    answers.update(intro=text[:6000], from_cv=True)
    app.store.update_session(t.key, {"step": 2, "answers": answers})
    from . import review
    return [texts.CV_READ, *await review.after_cv(app, t, text), question("place", answers["name"])]
