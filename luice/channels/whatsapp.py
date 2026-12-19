"""WhatsApp: the thin layer between a linked WhatsApp account and `Lucie.handle`.

WhatsApp has no bot API that needs no approval, so Lucie links to one WhatsApp account as a device (the way
WhatsApp Web does) through a small Node program, `whatsapp/bridge.mjs`, which uses the Baileys library.
This module starts that program and talks to it over its standard input and output, one JSON object per line:

  bridge -> Lucie   {"type":"message","chat":JID,"text":...}
                    {"type":"file","chat":JID,"name":...,"data":BASE64}
                    {"type":"sent","id":N,"ok":true}  or  {"type":"sent","id":N,"ok":false,"gone":true}
                    {"type":"state","state":"open"|"closed"|"logged_out"}
                    {"type":"pairing","code":...}
  Lucie -> bridge   {"type":"send","id":N,"chat":JID,"text":...}
                    {"type":"typing","chat":JID}

The bridge's own logging goes to its standard error, which is passed on to Lucie's log.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import itertools
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Callable

from ..core import Lucie
from ..cv import MAX_BYTES
from ..scheduler import Undeliverable
from .format import split

log = logging.getLogger(__name__)
CHANNEL = "whatsapp"
BRIDGE = Path(__file__).resolve().parents[2] / "whatsapp" / "bridge.mjs"
SEND_TIMEOUT = 45.0
RESTART_FIRST, RESTART_MAX = 2.0, 120.0
LINE_LIMIT = 16 * 1024 * 1024  # a CV arrives as one base64 line
BOLD = re.compile(r"\*\*([^*\n]+)\*\*")
TOO_BIG = "That file is too big (over 10 MB). Send a smaller PDF or paste the text here."
EMPTY_FILE = "I couldn't read that file. Please try sending it again."


def to_whatsapp(text: str) -> str:
    """Lucie's **bold** is *bold* on WhatsApp."""
    return BOLD.sub(lambda m: f"*{m.group(1)}*", text)


def pieces(replies: list[str]) -> list[str]:
    return [to_whatsapp(p) for reply in replies for p in split(reply)]


def is_private(chat: str) -> bool:
    """One-to-one chats only. Groups (@g.us), broadcast lists and Status are ignored."""
    return chat.endswith(("@s.whatsapp.net", "@lid"))


