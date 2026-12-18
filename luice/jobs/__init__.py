"""Job search. `build_board(settings)` makes the board for the sources the settings turn on."""
from __future__ import annotations

import httpx

from ..config import Settings
from .feeds import Jobicy, MyJobMag, RemoteOK, WeWorkRemotely
from .funding import DEFAULT_FEEDS, parse_feeds
from .hn import HackerNewsHiring
from .searched import Himalayas, JSearch, Jooble
from .sources import Arbeitnow, Board, Remotive, Source
from .startups import DEFAULT_BOARDS, parse_boards


def build_sources(settings: Settings) -> list[Source]:
    """Sources in a fixed order (local boards first, so a duplicate keeps the local copy)."""
    on = set(settings.job_sources)
    sources: list[Source] = []
    if "jooble" in on and settings.jooble_api_key:
        sources.append(Jooble(settings.jooble_api_key, settings.jooble_host))
    if "jsearch" in on and settings.jsearch_api_key:
        sources.append(JSearch(settings.jsearch_api_key, settings.jsearch_daily_limit))
    if "myjobmag" in on:
        sources.append(MyJobMag())
    for name, make in (("remotive", Remotive), ("arbeitnow", Arbeitnow), ("himalayas", Himalayas),
                       ("remoteok", RemoteOK), ("weworkremotely", WeWorkRemotely), ("jobicy", Jobicy)):
        if name in on:
            sources.append(make())
    if "startups" in on:
        sources += parse_boards(settings.startup_boards or DEFAULT_BOARDS)
    if "hn" in on:
        sources.append(HackerNewsHiring())
    return sources


def build_board(settings: Settings, http: httpx.AsyncClient | None = None) -> Board:
    return Board(build_sources(settings), http)


def build_funding_board(settings: Settings, http: httpx.AsyncClient | None = None) -> Board:
    """The news feeds that report pre-seed, seed and bootstrapped startups."""
    return Board(parse_feeds(settings.funding_feeds or DEFAULT_FEEDS), http)
