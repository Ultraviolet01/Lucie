"""Settings, read once from environment variables.

A `.env` file next to the project is read first, but real environment variables win.
Nothing here talks to the network.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping


DEFAULT_JOB_SOURCES = ("remotive,arbeitnow,jooble,jsearch,myjobmag,himalayas,remoteok,weworkremotely,"
                       "jobicy,startups,hn")


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=value lines, ignoring blanks and #comments. Quotes around a value are removed."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


@dataclass(frozen=True)
class Provider:
    """One chat-completions service (any OpenAI-style endpoint)."""
    name: str
    base_url: str
    api_key: str = field(repr=False)
    model: str


@dataclass(frozen=True)
class Settings:
    providers: tuple[Provider, ...]
    db_path: str
    timezone: str
    llm_timeout: float
    job_sources: tuple[str, ...]
    startup_boards: str
    jooble_api_key: str = field(repr=False)
    jooble_host: str
    jsearch_api_key: str = field(repr=False)
    jsearch_daily_limit: int
    max_job_age_days: int
    message_retention_days: int
    rate_per_minute: int
    rate_per_day: int
    forbidden_words: tuple[str, ...]
    telegram_token: str = field(default="", repr=False)
    daily_stagger_seconds: float = 1.0
    funding_feeds: str = ""
    whatsapp_enabled: bool = False
    whatsapp_auth_dir: str = ""
    whatsapp_pairing_number: str = field(default="", repr=False)   # a phone number: kept out of logs

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        if env is None:
            env = {**read_env_file(Path(__file__).resolve().parent.parent / ".env"), **os.environ}

        def get(name: str, default: str = "") -> str:
            return (env.get(name) or default).strip()

        # Providers are numbered: LLM_1_*, LLM_2_*, ... tried in that order. One without a key is skipped.
        # LLM_ORDER (for example "2,1") puts the named ones first, so the fastest model can go first without
        # moving any keys around. Numbers it leaves out follow in their normal order.
        asked = [int(x) for x in re.findall(r"\d+", get("LLM_ORDER"))]
        order = [n for n in dict.fromkeys(asked) if 1 <= n <= 8] + [n for n in range(1, 9) if n not in asked]
        providers = []
        for n in order:
            key = get(f"LLM_{n}_API_KEY")
            if not key:
                continue
            providers.append(Provider(
                name=get(f"LLM_{n}_NAME", f"provider-{n}"),
                base_url=get(f"LLM_{n}_BASE_URL").rstrip("/"),
                api_key=key,
                model=get(f"LLM_{n}_MODEL"),
            ))
        incomplete = [p.name for p in providers if not (p.base_url and p.model)]
        if incomplete:
            raise ValueError(f"LLM settings need a base URL and a model: {', '.join(incomplete)}")
        return cls(
            providers=tuple(providers),
            db_path=get("LUICE_DB_PATH", "luice.db"),
            timezone=get("LUICE_TIMEZONE", "UTC"),
            llm_timeout=float(get("LLM_TIMEOUT", "45")),
            job_sources=tuple(x.strip().lower() for x in get("JOB_SOURCES", DEFAULT_JOB_SOURCES).split(",") if x.strip()),
            startup_boards=get("STARTUP_BOARDS"),
            jooble_api_key=get("JOOBLE_API_KEY"),
            jooble_host=get("JOOBLE_HOST", "ng.jooble.org"),
            jsearch_api_key=get("JSEARCH_API_KEY"),
            jsearch_daily_limit=int(get("JSEARCH_DAILY_LIMIT", "6")),
            max_job_age_days=int(get("MAX_JOB_AGE_DAYS", "45")),
            message_retention_days=int(get("MESSAGE_RETENTION_DAYS", "30")),
            rate_per_minute=int(get("RATE_LIMIT_PER_MINUTE", "12")),
            rate_per_day=int(get("RATE_LIMIT_PER_DAY", "300")),
            forbidden_words=tuple(w.strip() for w in get("LUICE_FORBIDDEN_WORDS").split(",") if w.strip()),
            telegram_token=get("TELEGRAM_BOT_TOKEN"),
            daily_stagger_seconds=float(get("DAILY_STAGGER_SECONDS", "1")),
            funding_feeds=get("FUNDING_FEEDS"),
            whatsapp_enabled=get("WHATSAPP_ENABLED").lower() in ("1", "true", "yes", "on"),
            # Next to the database by default, so on Fly it lands on the same volume and survives deploys.
            whatsapp_pairing_number=re.sub(r"\D", "", get("WHATSAPP_PAIRING_NUMBER")),
            whatsapp_auth_dir=get("WHATSAPP_AUTH_DIR") or str(Path(get("LUICE_DB_PATH", "luice.db")).parent / "whatsapp-auth"),
        )
