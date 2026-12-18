"""Job boards. Each source turns one board's feed into `Job`s; `Board` runs them with caching.

A source that fails is logged and skipped, so one broken board never breaks a search.
Every link in a Job comes straight from the board's response.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Callable

import httpx

from .model import Job, is_web_link, strip_html

log = logging.getLogger(__name__)

MAX_CACHE_ENTRIES = 200


@dataclass(frozen=True)
class Query:
    """What a search-dependent source needs to know: the words to look for and where the person is."""
    terms: tuple[str, ...] = ()
    city: str = ""
    country: str = ""

    @property
    def words(self) -> str:
        return " ".join(self.terms[:3])


class Source:
    """Subclass and set `name`, `ttl` (seconds to keep a result) and write `fetch`."""
    name = "source"
    ttl = 6 * 3600

    @property
    def key(self) -> str:
        """What the cache is filed under. Sources of the same kind (one per company) override this."""
        return self.name

    async def fetch(self, http: httpx.AsyncClient) -> list[Job]:
        raise NotImplementedError


class QuerySource(Source):
    """A board that is searched on its own side, so what it returns depends on the person."""

    def applies(self, query: Query) -> bool:
        return bool(query.terms)

    def cache_key(self, query: Query) -> str:
        return f"{self.key}|{query.words}|{query.city}|{query.country}".lower()

    async def fetch_for(self, http: httpx.AsyncClient, query: Query) -> list[Job]:
        raise NotImplementedError

    async def fetch(self, http: httpx.AsyncClient) -> list[Job]:  # never used without a query
        return []


class Remotive(Source):
    name = "Remotive"
    ttl = 6 * 3600  # their terms ask for few fetches a day

    async def fetch(self, http: httpx.AsyncClient) -> list[Job]:
        r = await http.get("https://remotive.com/api/remote-jobs")
        r.raise_for_status()
        return [Job(
            id=f"remotive:{j.get('id')}", title=j.get("title") or "", company=j.get("company_name") or "",
            location=j.get("candidate_required_location") or "Remote", url=j.get("url") or "",
            source=self.name, remote=True, job_type=(j.get("job_type") or "").replace("_", " "),
            salary=j.get("salary") or "", posted=(j.get("publication_date") or "")[:10],
            tags=tuple(str(t) for t in [j.get("category")] + list(j.get("tags") or []) if t),
            description=strip_html(j.get("description") or "")[:3000],
        ) for j in r.json().get("jobs", [])]


class Arbeitnow(Source):
    name = "Arbeitnow"
    ttl = 3600

    async def fetch(self, http: httpx.AsyncClient) -> list[Job]:
        jobs: list[Job] = []
        for page in (1, 2):
            r = await http.get("https://www.arbeitnow.com/api/job-board-api", params={"page": page})
            r.raise_for_status()
            for j in r.json().get("data", []):
                made = j.get("created_at")
                jobs.append(Job(
                    id=f"arbeitnow:{j.get('slug')}", title=j.get("title") or "", company=j.get("company_name") or "",
                    location=j.get("location") or ("Remote" if j.get("remote") else ""), url=j.get("url") or "",
                    source=self.name, remote=bool(j.get("remote")), job_type=", ".join(j.get("job_types") or []),
                    posted=time.strftime("%Y-%m-%d", time.gmtime(made)) if isinstance(made, (int, float)) else "",
                    tags=tuple(str(t) for t in j.get("tags") or []),
                    description=strip_html(j.get("description") or "")[:3000],
                ))
        return jobs


class Board:
    """Runs sources at once and caches each result. A source being fetched is never fetched twice
    at the same time: later callers wait for the first. When a fetch fails, the last good result
    is used if there is one."""

    def __init__(self, sources: list[Source], http: httpx.AsyncClient | None = None):
        self.sources = sources
        self._http = http or httpx.AsyncClient(timeout=30, headers={"User-Agent": "LucieBot/0.1"})
        self._cache: dict[str, tuple[float, list[Job]]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self.status: dict[str, str] = {}

    async def _one(self, source: Source, query: Query | None = None) -> list[Job]:
        if isinstance(source, QuerySource):
            if query is None or not source.applies(query):
                return []
            key, load = source.cache_key(query), lambda: source.fetch_for(self._http, query)
        else:
            key, load = source.key, lambda: source.fetch(self._http)
        async with self._locks.setdefault(key, asyncio.Lock()):
            hit = self._cache.get(key)
            if hit and time.monotonic() - hit[0] < source.ttl:
                return hit[1]
            try:
                jobs = [j for j in await load() if is_web_link(j.url)]
            except Exception as e:  # a board's outage or format change must not break the bot
                self.status[source.key] = f"failed ({type(e).__name__})"
                log.warning("job source %s failed: %s", source.name, type(e).__name__)
                return hit[1] if hit else []
            self._cache[key] = (time.monotonic(), jobs)
            while len(self._cache) > MAX_CACHE_ENTRIES:
                oldest = min(self._cache, key=lambda k: self._cache[k][0])
                self._cache.pop(oldest)
                self._locks.pop(oldest, None)
            self.status[source.key] = f"{len(jobs)} jobs"
            return jobs

    async def all_jobs(self, query: Query | None = None) -> list[Job]:
        """Every job from every source, in the order the sources are listed. Sources that search on
        their own side are asked only when a query is given."""
        results = await asyncio.gather(*(self._one(s, query) for s in self.sources))
        return [j for jobs in results for j in jobs]

    async def aclose(self) -> None:
        await self._http.aclose()


DEFAULT_SOURCES: Callable[[], list[Source]] = lambda: [Remotive(), Arbeitnow()]