class Bridge:
    """The Node program, kept running. If it stops it is started again, with a growing pause."""

    def __init__(self, command: list[str] | None = None, on_event: Callable[[dict], Any] | None = None,
                 restart_first: float = RESTART_FIRST, restart_max: float = RESTART_MAX,
                 env: dict[str, str] | None = None):
        self.command, self.env = command or ["node", str(BRIDGE)], env
        self.on_event, self.restart_first, self.restart_max = on_event, restart_first, restart_max
        self.state = "starting"
        self._proc: asyncio.subprocess.Process | None = None
        self._ids = itertools.count(1)
        self._waiting: dict[int, asyncio.Future] = {}
        self._tasks: list[asyncio.Task] = []
        self._stopping = False
        self.logged_out = False
        self._handlers: set[asyncio.Task] = set()

    def _supervise_done(self) -> bool:
        return all(t.done() for t in self._tasks)

    def start(self) -> None:
        self._tasks.append(asyncio.create_task(self._supervise()))

    async def stop(self) -> None:
        self._stopping = True
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        for task in list(self._handlers):
            task.cancel()
        await self._kill()

    async def _kill(self) -> None:
        proc, self._proc = self._proc, None
        if proc and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()

    async def _supervise(self) -> None:
        pause = self.restart_first
        loop = asyncio.get_running_loop()
        while not self._stopping:
            began = loop.time()
            try:
                self._proc = await asyncio.create_subprocess_exec(
                    *self.command, env=self.env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE, limit=LINE_LIMIT)
                await asyncio.gather(self._read(self._proc), self._read_log(self._proc))
                await self._proc.wait()
                log.warning("the WhatsApp bridge stopped (exit %s)", self._proc.returncode)
            except OSError as e:
                log.error("the WhatsApp bridge could not start: %s", type(e).__name__)
            self.state = "closed"
            self._fail_waiting()
            if self.logged_out:  # the phone removed the device: restarting cannot help, a person must link again
                log.error("WhatsApp logged this device out. Clear the WhatsApp auth folder and link the number again.")
                return
            if loop.time() - began > 60:  # it ran a while: start the pause again
                pause = self.restart_first
            await asyncio.sleep(pause)
            pause = min(pause * 2, self.restart_max)

    def _fail_waiting(self) -> None:
        for fut in self._waiting.values():
            if not fut.done():
                fut.set_exception(ConnectionError("bridge stopped"))
        self._waiting.clear()

    async def _read(self, proc: asyncio.subprocess.Process) -> None:
        assert proc.stdout
        while True:
            try:
                line = await proc.stdout.readline()
            except (ValueError, asyncio.LimitOverrunError):
                log.warning("the WhatsApp bridge sent a line that was too long")
                continue
            if not line:
                return
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            kind = event.get("type")
            if kind == "sent":
                fut = self._waiting.pop(event.get("id"), None)
                if fut and not fut.done():
                    fut.set_result(event)
            elif kind == "state":
                self.state = str(event.get("state"))
                self.logged_out = self.logged_out or self.state == "logged_out"
                log.info("WhatsApp is %s", self.state)
            elif kind == "pairing":
                log.warning("WhatsApp pairing code: %s (WhatsApp > Linked devices > Link with phone number)",
                            event.get("code"))
            elif self.on_event:
                task = asyncio.create_task(self._dispatch(event))
                self._handlers.add(task)
                task.add_done_callback(self._handlers.discard)

    async def _dispatch(self, event: dict) -> None:
        try:
            await self.on_event(event)
        except Exception as e:  # one bad message must not stop the others
            log.error("whatsapp handler failed: %s", type(e).__name__)

    async def _read_log(self, proc: asyncio.subprocess.Process) -> None:
        assert proc.stderr
        while True:
            line = await proc.stderr.readline()
            if not line:
                return
            log.info("bridge: %s", line.decode("utf-8", "replace").rstrip()[:500])

    def _write(self, obj: dict) -> None:
        proc = self._proc
        if not proc or proc.returncode is not None or not proc.stdin:
            raise ConnectionError("bridge is not running")
        proc.stdin.write((json.dumps(obj) + "\n").encode())

    async def typing(self, chat: str) -> None:
        try:
            self._write({"type": "typing", "chat": chat})
        except ConnectionError:
            pass

    async def send(self, chat: str, text: str) -> None:
        """Returns once WhatsApp took the message. `Undeliverable` if the number is not on WhatsApp."""
        n = next(self._ids)
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._waiting[n] = fut
        try:
            self._write({"type": "send", "id": n, "chat": chat, "text": text})
            reply = await asyncio.wait_for(fut, SEND_TIMEOUT)
        finally:
            self._waiting.pop(n, None)
        if not reply.get("ok"):
            if reply.get("gone"):
                raise Undeliverable()
            raise ConnectionError("WhatsApp did not take the message")


async def send(bridge: Bridge, chat: str, replies: list[str]) -> None:
    for piece in pieces(replies):
        await bridge.send(chat, piece)


def make_handler(app: Lucie, bridge: Bridge):
    async def on_event(event: dict) -> None:
        chat = event.get("chat")
        if not isinstance(chat, str) or not is_private(chat):
            return
        kind = event.get("type")
        if kind == "message":
            text = event.get("text")
            if not isinstance(text, str):
                return
            await bridge.typing(chat)
            await send(bridge, chat, await app.handle(CHANNEL, chat, text))
        elif kind == "file":
            size = event.get("size")
            if isinstance(size, int) and size > MAX_BYTES:  # decided before anything is sent over
                await send(bridge, chat, [TOO_BIG])
                return
            try:
                data = base64.b64decode(str(event.get("data", "")), validate=True)
            except (binascii.Error, ValueError):
                data = b""
            if len(data) > MAX_BYTES:
                await send(bridge, chat, [TOO_BIG])
            elif not data:
                await send(bridge, chat, [EMPTY_FILE])
            else:
                await bridge.typing(chat)
                name = str(event.get("name") or "cv")[:200]
                await send(bridge, chat, await app.handle_file(CHANNEL, chat, name, data))
    return on_event


def make_sender(bridge: Bridge):
    """What the scheduler uses to message someone first."""
    async def sender(channel: str, chat_id: str, replies: list[str]) -> None:
        if channel == CHANNEL:
            await send(bridge, chat_id, replies)
    return sender


def bridge_env(auth_dir: str, pairing_number: str = "", base: dict[str, str] | None = None) -> dict[str, str]:
    """The bridge inherits Lucie's environment, plus the settings Lucie read (which may have come from a .env file
    that is not in the environment): where to keep the login and which number to link."""
    env = dict(os.environ if base is None else base)
    env["WHATSAPP_AUTH_DIR"] = auth_dir
    if pairing_number:
        env["WHATSAPP_PAIRING_NUMBER"] = pairing_number
    return env


def build(app: Lucie, auth_dir: str, pairing_number: str = "", command: list[str] | None = None) -> Bridge:
    bridge = Bridge(command, env=bridge_env(auth_dir, pairing_number))
    bridge.on_event = make_handler(app, bridge)
    return bridge
