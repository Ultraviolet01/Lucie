"""Start Lucie: `python -m luice` runs the bot on Telegram (and WhatsApp when switched on), `python -m luice chat` talks to it in the terminal."""
from __future__ import annotations

import asyncio
import logging
import signal
import sys
from dataclasses import dataclass
from typing import Callable

from . import checks
from .chat import ChatClient
from .config import Settings
from .core import Lucie
from .jobs import build_board, build_funding_board
from .research.fetch import SafeFetcher
from .research.pages import Researcher
from .store import Store

log = logging.getLogger("luice")


@dataclass
class Parts:
    luice: Lucie
    chat: ChatClient
    fetcher: SafeFetcher

    async def close(self) -> None:
        await self.luice.board.aclose()
        if self.luice.funding:
            await self.luice.funding.aclose()
        await self.fetcher.aclose()
        await self.chat.aclose()
        self.luice.store.close()


def build(settings: Settings) -> Parts:
    """Wire the pieces together."""
    chat = ChatClient(settings.providers, timeout=settings.llm_timeout)
    fetcher = SafeFetcher()
    luice = Lucie(Store(settings.db_path), chat, settings, board=build_board(settings),
                  researcher=Researcher(fetcher), funding=build_funding_board(settings))
    return Parts(luice, chat, fetcher)


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # These libraries log full request URLs, which contain the bot token and some API keys.
    for noisy in ("httpx", "httpcore", "telegram", "hpack"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


async def run_checks(settings: Settings, parts: Parts) -> None:
    """In the background, so the bot answers while the checks run."""
    try:
        await checks.check_models(settings)
        await checks.check_job_sources(parts.luice.board)
    except Exception as e:
        log.warning("start-up checks failed: %s", type(e).__name__)


async def run_bot(settings: Settings) -> None:
    """Run every channel that is set up: Telegram if there is a token, WhatsApp if it is switched on."""
    from .scheduler import Scheduler

    parts = build(settings)
    application = bridge = None
    senders = []
    if settings.telegram_token:
        from .channels import telegram
        application = telegram.build(parts.luice, settings.telegram_token)
        senders.append(telegram.make_sender(application.bot))
    if settings.whatsapp_enabled:
        from .channels import whatsapp
        bridge = whatsapp.build(parts.luice, settings.whatsapp_auth_dir, settings.whatsapp_pairing_number)
        senders.append(whatsapp.make_sender(bridge))

    async def send(channel: str, chat_id: str, replies: list[str]) -> None:
        for sender in senders:  # each one ignores channels that are not its own
            await sender(channel, chat_id, replies)

    scheduler = Scheduler(parts.luice, send)
    stop = asyncio.Event()
    startup = None
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows
            pass
    try:
        if application:
            from .channels import telegram
            await application.initialize()
            await telegram.publish_menu(application)
            await application.start()
            await application.updater.start_polling(drop_pending_updates=True)
        if bridge:
            bridge.start()
        scheduler.start()
        startup = asyncio.create_task(run_checks(settings, parts))
        log.info("Lucie is running")
        await stop.wait()
    finally:
        log.info("Lucie is stopping")
        if startup:
            startup.cancel()
            await asyncio.gather(startup, return_exceptions=True)
        await scheduler.stop()
        if bridge:
            await bridge.stop()
        if application:
            if application.updater.running:
                await application.updater.stop()
            if application.running:
                await application.stop()
            await application.shutdown()
        await parts.close()


async def run_terminal(settings: Settings, read: Callable[[str], str] = input, write: Callable[[str], None] = print) -> None:
    """Chat with Lucie in the terminal, for trying it without a Telegram bot. Send "quit" to leave."""
    parts = build(settings)
    try:
        write("Lucie (terminal). Type 'quit' to leave.\n")
        while True:
            try:
                line = await asyncio.to_thread(read, "> ")
            except EOFError:
                break
            if line.strip().lower() in ("quit", "exit", ":q"):
                break
            for reply in await parts.luice.handle("terminal", "me", line):
                write(reply.replace("**", "") + "\n")
    finally:
        await parts.close()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    setup_logging()
    try:
        settings = Settings.from_env()
    except ValueError as e:
        print(f"Settings problem: {e}", file=sys.stderr)
        return 2
    if not settings.providers:
        print("No language model is set up. Set LLM_1_API_KEY, LLM_1_BASE_URL and LLM_1_MODEL (see .env.example).",
              file=sys.stderr)
        return 2
    if args[:1] == ["chat"]:
        asyncio.run(run_terminal(settings))
        return 0
    if not settings.telegram_token and not settings.whatsapp_enabled:
        print("TELEGRAM_BOT_TOKEN is not set (and WHATSAPP_ENABLED is off). Set one to run the bot, "
              "or run `python -m luice chat` to talk in the terminal.", file=sys.stderr)
        return 2
    asyncio.run(run_bot(settings))
    return 0
