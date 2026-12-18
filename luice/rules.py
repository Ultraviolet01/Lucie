"""Checks run on everything Luice writes for a user (proposals, emails), after the model answers.

A prompt can be ignored, so these rules are enforced in code:
- no em or en dashes
- no web or email addresses except ones Luice was given
- optional words that must never appear (set LUICE_FORBIDDEN_WORDS)
- the user's portfolio link is included when they have one
"""
from __future__ import annotations

import re

LINK_RE = re.compile(
    r"https?://[^\s<>\"')]+|www\.[^\s<>\"')]+|"
    r"\b(?:[a-z0-9-]+\.)+(?:com|io|co|ai|app|dev|org|net|tech|xyz|me|africa|ng|uk|de|info|site|online|page|link)\b(?:/[^\s<>\"')]*)?",
    re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def links_in(text: str) -> list[str]:
    """Web addresses in text, without trailing punctuation. Email addresses are not included."""
    found = []
    for m in LINK_RE.finditer(text or ""):
        if text[max(0, m.start() - 1):m.start()] == "@":
            continue  # the domain part of an email address
        found.append(m.group(0).rstrip(".,;:!?"))
    return found


def clean_dashes(text: str) -> str:
    text = re.sub(r"(\d)\s*[\u2013\u2014]\s*(\d)", r"\1-\2", text)   # 2019-2021 keeps a hyphen
    text = re.sub(r"\s*[\u2013\u2014\u2015]\s*", ", ", text)
    text = re.sub(r"(?<=\S) +- +(?=\S)", ", ", text)               # "word - word" used as a dash
    text = re.sub(r",\s*,", ",", text)
    return re.sub(r",\s*([.!?;:])", r"\1", text)


def _key(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", url.lower()).rstrip("/.")


def remove_unknown_links(text: str, allowed: list[str], known_text: str = "") -> str:
    """Delete web addresses not in `allowed`, and email addresses not found in `known_text`."""
    ok = {_key(u) for u in allowed if u}
    for m in reversed([m for m in LINK_RE.finditer(text) if text[max(0, m.start() - 1):m.start()] != "@"]):
        raw = m.group(0).rstrip(".,;:!?")
        if _key(raw) not in ok:
            text = text[:m.start()] + text[m.start() + len(raw):]
    for address in set(EMAIL_RE.findall(text)):
        if address.lower() not in known_text.lower():
            text = text.replace(address, "the right contact")
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)
    return re.sub(r"[ \t]{2,}", " ", text)


def forbidden_pattern(words: list[str]) -> re.Pattern[str] | None:
    words = [w.strip() for w in words if w.strip()]
    if not words:
        return None
    return re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b", re.I)


def drop_sentences_with(text: str, pattern: re.Pattern[str] | None) -> str:
    """Last resort: remove each sentence that still contains a forbidden word."""
    if pattern is None:
        return text
    lines = []
    for line in text.split("\n"):
        if not pattern.search(line):
            lines.append(line)
            continue
        kept = [s for s in re.split(r"(?<=[.!?])\s+", line) if not pattern.search(s)]
        if kept:
            lines.append(" ".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def with_portfolio(text: str, portfolio: str | None) -> str:
    """Add the portfolio link before any 'Tips:' section when the model left it out."""
    if not portfolio or _key(portfolio) in _key(text):
        return text
    body, sep, tips = text.partition("\nTips:")
    return body.rstrip() + f"\n\nYou can see my work here: {portfolio}" + (sep + tips if sep else "")


def enforce(text: str, *, allowed_links: list[str], known_text: str = "", portfolio: str | None = None,
            forbidden: re.Pattern[str] | None = None) -> str:
    """All the rules, in order."""
    text = clean_dashes(text)
    text = remove_unknown_links(text, [portfolio or "", *allowed_links], known_text)
    text = drop_sentences_with(text, forbidden)
    return with_portfolio(text, portfolio).strip()
