"""Lucie's brain. It knows nothing about Telegram or WhatsApp: a channel passes text in and gets replies back."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from . import commands, texts
from .chat import ChatClient, ChatError
from .config import Settings
from .cv import CVError, read_cv
from .features import account, agent, checkins, files, jobs, onboarding, practice, review, startups, talk, writing
from .jobs.sources import Board
from .limits import RateLimiter
from .research.pages import Researcher
from .store import Store
from .writing.documents import Writer

log = logging.getLogger(__name__)


@dataclass
class Turn:
    """One incoming message and what Lucie knew about the person when it arrived."""
    key: str
    channel: str
    text: str
    now: float
    profile: dict[str, Any] = field(default_factory=dict)
    session: dict[str, Any] = field(default_factory=dict)


Handler = Callable[["Lucie", Turn, str], Awaitable[list[str]]]


class Lucie:
    def __init__(self, store: Store, chat: ChatClient, settings: Settings, board: Board | None = None,
                 researcher: Researcher | None = None, funding: Board | None = None, clock: Callable[[], float] = time.time):
        self.store, self.chat, self.settings = store, chat, settings
        self.board, self.researcher, self.clock = board, researcher, clock
        self.funding = funding
        self.writer = Writer(chat, list(settings.forbidden_words))
        self.limiter = RateLimiter(settings.rate_per_minute, settings.rate_per_day)
        self._locks: dict[str, asyncio.Lock] = {}
        self.commands: dict[str, Handler] = {
            "help": account.help_, "menu": account.help_, "privacy": account.privacy,
            "reset": account.reset, "profile": account.profile,
            "find": jobs.find, "last": jobs.last, "daily": jobs.daily, "timezone": jobs.timezone, "applied": jobs.applied,
            "proposal": writing.proposal, "email": writing.email, "portfolio": writing.portfolio,
            "startups": startups.startups, "skills": review.skills, "cvtips": review.cvtips,
            "practice": practice.start, "update": talk.update, "end": practice.end,
        }

    # -- entry points --------------------------------------------------------------------
    async def handle(self, channel: str, chat_id: str, text: str) -> list[str]:
        """One message in, replies out. Messages from one person are handled one at a time."""
        text = (text or "").strip()
        return await self._turn(channel, chat_id, text, lambda t: self._route(t))

    async def handle_file(self, channel: str, chat_id: str, filename: str, data: bytes) -> list[str]:
        """A CV sent as a file. Its text is read once and never stored."""
        async def go(t: Turn) -> list[str]:
            try:
                text = await asyncio.to_thread(read_cv, filename, data)
            except CVError as e:
                return [str(e)]
            return await files.receive(self, t, text)
        return await self._turn(channel, chat_id, texts.CV_STORED, go, empty_ok=True)

    async def _turn(self, channel: str, chat_id: str, text: str, work: Callable[[Turn], Awaitable[list[str]]],
                    empty_ok: bool = False) -> list[str]:
        key = f"{channel}:{chat_id}"
        now = self.clock()
        if not self.limiter.allow(key, now):
            return [texts.TOO_FAST]
        if not text and not empty_ok:
            return [texts.EMPTY]
        async with self._locks.setdefault(key, asyncio.Lock()):
            self.store.ensure_user(key)
            self.store.update_session(key, {"last_inbound_at": now})
            turn = Turn(key, channel, text, now, self.store.profile(key), self.store.session(key))
            try:
                replies = await work(turn)
            except ChatError:
                log.warning("no model provider could answer")
                replies = [texts.BUSY]
            except Exception:
                log.exception("message handling failed")
                replies = [texts.FAILED]
            # If the person deleted their data during this turn, store nothing about the exchange.
            if self.store.exists(key):
                self.store.add_message(key, "user", text, now)
                for reply in replies:
                    self.store.add_message(key, "assistant", reply, now)
            return replies

    # -- routing ---------------------------------------------------------------------------
    async def _route(self, t: Turn) -> list[str]:
        command = commands.parse(t.text)
        name, arg = command if command else ("", "")
        if name in ("reset", "privacy"):  # available at any point, even mid-setup
            return await self.commands[name](self, t, arg)
        mode = t.session.get("mode", "new")
        if mode == "new" or name == "start" and mode == "onboarding" and not (t.session.get("answers") or {}).get("name"):
            return onboarding.start(self, t)
        if mode == "practice":
            return await practice.reply(self, t, name)
        if mode in ("awaiting_email", "awaiting_place"):
            if not name and not t.text.startswith("/"):
                return await (writing.email_answer(self, t) if mode == "awaiting_email" else jobs.place_answer(self, t))
            self.store.update_session(t.key, {"mode": "ready", "pending": None})   # any command leaves the question
            t.session["mode"] = "ready"
            if name == "cancel":
                return [texts.EMAIL_LEFT + " " + texts.MENU]
        if name == "start" and mode == "onboarding":
            return onboarding.resume(self, t)
        if mode == "onboarding":
            return await onboarding.answer(self, t)
        if name == "start":
            return [self.greeting(t), texts.command_list()]
        if name in ("hi", "hello", "hey"):
            return [self.greeting(t)]
        if name in self.commands:
            return await self.commands[name](self, t, arg)
        if name:
            return [texts.MENU]
        if (checked := checkins.answer(self, t)) is not None:
            return checked
        if commands.asks_for_last_list(t.text):
            return await jobs.last(self, t, "")
        return await agent.act(self, t)

    def greeting(self, t: Turn) -> str:
        first = str(t.profile.get("name") or "").split(" ")[0]
        hello = f"Hi {first}!" if first else "Hi!"
        return (f"{hello} What can I help you with today?\n\n- \"find\": jobs that match you\n- \"profile\": your tailored profile\n"
                "- \"practice interview\": a mock interview\n- \"daily 08:00\": new matches every morning\n\n"
                "Or just tell me what you need. Send \"help\" to see everything.")

    # -- scheduled messages ----------------------------------------------------------------
    async def digest(self, key: str) -> list[str]:
        """Today's new matches for one person ([] when there is nothing new). Uses the same lock as chat, so it
        never runs in the middle of a conversation."""
        if self.board is None:
            return []
        async with self._locks.setdefault(key, asyncio.Lock()):
            if not self.store.exists(key):
                return []
            profile, session = self.store.profile(key), self.store.session(key)
            if session.get("mode") != "ready":
                return []
            turn = Turn(key, key.split(":", 1)[0], "", self.clock(), profile, session)
            question = checkins.prepare(self, key, turn.now, in_digest=True)  # before this search replaces the old list
            messages, picks = await jobs.find_jobs(self, turn, "", more=True)
            if not picks:
                return []
            first = str(profile.get("name") or "").split(" ")[0]
            replies = [texts.DAILY_HEAD.format(name=f" {first}" if first else ""), *messages]
            if question:
                replies.append(question[0])
                checkins.confirm(self, key, turn.now, *question)
            if self.store.exists(key):
                for reply in replies:
                    self.store.add_message(key, "assistant", reply, turn.now)
            return replies
