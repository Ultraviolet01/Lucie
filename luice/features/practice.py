"""Practice conversations: Lucie plays the other side and gives feedback after each answer."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .. import texts
from ..chat import ChatError
from ..profile import brief
from ..rules import clean_dashes, remove_unknown_links
from ..writing import prompts

if TYPE_CHECKING:
    from ..core import Lucie, Turn

ROUNDS = 6
KEPT_TURNS = 12
ANSWER_LIMIT = 1500

WORDS = {"interview": "interview", "interviews": "interview", "job": "interview", "client": "client",
         "clients": "client", "freelance": "client", "salary": "salary", "pay": "salary", "negotiation": "salary",
         "negotiate": "salary", "networking": "networking", "network": "networking", "intro": "networking"}


def kind_of(arg: str) -> str | None:
    for word in re.findall(r"[a-z]+", arg.lower()):
        if word in WORDS:
            return WORDS[word]
    return None


SCORE = re.compile(r"\bscore\s*:\s*(?:10|[0-9])\s*/\s*10\b", re.I)


def clean(text: str) -> str:
    return remove_unknown_links(clean_dashes(text), [], "").strip()


def transcript(turns: list[dict]) -> str:
    return "\n".join(f"Lucie: {x['q']}\nPerson: {x['a']}" for x in turns if x.get("a"))


async def ask(app: "Lucie", t: "Turn", state: dict, answer: str | None) -> str:
    n = len(state["turns"]) + (0 if answer is None else 1)
    system = (prompts.PRACTICE if answer is not None else prompts.PRACTICE_OPEN).format(
        role=prompts.PRACTICE_KINDS[state["kind"]], n=max(n, 1), total=ROUNDS)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": f"PERSON:\n{brief(t.profile)}"}]
    for turn in state["turns"][-KEPT_TURNS:]:
        messages += [{"role": "assistant", "content": turn["q"]}]
        if turn.get("a"):
            messages += [{"role": "user", "content": turn["a"]}]
    if answer is not None:
        messages.append({"role": "user", "content": answer})
    return clean(await app.chat.complete(messages, temperature=0.7, max_tokens=350))


async def start(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    kind = kind_of(arg)
    if not kind:
        return [texts.PRACTICE_KINDS_HELP]
    state = {"kind": kind, "turns": []}
    question = await ask(app, t, state, None)
    state["turns"].append({"q": question, "a": ""})
    app.store.update_session(t.key, {"mode": "practice", "practice": state})
    return [texts.PRACTICE_START.format(kind=kind) + question]


async def finish(app: "Lucie", t: "Turn") -> list[str]:
    state = t.session.get("practice") or {"turns": []}
    app.store.update_session(t.key, {"mode": "ready", "practice": None})
    done = transcript(state["turns"])
    if not done:
        return [texts.PRACTICE_NOTHING]
    messages = [{"role": "system", "content": prompts.PRACTICE_SUMMARY},
                {"role": "user", "content": f"PERSON:\n{brief(t.profile)}\n\nTRANSCRIPT:\n{done}"}]
    summary = await app.chat.complete(messages, temperature=0.4, max_tokens=450)
    if not SCORE.search(summary):
        # The score is part of the layout. Ask once more; if that fails too, send the wrap-up as it is rather than
        # make up a number.
        try:
            again = await app.chat.complete(
                messages + [{"role": "assistant", "content": summary},
                            {"role": "user", "content": 'Add the first line "Score: N/10" (a whole number) and give the '
                                                        "whole wrap-up again in the same layout."}],
                temperature=0.2, max_tokens=450)
            if SCORE.search(again):
                summary = again
        except ChatError:
            pass
    return [clean(summary), texts.PRACTICE_ENDED]


async def reply(app: "Lucie", t: "Turn", name: str) -> list[str]:
    """A message while practising: `end` finishes, other commands wait, anything else is an answer."""
    if name == "end":
        return await finish(app, t)
    if name and t.text.startswith("/"):  # a short answer like "find a way" is an answer, not a command
        return [texts.PRACTICE_BUSY]
    state = t.session.get("practice")
    if not state or not state.get("turns"):
        return await finish(app, t)
    state["turns"][-1]["a"] = t.text[:ANSWER_LIMIT]
    if len(state["turns"]) >= ROUNDS:
        app.store.update_session(t.key, {"practice": state})
        t.session["practice"] = state
        return await finish(app, t)
    question = await ask(app, t, state, t.text[:ANSWER_LIMIT])
    state["turns"].append({"q": question, "a": ""})
    app.store.update_session(t.key, {"practice": state})
    return [question]


async def end(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    """`end` outside a practice session."""
    return [texts.PRACTICE_ENDED]
