"""Startups that just announced bootstrapping, pre-seed or seed funding, read from the news feeds that report it.

An article is kept only when its headline or opening says pre-seed, seed or bootstrapped, does not say it is a
later round, and is dated inside the window. The link is always the article's own. Funding news is not a job
listing, so each item is a `Job` only to share the numbering ("email 2") with the job search.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

import httpx

from .feeds import parse_xml, rss_date
from .model import Job, strip_html
from .sources import Source

DEFAULT_FEEDS = ("TechCrunch startups|https://techcrunch.com/category/startups/feed/,"
                 "TechCrunch venture|https://techcrunch.com/category/venture/feed/,"
                 "TechCabal funding|https://techcabal.com/category/funding/feed/,"
                 "Tech.eu|https://tech.eu/feed/")
WINDOW_DAYS = 5

STAGE = re.compile(r"\b(pre[- ]?seed|seed(?:[- ](?:round|funding|stage|investment|capital))?|bootstrapp(?:ed|ing))\b", re.I)
LATER = re.compile(r"\bseries\s+[a-z]\b|\bgrowth (?:round|equity)\b|\bipo\b|\bacquir\w+|\bmerger\b", re.I)
VERB = re.compile(r"\b(?:raises?|raised|secures?|secured|lands?|landed|closes?|closed|bags?|bagged|nabs|snags|gets|"
                  r"announces?|unveils?|launche[sd]?|receives?|wins|scores|picks up|completes?|banks|pockets|"
                  r"is bootstrapp\w+|bootstrapp\w+|emerges|debuts?|backed|kicks off|opens)\b", re.I)
MONEY = re.compile(r"(?:[$€£₦]|USD |EUR |GBP |NGN )\s?\d[\d,.]*\s?(?:k|m|mn|bn|b|million|billion|thousand)?\b", re.I)
FUND = re.compile(r"\bfunds?\b|\b(?:ventures?|capital|investors?|vc|partners|accelerator)\b", re.I)   # an investor, not a startup
PREFIX = re.compile(r"^(?:exclusive|breaking|funding|just in|report|update|watch)\s*[:\-|]\s*", re.I)


def stage_of(text: str) -> str:
    m = STAGE.search(text)
    if not m:
        return ""
    word = m.group(1).lower()
    return "Pre-seed" if word.startswith("pre") else "Bootstrapped" if word.startswith("bootstrap") else "Seed"


def company_of(title: str) -> str:
    """'Acme raises $1M pre-seed' -> 'Acme'. '' when the headline does not start with a company name."""
    title = PREFIX.sub("", re.sub(r"\s+", " ", title or "").strip())
    m = VERB.search(title)
    name = (title[:m.start()] if m else "").strip(" ,:;-\u2013\u2014|\"'\u2018\u2019\u201c\u201d")
    name = re.sub(r"^(?:the\s+)?(?:[\w.]+-based\s+)?(?:[A-Za-z]+\s+)?(?:startup|company|fintech|healthtech|edtech|agritech|proptech)\s+", "", name, flags=re.I)
    name = re.sub(r"^(?:the\s+)?[\w.]+-based\s+", "", name, flags=re.I)
    if not (2 <= len(name) <= 50) or len(name.split()) > 5 or name.lower().startswith(("how ", "why ", "what ", "this ", "these ")):
        return ""
    return name


def item_to_job(title: str, link: str, summary: str, published: str, source: str, stage_text: str = "") -> Job | None:
    text = f"{title}. {summary[:400]}"
    stage = stage_of(f"{title}. {summary[:400]}")
    if not stage or LATER.search(title) or LATER.search(summary[:300]) or not published:
        return None
    company = company_of(title)
    if not company or FUND.search(company) or FUND.search(title.split(" to ")[0]):
        return None
    money = MONEY.search(text)
    label = stage + (f", {money.group(0).strip()}" if money else "")
    return Job(id="funding:" + re.sub(r"\W+", "-", link.lower())[-90:], title=label, company=company, location="",
               url=link, source=source, job_type=stage, posted=published, tags=(stage,),
               description=strip_html(summary)[:600])


class FundingFeed(Source):
    ttl = 30 * 60

    def __init__(self, name: str, url: str):
        self.name, self.url = name, url

    @property
    def key(self) -> str:
        return f"funding:{self.url}"

    async def fetch(self, http: httpx.AsyncClient) -> list[Job]:
        r = await http.get(self.url, follow_redirects=True,
                           headers={"Accept": "application/rss+xml, application/xml, text/xml"})
        r.raise_for_status()
        if len(r.content) > 3_000_000:
            raise ValueError("feed too large")
        root, out = parse_xml(r.content), []
        for item in root.iter("item"):
            get = lambda tag: (item.findtext(tag) or "").strip()  # noqa: E731
            summary = get("description") or get("{http://purl.org/rss/1.0/modules/content/}encoded")
            job = item_to_job(strip_html(get("title")), get("link"), summary, rss_date(get("pubDate")), self.name)
            if job:
                out.append(job)
        return out


def parse_feeds(text: str) -> list[FundingFeed]:
    """'Name|https://…/feed, Other|https://…' -> feeds. Entries without a web address are skipped."""
    feeds = []
    for item in text.split(","):
        name, _, url = item.strip().rpartition("|")
        if url.startswith("https://") and name:
            feeds.append(FundingFeed(name.strip()[:40], url.strip()))
    return feeds


def within(job: Job, days: int = WINDOW_DAYS, today: date | None = None) -> bool:
    try:
        posted = date.fromisoformat(job.posted[:10])
    except ValueError:
        return False   # an undated article can't be shown as "this week's"
    today = today or date.today()
    return today - timedelta(days=days) <= posted <= today + timedelta(days=1)
