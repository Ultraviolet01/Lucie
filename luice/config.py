"""Settings, read once from environment variables.

A `.env` file next to the project is read first, but real environment variables win.
Nothing here talks to the network.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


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
    api_key: str
    model: str


@dataclass(frozen=True)
class Settings:
    providers: tuple[Provider, ...]
    db_path: str
    timezone: str
    llm_timeout: float

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        if env is None:
            env = {**read_env_file(Path(__file__).resolve().parent.parent / ".env"), **os.environ}

        def get(name: str, default: str = "") -> str:
            return (env.get(name) or default).strip()

        # Providers are numbered: LLM_1_*, LLM_2_*, ... tried in that order. One without a key is skipped.
        providers = []
        for n in range(1, 9):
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
        )
