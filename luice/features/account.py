"""Help, privacy, the profile, and deleting everything."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .. import texts

if TYPE_CHECKING:
    from ..core import Lucie, Turn


def providers(app: "Lucie") -> str:
    """The names of the AI services, as plain words. Never web addresses: Telegram turns those into links."""
    names = []
    for p in app.settings.providers:
        name = re.sub(r"[^A-Za-z0-9 _-]", "", p.name).strip().replace("_", " ").title()
        if name and name not in names:
            names.append(name)
    if not names:
        return "your configured AI service"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


async def help_(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    return [texts.MENU]


async def privacy(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    return [texts.PRIVACY.format(providers=providers(app), days=app.settings.message_retention_days)]


async def reset(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    if arg.lower() == "confirm":
        app.store.delete_user(t.key)
        return [texts.RESET_DONE]
    return [texts.RESET_ASK.format(word="forget me" if t.text.lower().startswith(("forget", "/forget")) else "reset")]


async def profile(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    stored = t.session.get("profile_text")
    if stored and arg.lower() not in ("redo", "new", "regenerate", "refresh"):
        return [stored + "\n\n(Send \"profile redo\" for a fresh version, or \"/update ...\" to add something.)"]
    text = await app.writer.profile_text(t.profile)
    app.store.update_session(t.key, {"profile_text": text})
    return [text]
