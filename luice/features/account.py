"""Help, privacy, the profile, and deleting everything."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .. import texts

if TYPE_CHECKING:
    from ..core import Luice, Turn


def providers(app: "Luice") -> str:
    hosts = []
    for p in app.settings.providers:
        host = re.sub(r"^https?://([^/]+).*$", r"\1", p.base_url)
        if host not in hosts:
            hosts.append(host)
    if not hosts:
        return "your configured AI service"
    return hosts[0] if len(hosts) == 1 else ", ".join(hosts[:-1]) + " and " + hosts[-1]


async def help_(app: "Luice", t: "Turn", arg: str) -> list[str]:
    return [texts.MENU]


async def privacy(app: "Luice", t: "Turn", arg: str) -> list[str]:
    return [texts.PRIVACY.format(providers=providers(app), days=app.settings.message_retention_days)]


async def reset(app: "Luice", t: "Turn", arg: str) -> list[str]:
    if arg.lower() == "confirm":
        app.store.delete_user(t.key)
        return [texts.RESET_DONE]
    return [texts.RESET_ASK.format(word="forget me" if t.text.lower().startswith(("forget", "/forget")) else "reset")]


async def profile(app: "Luice", t: "Turn", arg: str) -> list[str]:
    stored = t.session.get("profile_text")
    if stored and arg.lower() not in ("redo", "new", "regenerate", "refresh"):
        return [stored + "\n\n(Send \"profile redo\" for a fresh version, or \"/update ...\" to add something.)"]
    text = await app.writer.profile_text(t.profile)
    app.store.update_session(t.key, {"profile_text": text})
    return [text]
