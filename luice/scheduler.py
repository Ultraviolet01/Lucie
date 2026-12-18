"""Things Lucie does on its own: the daily job digest and clearing old messages."""
from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import datetime
from typing import Awaitable, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .core import Lucie
from .features import checkins

log = logging.getLogger(__name__)
GRACE_MINUTES = 120    # a digest missed by more than this (the bot was off) is skipped, not sent late
PRUNE_EVERY = 6 * 3600
SEND_ATTEMPTS = 3
MAX_FAILED_ROUNDS = 3   # passes in one day that end in a failed delivery before giving up on that day
RESTORED = ("shown", "seen", "counter", "last_batch", "last_query", "followups", "asked", "last_checkin_date")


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
    def __init__(self, app: Lucie, send: Sender, clock=time.time, pause: float | None = None, backoff: float = 2.0):
        self.app, self.send, self.clock, self.backoff = app, send, clock, backoff
        self.pause = app.settings.daily_stagger_seconds if pause is None else pause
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
            day = local.date().isoformat()
            before = {k: session.get(k) for k in RESTORED}
            # Marked before sending: a crash or a slow send must never mean two digests in one day.
            self.app.store.update_session(key, {"daily_sent": day})
            try:
                replies = await self.app.digest(key)
                if replies:
                    channel, chat_id = key.split(":", 1)
                    await self.deliver(channel, chat_id, replies)
                    sent += 1
            except Undeliverable:
                self.app.store.update_session(key, {"daily": None})
            except Exception as e:  # one person's failure must not stop the others
                log.warning("daily digest failed: %s", type(e).__name__)
                self._retry_later(key, day, before)
            await asyncio.sleep(self.pause)
        sent += await self.checkins(now)
        if now - self._last_prune >= PRUNE_EVERY:
            self._last_prune = now
            removed = self.app.store.prune_messages(self.app.settings.message_retention_days, now)
            if removed:
                log.info("removed %d old messages", removed)
        return sent

    async def checkins(self, now: float) -> int:
        """Stand-alone check-ins: "did you apply?" and "how did it go?". Marked as asked only once delivered."""
        sent = 0
        for key, _ in self.app.store.sessions_with("followups"):
            try:
                due = checkins.prepare(self.app, key, now)
                if not due:
                    continue
                channel, chat_id = key.split(":", 1)
                await self.deliver(channel, chat_id, [due[0]])
                checkins.confirm(self.app, key, now, *due)
                sent += 1
            except Undeliverable:
                self.app.store.update_session(key, {"daily": None, "followups": None})
            except Exception as e:
                log.warning("check-in failed: %s", type(e).__name__)
            await asyncio.sleep(self.pause)
        return sent

    async def deliver(self, channel: str, chat_id: str, replies: list[str]) -> None:
        """Send with a few attempts and growing waits. Someone who can't be reached is not retried."""
        for attempt in range(1, SEND_ATTEMPTS + 1):
            try:
                await self.send(channel, chat_id, replies)
                return
            except Undeliverable:
                raise
            except Exception:
                if attempt == SEND_ATTEMPTS:
                    raise
            await asyncio.sleep(self.backoff * attempt)

    def _retry_later(self, key: str, day: str, before: dict) -> None:
        """The digest did not arrive: give the jobs back, so they are not lost, and try on the next pass."""
        failed = (self.app.store.session(key).get("daily_failed") or {})
        count = (failed.get("n", 0) if failed.get("day") == day else 0) + 1
        changes: dict = {k: before[k] for k in RESTORED}
        changes["daily_failed"] = {"day": day, "n": count}
        if count < MAX_FAILED_ROUNDS:
            changes["daily_sent"] = None     # due again on the next pass, inside the grace window
        else:
            log.warning("giving up on today's digest for one person")
        self.app.store.update_session(key, changes)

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
