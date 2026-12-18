"""Documents Luice writes for a person: their profile text and proposals.

The model drafts; code then enforces the rules (no dashes, no invented links, forbidden words,
portfolio included), so a model slip never reaches the person.
"""
from __future__ import annotations

import re
from typing import Any

from ..chat import ChatClient
from ..profile import brief
from ..rules import enforce, forbidden_pattern
from . import prompts


class Writer:
    def __init__(self, chat: ChatClient, forbidden_words: list[str] | None = None):
        self.chat = chat
        self.words = [w.strip() for w in forbidden_words or [] if w.strip()]
        self.forbidden = forbidden_pattern(self.words)

    def _extra_rule(self) -> str:
        extra = (f"\n- Never write any of these words, even inside a name (describe it instead): {', '.join(self.words)}"
                 if self.words else "")
        return extra

    async def draft(self, system: str, content: str, *, allowed_links: list[str], portfolio: str | None,
                    known_text: str = "") -> str:
        """Ask for text, retry once if a forbidden word slipped in, then enforce every rule in code."""
        system = system.replace("{extra}", self._extra_rule())  # the rules text ends with this placeholder
        messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
        text = await self.chat.complete(messages, temperature=0.6, max_tokens=800)
        if self.forbidden and self.forbidden.search(text):
            text = await self.chat.complete(messages + [
                {"role": "assistant", "content": text},
                {"role": "user", "content": "Rewrite it without those words anywhere. Keep the rest."}],
                temperature=0.4, max_tokens=800)
        return enforce(text, allowed_links=allowed_links, known_text=known_text, portfolio=portfolio,
                       forbidden=self.forbidden)

    async def profile_text(self, profile: dict[str, Any]) -> str:
        return await self.chat.complete([{"role": "system", "content": prompts.PROFILE},
                                         {"role": "user", "content": brief(profile)}],
                                        temperature=0.5, max_tokens=700)

    async def proposal(self, profile: dict[str, Any], opportunity: str, apply_url: str = "") -> str:
        portfolio = profile.get("portfolio") or None
        about = f"PORTFOLIO: {portfolio}" if portfolio else (
            "PORTFOLIO: none (say the CV is attached)" if profile.get("portfolio_declined")
            else "PORTFOLIO: not known (mention no portfolio or link)")
        text = await self.draft(
            prompts.PROPOSAL,
            f"PERSON:\n{brief(profile)}\n\n{about}\n\nOPPORTUNITY:\n{opportunity[:3000]}",
            allowed_links=[apply_url], portfolio=portfolio)
        return text + (f"\n\nApply here: {apply_url}" if apply_url else "")
