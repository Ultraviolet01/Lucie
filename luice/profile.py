"""What Lucie knows about a person, and how new facts are folded in.

A profile is a plain dict. Only the fields below are ever kept, so a model reply or a user message
can't add arbitrary keys. Lists (skills, roles) grow without duplicates; other fields are replaced.
"""
from __future__ import annotations

import re
from typing import Any

TEXT_FIELDS = ("name", "background", "experience_level", "experience", "location", "goals")
LIST_FIELDS = ("skills", "roles", "job_types", "keywords", "notes")
FLAG_FIELDS = ("remote_ok", "portfolio_declined")
LINK_FIELDS = ("portfolio",)  # set only from text the user wrote, never from a model
FIELDS = TEXT_FIELDS + LIST_FIELDS + FLAG_FIELDS + LINK_FIELDS
MAX_LIST_ITEMS = 40
MAX_TEXT = 600


def _text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value)).strip()[:MAX_TEXT]


def merge(profile: dict[str, Any], updates: dict[str, Any], *, allow_links: bool = False) -> dict[str, Any]:
    """A new profile with `updates` applied. Empty values are ignored. Links are ignored unless the
    caller says they came from the user (`allow_links=True`)."""
    out = dict(profile)
    for key, value in (updates or {}).items():
        if key not in FIELDS or value in (None, "", [], {}):
            continue
        if key in LINK_FIELDS:
            if allow_links and isinstance(value, str):
                out[key] = value.strip()
        elif key in FLAG_FIELDS:
            if isinstance(value, bool):
                out[key] = value
        elif key in LIST_FIELDS:
            items = value if isinstance(value, list) else [value]
            have = list(out.get(key) or [])
            seen = {str(h).lower() for h in have}
            for item in items:
                item = _text(item)
                if item and item.lower() not in seen:
                    have.append(item)
                    seen.add(item.lower())
            out[key] = have[-MAX_LIST_ITEMS:]
        else:
            if _text(value):
                out[key] = _text(value)
    return out


def brief(profile: dict[str, Any]) -> str:
    """The profile as short lines of text, for putting in a prompt."""
    labels = {"roles": "wanted roles", "job_types": "kinds of work wanted", "remote_ok": "open to remote"}
    lines = []
    for key in TEXT_FIELDS + LIST_FIELDS[:3] + ("remote_ok",):
        value = profile.get(key)
        if value in (None, "", []):
            continue
        shown = ", ".join(map(str, value)) if isinstance(value, list) else value
        if isinstance(value, bool):
            shown = "yes" if value else "no"
        lines.append(f"{labels.get(key, key.replace('_', ' '))}: {shown}")
    return "\n".join(lines) or "(nothing known yet)"


COUNTRIES = {
    "nigeria": "Nigeria", "ghana": "Ghana", "kenya": "Kenya", "south africa": "South Africa",
    "uganda": "Uganda", "tanzania": "Tanzania", "rwanda": "Rwanda", "egypt": "Egypt",
    "united kingdom": "United Kingdom", "uk": "United Kingdom", "england": "United Kingdom",
    "united states": "United States", "usa": "United States", "us": "United States",
    "canada": "Canada", "germany": "Germany", "france": "France", "india": "India",
    "australia": "Australia", "ireland": "Ireland", "netherlands": "Netherlands",
}


def country_of(text: str) -> str:
    return COUNTRIES.get(re.sub(r"[^a-z ]", "", (text or "").lower()).strip(), "")


def parse_place(answer: str) -> tuple[str, str]:
    """(city, country) from a free answer: 'Ilorin, Nigeria, yes remote' -> ('Ilorin', 'Nigeria'),
    'I live in Accra Ghana' -> ('Accra', 'Ghana'). Either part is '' when it isn't given."""
    text = re.sub(r"^\s*(?:i'?m|i am|i live|based)?\s*(?:in|at)?\s+", "", answer or "", flags=re.I)
    parts = [p.strip(" .!") for p in re.split(r"[,\n]", text) if p.strip(" .!")]
    parts = [p for p in parts if not re.search(r"\b(?:remote|yes|no|not|open)\b", p, re.I)]
    if not parts:
        return "", ""
    if country_of(parts[-1]):
        return (parts[0] if len(parts) > 1 else ""), country_of(parts[-1])
    words = parts[-1].split()  # "Accra Ghana": a country at the end of one phrase
    for n in (3, 2, 1):
        if len(words) > n and country_of(" ".join(words[-n:])):
            return " ".join(words[:-n]), country_of(" ".join(words[-n:]))
    return parts[0], ""


def remote_preference(answer: str) -> bool | None:
    """True/False when the answer clearly says yes/no to remote work, else None (not stated).
    Wanting remote work as well as local work ("remote and also on-site") counts as open to remote."""
    low = (answer or "").lower()
    if re.search(r"\b(?:no remote|not (?:open|keen|interested)[^,.]*remote|(?:don'?t|do not|dont) (?:want|like|need)[^,.]*remote"
                 r"|(?:no|not|never)[^,.]{0,20}\bremote|on-?site only|only on-?site|prefer on-?site)\b", low):
        return False
    if re.search(r"\bremote\b", low):
        return True
    return None


PORTFOLIO_HOSTS = re.compile(r"github\.com|github\.io|gitlab\.com|behance\.net|dribbble\.com|vercel\.app|netlify\.app|"
                             r"notion\.site|figma\.com|carrd\.co|wixsite\.com|framer\.|webflow\.io|about\.me|"
                             r"substack\.com|hashnode\.dev|kaggle\.com", re.I)
SOCIAL = re.compile(r"linkedin\.com|facebook\.com|instagram\.com|twitter\.com|(?:^|[/.])x\.com|tiktok\.com|wa\.me|"
                    r"whatsapp\.com|t\.me|youtube\.com", re.I)


def find_portfolio(text: str) -> str | None:
    """A portfolio-style link the person wrote themselves (in a CV or message): GitHub, Behance, a hosted site,
    or a link on a line that says portfolio or website. Never a social profile, never anything invented."""
    from .rules import links_in
    lines = (text or "").split("\n")
    for by_host in (True, False):
        for line in lines:
            for url in links_in(line):
                if SOCIAL.search(url):
                    continue
                if by_host and PORTFOLIO_HOSTS.search(url):
                    return url if url.startswith("http") else "https://" + url
                if not by_host and re.search(r"portfolio|website|personal site|my site|my work", line, re.I):
                    return url if url.startswith("http") else "https://" + url
    return None
