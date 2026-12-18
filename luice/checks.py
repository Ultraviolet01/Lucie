"""Start-up self-checks, written to the log so a bad key or a dead job source shows up at once."""
from __future__ import annotations

import logging
import re

from .chat import ChatClient, ChatError
from .config import Settings
from .jobs.sources import Board

log = logging.getLogger("luice.checks")


def host_of(url: str) -> str:
    return re.sub(r"^https?://([^/]+).*$", r"\1", url)


async def check_models(settings: Settings, transport=None) -> dict[str, bool]:
    """Ask every configured model one tiny question. Logs name, host and model, never a key."""
    results: dict[str, bool] = {}
    for p in settings.providers:
        client = ChatClient([p], timeout=min(settings.llm_timeout, 20), retry_delay=0, transport=transport)
        try:
            await client.complete([{"role": "user", "content": "Reply with the word ok."}], max_tokens=30)
            results[p.name] = True
            log.info("AI check: %s (%s, %s): OK", p.name, host_of(p.base_url), p.model)
        except ChatError as e:
            results[p.name] = False
            log.warning("AI check: %s (%s, %s): FAILED: %s", p.name, host_of(p.base_url), p.model, e)
        finally:
            await client.aclose()
    if not results:
        log.warning("AI check: no model is configured")
    return results


async def check_job_sources(board: Board) -> dict[str, str]:
    """Fetch every source once (this also warms the cache) and log how each did."""
    await board.all_jobs()
    for source, status in board.status.items():
        (log.warning if status.startswith("failed") else log.info)("Job source check: %s: %s", source, status)
    return dict(board.status)
