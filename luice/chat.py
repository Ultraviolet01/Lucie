"""Ask a language model for a reply, trying each configured provider in turn.

Only the standard chat-completions request shape is used, so any OpenAI-style service works.
A provider is skipped for the current call when it is rate limited, down, rejects the request,
or answers with nothing. The call fails only when every provider has failed.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

import httpx

from .config import Provider

log = logging.getLogger(__name__)


REASONING_HEADROOM = 300


class ChatError(RuntimeError):
    """Every provider failed. The message lists why, without URLs or keys."""


class ChatClient:
    def __init__(self, providers: tuple[Provider, ...] | list[Provider], timeout: float = 45,
                 retry_delay: float = 1.5, transport: httpx.AsyncBaseTransport | None = None):
        self.providers = tuple(providers)
        self.retry_delay = retry_delay
        self._http = httpx.AsyncClient(timeout=timeout, transport=transport)

    @property
    def ready(self) -> bool:
        return bool(self.providers)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def complete(self, messages: list[dict[str, str]], *, temperature: float = 0.5,
                       max_tokens: int = 800, json_mode: bool = False) -> str:
        if not self.providers:
            raise ChatError("no model provider is configured")
        failures: list[str] = []
        for provider in self.providers:
            try:
                return await self._ask(provider, messages, temperature, max_tokens, json_mode)
            except _Skip as why:
                failures.append(f"{provider.name}: {why}")
                log.warning("model provider %s skipped: %s", provider.name, why)
        raise ChatError("; ".join(failures))

    async def complete_json(self, messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        """A JSON object from the model. Returns {} when the reply holds none."""
        return parse_json_object(await self.complete(messages, json_mode=True, **kwargs))

    async def _ask(self, p: Provider, messages, temperature, max_tokens, json_mode) -> str:
        body: dict[str, Any] = {"model": p.model, "messages": messages,
                                "temperature": temperature, "max_tokens": max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if "gpt-oss" in p.model.lower():
            # A reasoning model spends tokens thinking before it writes: keep that short, and leave room for it,
            # or a small limit is used up before any answer appears.
            body["reasoning_effort"] = "low"
            body["max_tokens"] = max_tokens + REASONING_HEADROOM
        for attempt in (1, 2):
            try:
                r = await self._http.post(f"{p.base_url}/chat/completions", json=body,
                                          headers={"Authorization": f"Bearer {p.api_key}"})
            except httpx.TransportError as e:
                if attempt == 1:
                    await asyncio.sleep(self.retry_delay)
                    continue
                raise _Skip(f"network error ({type(e).__name__})") from e
            if r.status_code == 400 and json_mode and "response_format" in body:
                del body["response_format"]  # this model can't promise JSON; ask plainly
                continue
            if r.status_code == 400 and "reasoning_effort" in body:
                del body["reasoning_effort"]  # this service doesn't take that setting
                continue
            if r.status_code >= 500 and attempt == 1:
                await asyncio.sleep(self.retry_delay)
                continue
            if r.status_code != 200:
                raise _Skip(f"HTTP {r.status_code}")
            break
        try:
            text = (r.json()["choices"][0]["message"].get("content") or "").strip()
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
            raise _Skip("unreadable reply") from e
        if not text:
            raise _Skip("empty reply")
        return text


class _Skip(Exception):
    """This provider can't answer this call; try the next one."""


def parse_json_object(text: str) -> dict[str, Any]:
    """Pull one JSON object out of a reply that may be wrapped in a code fence or extra words."""
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    candidates = [fenced.group(1)] if fenced else []
    candidates.append(text)
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        candidates.append(text[start:end + 1])
    for c in candidates:
        try:
            value = json.loads(c.strip())
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return {}
