"""Remote-job feeds that need no key: Remote OK, Jobicy, We Work Remotely and MyJobMag.

Each board asks to be credited and linked, so every Job keeps the board's own listing link and name.
"""
from __future__ import annotations

import email.utils
import html
import time
import xml.etree.ElementTree as ET
from typing import Any

import httpx

from .model import Job, strip_html
from .sources import Query, QuerySource, Source


def salary_text(low: Any, high: Any, currency: Any = "", period: Any = "") -> str:
    """'USD 40,000 - 60,000 a year' from whatever parts a board gives; '' when it gives no amount."""
    amounts = [f"{int(v):,}" for v in (low, high) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0]
    if not amounts:
        return ""
    per = {"annual": "year", "yearly": "year", "monthly": "month", "hourly": "hour"}.get(str(period or "").lower(), str(period or ""))
    return " ".join(x for x in (str(currency or ""), " - ".join(dict.fromkeys(amounts)), f"a {per}" if per else "") if x)


def parse_xml(data: bytes) -> ET.Element:
    """Parse a feed, refusing any document that declares entities (they can be used to blow up memory)."""
    if b"<!ENTITY" in data.upper():  # entities are the only way to make a small file expand a lot
        raise ValueError("feed declares entities")
    return ET.fromstring(data)


def rss_date(text: str) -> str:
    try:
        return email.utils.parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError):
        return ""


def unix_date(value: Any, scale: int = 1) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(value / scale)) if isinstance(value, (int, float)) else ""


class RemoteOK(Source):
    name = "Remote OK"

    async def fetch(self, http: httpx.AsyncClient) -> list[Job]:
        r = await http.get("https://remoteok.com/api")
        r.raise_for_status()
        # The first element of the feed is a legal notice, not a job.
        return [Job(
            id=f"remoteok:{j['id']}", title=j["position"], company=j.get("company") or "",
            location=j.get("location") or "Worldwide", url=j.get("url") or "", source=self.name, remote=True,
            salary=salary_text(j.get("salary_min"), j.get("salary_max"), "USD", "year"),
            posted=(j.get("date") or "")[:10], tags=tuple(str(t) for t in j.get("tags") or []),
            description=strip_html(j.get("description") or "")[:3000],
        ) for j in r.json() if isinstance(j, dict) and j.get("id") and j.get("position")]


class Jobicy(Source):
    name = "Jobicy"

    async def fetch(self, http: httpx.AsyncClient) -> list[Job]:
        r = await http.get("https://jobicy.com/api/jobs", params={"count": 100})
        r.raise_for_status()
        as_list = lambda v: v if isinstance(v, list) else [v] if v else []  # noqa: E731
        return [Job(
            id=f"jobicy:{j.get('id')}", title=html.unescape(j.get("jobTitle") or ""),
            company=html.unescape(j.get("companyName") or ""), location=j.get("jobGeo") or "Anywhere",
            url=j.get("url") or "", source=self.name, remote=True,
            job_type=", ".join(str(k) for k in as_list(j.get("jobType"))),
            salary=salary_text(j.get("salaryMin"), j.get("salaryMax"), j.get("salaryCurrency"), j.get("salaryPeriod")),
            posted=str(j.get("pubDate") or "")[:10],
            tags=tuple(html.unescape(str(t)) for t in as_list(j.get("jobIndustry")) + as_list(j.get("jobLevel"))),
            description=strip_html(j.get("jobDescription") or j.get("jobExcerpt") or "")[:3000],
        ) for j in r.json().get("jobs", [])]


class WeWorkRemotely(Source):
    name = "We Work Remotely"

    async def fetch(self, http: httpx.AsyncClient) -> list[Job]:
        r = await http.get("https://weworkremotely.com/remote-jobs.rss")
        r.raise_for_status()
        jobs = []
        for item in parse_xml(r.content).iter("item"):
            def text(tag: str) -> str:
                return (item.findtext(tag) or "").strip()
            company, sep, title = text("title").partition(": ")
            if not sep:
                company, title = "", text("title")
            link = text("link") or text("guid")
            jobs.append(Job(
                id=f"wwr:{text('guid') or link}", title=title, company=company, location=text("region") or "Remote",
                url=link, source=self.name, remote=True, job_type=text("type"), posted=rss_date(text("pubDate")),
                tags=tuple(t for t in (text("category"), text("skills")) if t),
                description=strip_html(text("description"))[:3000]))
        return jobs


class MyJobMag(QuerySource):
    """Nigerian jobs. Only worth asking for people who are in Nigeria."""
    name = "MyJobMag"
    ttl = 3600

    def applies(self, query: Query) -> bool:
        return query.country == "Nigeria"

    def cache_key(self, query: Query) -> str:
        return self.key  # the same feed for everyone it applies to

    async def fetch_for(self, http: httpx.AsyncClient, query: Query) -> list[Job]:
        r = await http.get("https://www.myjobmag.com/jobsxml.xml")
        r.raise_for_status()
        jobs = []
        for item in parse_xml(r.content).iter("item"):
            def text(tag: str) -> str:
                return (item.findtext(tag) or "").strip()
            title, sep, company = html.unescape(text("title")).rpartition(" at ")
            if not sep:
                title, company = html.unescape(text("title")), ""
            link = text("link") or text("guid")
            jobs.append(Job(
                id=f"myjobmag:{text('guid') or link}", title=title, company=company, location="Nigeria", url=link,
                source=self.name, posted=rss_date(text("pubDate")),
                tags=tuple(t for t in (text("industry"),) if t), description=strip_html(text("description"))[:3000]))
        return jobs
