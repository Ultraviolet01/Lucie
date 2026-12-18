"""Read a startup's own website before writing to it.

Reads the home page, then up to six of the site's own pages that usually say what a company does
(about, product, customers, team, careers, blog), then follows links from those pages one step further
into the specific products, projects, case studies and posts (a deep read, up to DEEP_PAGES more),
plus the job listing when there is one. Only text the
site itself shows is kept, and it is handed to the model as the sole source of facts about the company.
It can't read pages that need JavaScript, news, funding rounds, LinkedIn or reviews.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from .fetch import SafeFetcher

SECTIONS: list[tuple[str, re.Pattern[str], str | None]] = [
    ("about", re.compile(r"about|company|mission|story|who-we-are|manifesto", re.I), "/about"),
    ("product", re.compile(r"product|platform|solution|feature|how-it-works|services|what-we-do", re.I), None),
    ("customers", re.compile(r"customer|case-stud|clients|success-stor|testimonial|our-work", re.I), None),
    ("team", re.compile(r"team|people|leadership|founders", re.I), None),
    ("careers", re.compile(r"career|jobs|join-us|hiring|work-with-us", re.I), "/careers"),
    ("blog", re.compile(r"blog|news|press|changelog|updates|insights", re.I), "/blog"),
]
USEFUL_LINK = re.compile("|".join(p.pattern for _, p, _ in SECTIONS), re.I)
MAX_CHARS_PER_PAGE, MAX_TOTAL_CHARS = 3000, 20_000
DEEP_PAGES = 6   # how many pages to read one step deeper than the main sections
# Sites that are job boards, application systems or social networks, never the company's own site.
NOT_COMPANY = {"remotive", "arbeitnow", "jooble", "himalayas", "remoteok", "weworkremotely", "linkedin", "indeed",
               "glassdoor", "wellfound", "greenhouse", "lever", "ashbyhq", "workable", "bamboohr", "recruitee",
               "smartrecruiters", "workday", "myworkdayjobs", "twitter", "x", "facebook", "instagram", "youtube",
               "tiktok", "medium", "github", "google", "notion", "typeform", "myjobmag", "ycombinator"}


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "form", "template", "head"}
    KEEP = {"h1", "h2", "h3", "p", "li"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = self.description = ""
        self.blocks: list[str] = []
        self.links: list[tuple[str, str]] = []
        self._skip = 0
        self._in_title = False
        self._buf: list[str] | None = None
        self._href: str | None = None
        self._link_text: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta" and not self.description:
            if (a.get("name") or a.get("property") or "").lower() in ("description", "og:description"):
                self.description = (a.get("content") or "").strip()
        elif tag in self.SKIP:
            self._skip += 1
        if tag == "a" and a.get("href"):
            self._href, self._link_text = a["href"], []
        if tag in self.KEEP and not self._skip:
            self._flush()
            self._buf = []

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join(self._link_text)))
            self._href = None
        if tag in self.KEEP:
            self._flush()

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._href is not None:
            self._link_text.append(data.strip())
        if self._buf is not None and not self._skip:
            self._buf.append(data)

    def _flush(self):
        if self._buf is not None:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if len(text) > 25 and text not in self.blocks:
                self.blocks.append(text)
        self._buf = None


@dataclass
class Page:
    url: str
    section: str   # home, about, product, customers, team, careers, blog or listing
    title: str
    text: str
    links: list[str] = field(default_factory=list)                 # the site's own useful pages
    outside: list[tuple[str, str]] = field(default_factory=list)   # links to other sites, with their text


@dataclass
class Research:
    pages: list[Page] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)

    @property
    def site_pages(self) -> list[Page]:
        return [p for p in self.pages if p.section != "listing"]

    @property
    def text(self) -> str:
        """All pages as one block for the model, cut at a total limit."""
        out, total = [], 0
        for p in self.pages:
            block = f"PAGE ({p.section}): {p.url}\nTITLE: {p.title}\n{p.text}"[:max(0, MAX_TOTAL_CHARS - total)]
            if block:
                out.append(block)
                total += len(block)
        return "\n\n".join(out)

    def read_list(self) -> str:
        return ", ".join(short_url(p.url) for p in self.pages)


def short_url(url: str) -> str:
    parts = urlsplit(url)
    return parts.netloc.removeprefix("www.") + parts.path.rstrip("/")


def parse_page(url: str, html: str) -> Page | None:
    parser = _Text()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # broken HTML must never break the bot
        return None
    text = "\n".join(x for x in [parser.description, *parser.blocks] if x)[:MAX_CHARS_PER_PAGE]
    if not text.strip():
        return None
    here = urlsplit(url).hostname
    absolute = [(urljoin(url, href), label) for href, label in parser.links]
    return Page(
        url=url, section="", title=re.sub(r"\s+", " ", parser.title).strip(), text=text,
        links=[u for (u, label), (href, _) in zip(absolute, parser.links) if USEFUL_LINK.search(href + " " + label)],
        outside=[(u, label) for u, label in absolute if urlsplit(u).scheme in ("http", "https") and urlsplit(u).hostname != here])


class Researcher:
    def __init__(self, fetcher: SafeFetcher):
        self.fetcher = fetcher

    async def _page(self, url: str) -> Page | None:
        got = await self.fetcher.get(url)
        return parse_page(got.url, got.html) if got else None

    async def read(self, site: str | None, listing: str | None = None) -> Research:
        out = Research()
        if site:
            home = await self._page(site)
            if home is None:
                out.failed.append(site)
            else:
                home.section = "home"
                out.pages.append(home)
                sections = await self._sections(home)
                out.pages += sections
                out.pages += await self._deeper(home, sections)
        if listing and (page := await self._page(listing)):
            page.section = "listing"
            out.pages.append(page)
        return out

    async def _sections(self, home: Page) -> list[Page]:
        host = urlsplit(home.url).hostname
        root = f"{urlsplit(home.url).scheme}://{urlsplit(home.url).netloc}"
        seen = {home.url.split("#")[0].rstrip("/")}
        picks: list[tuple[str, str]] = []
        for name, pattern, fallback in SECTIONS:
            choice = next((c for c in (link.split("#")[0].rstrip("/") for link in home.links)
                           if urlsplit(c).hostname == host and c not in seen and pattern.search(urlsplit(c).path)), None)
            choice = choice or (root + fallback if fallback and root + fallback not in seen else None)
            if choice:
                seen.add(choice)
                picks.append((name, choice))
        pages = await asyncio.gather(*(self._page(url) for _, url in picks))
        out = []
        for (name, _), page in zip(picks, pages):
            if page and urlsplit(page.url).hostname == host and page.url.rstrip("/") != home.url.rstrip("/"):
                page.section = name
                out.append(page)
        return out

    async def _deeper(self, home: Page, sections: list[Page]) -> list[Page]:
        """One step further: the specific product, project, case-study and post pages the section pages link to.
        Same site only, never a page already read, and the most specific (deepest) addresses first."""
        host = urlsplit(home.url).hostname
        seen = {p.url.split("#")[0].rstrip("/") for p in [home, *sections]}
        candidates: list[tuple[int, int, str, str]] = []   # (-depth, order, url, parent section)
        order = 0
        for parent in sections:
            for link in parent.links:
                clean = link.split("#")[0].split("?")[0].rstrip("/")
                path = urlsplit(clean).path
                if (urlsplit(clean).hostname != host or clean in seen or not path.strip("/")
                        or re.search(r"\.(?:png|jpe?g|gif|svg|pdf|zip|css|js)$", path, re.I)):
                    continue
                seen.add(clean)
                candidates.append((-path.strip("/").count("/"), order, clean, parent.section))
                order += 1
        picks = [c for c in sorted(candidates)[:DEEP_PAGES]]
        pages = await asyncio.gather(*(self._page(c[2]) for c in picks))
        out = []
        for (_, _, _, parent), page in zip(picks, pages):
            if page and urlsplit(page.url).hostname == host and page.url.split("#")[0].rstrip("/") not in {
                    p.url.split("#")[0].rstrip("/") for p in [home, *sections]}:
                page.section = f"{parent} detail"
                out.append(page)
        return out

    async def find_site(self, company: str, description: str = "", listing_url: str = "") -> str | None:
        """The company's own website, from the listing text or the listing page. None when unsure:
        a link counts only when its name matches the company's, and never when it is a job board."""
        slug = re.sub(r"[^a-z0-9]", "", re.sub(
            r"\b(?:inc|ltd|llc|limited|gmbh|corp|co|technologies|technology|labs|hq|group)\b", "", company.lower()))
        if len(slug) < 3:
            return None

        def pick(urls: list[str]) -> str | None:
            for url in urls:
                host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
                label = re.sub(r"[^a-z0-9]", "", host.split(".")[0])
                if host and label not in NOT_COMPANY and label and (
                        label == slug or label.startswith(slug) or (len(label) >= 4 and slug.startswith(label))):
                    return f"https://{host}"
            return None

        from ..rules import links_in
        found = pick([u if u.startswith("http") else "https://" + u for u in links_in(description)])
        if found or not listing_url:
            return found
        page = await self._page(listing_url)
        return pick([u for u, _ in page.outside]) if page else None
