"""Hacker News "Ask HN: Who is hiring?", read through the free HN Search API.

Each top-level comment of the monthly thread is one company's post. Posts that don't open with a
line like "Acme | Backend Engineer | Remote (EU) | Full-time" can't be read as a job and are skipped.
The link is the comment on Hacker News.
"""
from __future__ import annotations

import re
import time
from typing import Any

import httpx

from .model import Job, strip_html
from .sources import Source

API = "https://hn.algolia.com/api/v1/search_by_date"
ROLE_WORDS = ("engineer", "developer", "designer", "manager", "analyst", "scientist", "intern", "lead", "writer",
              "marketer", "marketing", "sales", "support", "product", "devops", "sre", "architect", "researcher",
              "specialist", "consultant", "associate", "coordinator", "head of", "founding")
PLACE_WORDS = ("remote", "onsite", "on-site", "on site", "hybrid", "in office")


def post_to_job(comment: dict[str, Any]) -> Job | None:
    raw = comment.get("comment_text") or ""
    first = strip_html(re.split(r"<p>|<br\s*/?>|\n", raw, maxsplit=1)[0])
    parts = [p.strip() for p in first.split("|") if p.strip()]
    object_id = str(comment.get("objectID") or "")
    if len(parts) < 2 or not object_id.isdigit():
        return None
    company, rest = re.sub(r"\s*\(.*?\)\s*$", "", parts[0])[:80], parts[1:]
    places = [p for p in rest if any(w in p.lower() for w in PLACE_WORDS)]
    title = next((p for p in rest if any(re.search(rf"\b{re.escape(w)}\b", p.lower()) for w in ROLE_WORDS)), "") \
        or next((p for p in rest if p not in places and not p.lower().startswith("http")), "")
    if not title:
        return None
    low = first.lower()
    made = comment.get("created_at_i")
    return Job(
        id=f"hn:{object_id}", title=title[:140], company=company, location=", ".join(places)[:140] or "See post",
        url=f"https://news.ycombinator.com/item?id={object_id}", source="Hacker News: Who is hiring",
        remote="remote" in low and not re.search(r"\b(?:no|not) remote\b", low),
        job_type=next((p for p in rest if re.search(r"full[- ]?time|part[- ]?time|contract|intern", p, re.I)), ""),
        posted=time.strftime("%Y-%m-%d", time.gmtime(made)) if isinstance(made, (int, float)) else "",
        description=strip_html(raw)[:3000])


class HackerNewsHiring(Source):
    name = "Hacker News: Who is hiring"

    async def fetch(self, http: httpx.AsyncClient) -> list[Job]:
        r = await http.get(API, params={"tags": "story,author_whoishiring", "hitsPerPage": 10})
        r.raise_for_status()
        story = next((h for h in r.json().get("hits", [])
                      if (h.get("title") or "").lower().startswith("ask hn: who is hiring")), None)
        if not story:
            return []
        story_id = str(story.get("objectID"))
        comments: list[dict[str, Any]] = []
        for page in range(3):  # a month's thread can pass 1,000 comments
            r = await http.get(API, params={"tags": f"comment,story_{story_id}", "hitsPerPage": 1000, "page": page})
            r.raise_for_status()
            data = r.json()
            comments += data.get("hits", [])
            if page + 1 >= int(data.get("nbPages") or 1):
                break
        jobs = (post_to_job(c) for c in comments if str(c.get("parent_id")) == story_id)  # replies are not posts
        return [j for j in jobs if j]
