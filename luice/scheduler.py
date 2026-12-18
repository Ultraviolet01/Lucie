"""Things Luice does on its own: the daily job digest and clearing old messages."""
from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import datetime
from typing import Awaitable, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .core import Luice

log = logging.getLogger(__name__)
GRACE_MINUTES = 120    # a digest missed by more than this (the bot was off) is skipped, not sent late
PRUNE_EVERY = 6 * 3600


class Undeliverable(Exception):
    """The person can't be reached any more (they blocked the bot). Their daily updates are switched off."""


Sender = Callable[[str, str, list[str]], Awaitable[None]]  # (channel, chat_id, replies)


def zone_for(name: str, fallback: str) -> ZoneInfo:
    for candidate in (name, fallback, "UTC"):
        try:
            return ZoneInfo(candidate)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            continue
    raise RuntimeError("no time zone available")  # pragma: no cover


def is_due(daily: str, local: datetime, last_sent: str | None) -> bool:
    """True from the chosen time until GRACE_MINUTES later, once per local day."""
    m = re.fullmatch(r"(\d{2}):(\d{2})", daily or "")
    if not m or last_sent == local.date().isoformat():
        return False
    wanted = int(m.group(1)) * 60 + int(m.group(2))
    now = local.hour * 60 + local.minute
    return 0 <= now - wanted <= GRACE_MINUTES


class Scheduler:
    def __init__(self, app: Luice, send: Sender, clock=time.time, pause: float = 0.5):
        self.app, self.send, self.clock, self.pause = app, send, clock, pause
        self._last_prune = 0.0
        self._task: asyncio.Task | None = None

    async def tick(self) -> int:
        """One pass: send what is due, clear old messages now and then. Returns how many digests were sent."""
        sent = 0
        now = self.clock()
        for key, session in self.app.store.sessions_with("daily"):
            zone = zone_for(str(session.get("timezone") or ""), self.app.settings.timezone)
            local = datetime.fromtimestamp(now, zone)
            if not is_due(session["daily"], local, session.get("daily_sent")):
                continue
            # Marked before sending: a crash or a slow send must never mean two digests in one day.
            self.app.store.update_session(key, {"daily_sent": local.date().isoformat()})
            try:
                replies = await self.app.digest(key)
                if replies:
                    channel, chat_id = key.split(":", 1)
                    await self.send(channel, chat_id, replies)
                    sent += 1
            except Undeliverable:
                self.app.store.update_session(key, {"daily": None})
            except Exception as e:  # one person's failure must not stop the others
                log.warning("daily digest failed: %s", type(e).__name__)
            await asyncio.sleep(self.pause)
        if now - self._last_prune >= PRUNE_EVERY:
            self._last_prune = now
            removed = self.app.store.prune_messages(self.app.settings.message_retention_days, now)
            if removed:
                log.info("removed %d old messages", removed)
        return sent

    async def run(self, every: float = 60) -> None:
        while True:
            try:
                await self.tick()
            except Exception as e:
                log.warning("scheduler pass failed: %s", type(e).__name__)
            await asyncio.sleep(every)

    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self.run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
