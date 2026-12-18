"""Boards that search on their own side: Himalayas, Jooble and JSearch.

What they return depends on the person, so the board caches each by search words and place.
Jooble and JSearch need a key; without one they are simply not used.
"""
from __future__ import annotations

import datetime as dt
import re

import httpx

from .feeds import salary_text, unix_date
from .model import Job, strip_html
from .sources import Query, QuerySource

COUNTRY_CODES = {"Nigeria": "ng", "Ghana": "gh", "Kenya": "ke", "South Africa": "za", "United Kingdom": "gb",
                 "United States": "us", "Canada": "ca", "India": "in", "Uganda": "ug", "Tanzania": "tz",
                 "Rwanda": "rw", "Egypt": "eg", "Germany": "de", "France": "fr", "Australia": "au"}


class Himalayas(QuerySource):
    """Remote jobs with the countries each one accepts. Applicants must go through its own link."""
    name = "Himalayas"
    ttl = 12 * 3600

    def cache_key(self, query: Query) -> str:
        return f"{self.key}|{query.words}|{query.country}".lower()

    async def fetch_for(self, http: httpx.AsyncClient, query: Query) -> list[Job]:
        params = {"q": query.words, "sort": "recent"}
        r = await http.get("https://himalayas.app/jobs/api/search", params={**params, "country": query.country} if query.country else params)
        if r.status_code == 400 and query.country:  # a country name it doesn't know: search without it
            r = await http.get("https://himalayas.app/jobs/api/search", params=params)
        r.raise_for_status()
        jobs = []
        for j in r.json().get("jobs", []):
            places = [str(x) for x in j.get("locationRestrictions") or []]
            jobs.append(Job(
                id=f"himalayas:{j.get('guid') or j.get('applicationLink')}", title=j.get("title") or "",
                company=j.get("companyName") or "", location=", ".join(places) or "Worldwide",
                url=j.get("applicationLink") or "", source=self.name, remote=True,
                job_type=str(j.get("employmentType") or ""),
                salary=salary_text(j.get("minSalary"), j.get("maxSalary"), j.get("currency"), j.get("salaryPeriod")),
                posted=unix_date(j.get("pubDate")),
                tags=tuple(str(t) for t in (j.get("categories") or []) + (j.get("parentCategories") or [])),
                description=strip_html(j.get("description") or j.get("excerpt") or "")[:3000]))
        return jobs


class Jooble(QuerySource):
    """Local jobs. Each Jooble country site has its own key, so `host` must be the site the key came from."""
    name = "Jooble"
    ttl = 3600

    def __init__(self, api_key: str, host: str = "ng.jooble.org"):
        self.api_key, self.host = api_key, host

    def applies(self, query: Query) -> bool:
        return bool(self.api_key and query.terms and (query.city or query.country))

    async def _search(self, http: httpx.AsyncClient, words: str, place: str, country: str) -> list[Job]:
        r = await http.post(f"https://{self.host}/api/{self.api_key}",
                            json={"keywords": words, "location": place, "page": "1", "ResultOnPage": "30"})
        r.raise_for_status()
        jobs = []
        for j in r.json().get("jobs", []):
            where = j.get("location") or ""
            if country and country.lower() not in where.lower():
                where = f"{where}, {country}" if where else country  # it was searched for in that country
            title = strip_html(j.get("title") or "")
            jobs.append(Job(
                id=f"jooble:{j.get('id')}", title=title, company=j.get("company") or "", location=where,
                url=j.get("link") or "", source=self.name, job_type=j.get("type") or "", salary=j.get("salary") or "",
                posted=(j.get("updated") or "")[:10], description=strip_html(j.get("snippet") or ""),
                remote=bool(re.search(r"\bremote\b", f"{title} {where} {j.get('type') or ''}", re.I))))
        return jobs

    async def fetch_for(self, http: httpx.AsyncClient, query: Query) -> list[Job]:
        place = ", ".join(x for x in (query.city, query.country) if x)
        jobs = await self._search(http, query.words, place, query.country)
        if query.city and query.country and len(jobs) < 8:  # few in their city: look across the country
            jobs += await self._search(http, query.words, query.country, query.country)
        if len(jobs) < 5 and len(query.terms) > 1:  # fewer words, more results
            jobs += await self._search(http, query.terms[0], query.country or place, query.country)
        return jobs


class JSearch(QuerySource):
    """Google-for-Jobs listings through RapidAPI. The free plan allows 200 requests a month, so this
    asks at most `daily_limit` times a day and stops when the plan's own counter runs low."""
    name = "JSearch"
    ttl = 12 * 3600
    STOP_AT = 10

    def __init__(self, api_key: str, daily_limit: int = 6):
        self.api_key, self.daily_limit = api_key, daily_limit
        self._day, self._used = "", 0
        self._left: int | None = None

    def applies(self, query: Query) -> bool:
        return bool(self.api_key and query.terms and query.country)

    def _may_ask(self) -> bool:
        today = dt.date.today().isoformat()
        if self._day != today:
            self._day, self._used = today, 0
        if self._used >= self.daily_limit or (self._left is not None and self._left <= self.STOP_AT):
            return False
        self._used += 1
        return True

    async def fetch_for(self, http: httpx.AsyncClient, query: Query) -> list[Job]:
        if not self._may_ask():
            raise RuntimeError("daily limit")  # the board keeps the last result, if any
        place = ", ".join(x for x in (query.city, query.country) if x)
        params = {"query": f"{' '.join(query.terms[:2])} in {place}", "num_pages": "1", "date_posted": "month"}
        if query.country in COUNTRY_CODES:
            params["country"] = COUNTRY_CODES[query.country]
        r = await http.get("https://jsearch.p.rapidapi.com/search-v2", params=params,
                           headers={"x-rapidapi-host": "jsearch.p.rapidapi.com", "x-rapidapi-key": self.api_key})
        left = r.headers.get("X-RateLimit-Requests-Remaining", "")
        if left.isdigit():
            self._left = int(left)
        r.raise_for_status()
        jobs = []
        for j in (r.json().get("data") or {}).get("jobs", []):
            where = ", ".join(dict.fromkeys(x for x in (j.get("job_city"), j.get("job_state"), j.get("job_country")) if x))
            kinds = j.get("job_employment_types") or []
            jobs.append(Job(
                id=f"jsearch:{j.get('job_id')}", title=strip_html(j.get("job_title") or ""),
                company=j.get("employer_name") or "",
                location=where or ("Remote" if j.get("job_is_remote") else ""), url=j.get("job_apply_link") or "",
                source=j.get("job_publisher") or "Google Jobs", remote=bool(j.get("job_is_remote")),
                job_type=", ".join(str(k).replace("_", " ").title() for k in kinds),
                salary=j.get("job_salary_string") or "", posted=(j.get("job_posted_at_datetime_utc") or "")[:10],
                description=strip_html(j.get("job_description") or "")[:3000]))
        return jobs
