"""A CV sent as a file: read once, folded into the profile, never kept."""
from __future__ import annotations

from typing import TYPE_CHECKING

from .. import texts
from ..chat import ChatError
from ..profile import find_portfolio, merge
from ..writing import prompts
from . import onboarding, review, talk

if TYPE_CHECKING:
    from ..core import Lucie, Turn


async def refresh(app: "Lucie", t: "Turn", text: str) -> list[str]:
    """New facts from a CV, added to a profile that already exists. Name and place stay as the person gave them."""
    data = await app.chat.complete_json([{"role": "system", "content": prompts.EXTRACT},
                                         {"role": "user", "content": f"name: {t.profile.get('name', '')}\nintro: {text}"}],
                                        temperature=0.1, max_tokens=600)
    facts = {k: v for k, v in data.items() if k not in ("name", "location", "remote_ok")}
    new = merge(t.profile, facts)
    if link := find_portfolio(text):
        if not t.profile.get("portfolio"):
            new = merge(new, {"portfolio": link}, allow_links=True)
    changed = [k for k in new if new[k] != t.profile.get(k)]
    if not changed:
        return [texts.CV_NOTHING, *await review.after_cv(app, t, text)]
    app.store.update_profile(t.key, {k: new[k] for k in changed})
    app.store.update_session(t.key, {"profile_text": None})
    t.profile = app.store.profile(t.key)
    return [texts.CV_UPDATED.format(fields=", ".join(talk.LABELS.get(k, k) for k in changed)),
            *await review.after_cv(app, t, text)]


async def receive(app: "Lucie", t: "Turn", text: str) -> list[str]:
    mode = t.session.get("mode", "new")
    if mode == "new":
        return onboarding.start(app, t)
    if mode == "onboarding":
        return await onboarding.take_cv(app, t, text)
    if mode == "practice":
        return [texts.CV_BUSY]
    return await refresh(app, t, text)
