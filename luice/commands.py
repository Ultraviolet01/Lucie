"""Tell a command from ordinary conversation.

A message is a command when it starts with "/", or when it is short and its first word is a command word
("find", "daily 08:00", "applied 1 3"). A longer message that merely starts with a command word, like
"update on my application?" or "email me when you find something", is conversation, not a command.
"""
from __future__ import annotations

import re

SLASH_ONLY = {"cv", "funded", "funding", "upskill", "update", "remember", "add", "more", "apply", "cover", "jobs", "search", "opportunities", "tz", "cold",
              "coldemail", "mail", "applications", "restart", "stop", "done", "quit", "exit"}
PLAIN = {"startups", "skills", "cvtips", "last", "find", "profile", "proposal", "email", "applied", "daily", "practice", "portfolio", "timezone", "privacy",
         "reset", "help", "menu", "start", "end", "cancel", "hi", "hello", "hey"}
ALIASES = {"cv": "cvtips", "funded": "startups", "funding": "startups", "upskill": "skills", "relist": "last", "jobs": "find", "search": "find", "opportunities": "find", "cover": "proposal", "apply": "proposal",
           "cold": "email", "coldemail": "email", "mail": "email", "applications": "applied", "tz": "timezone",
           "remember": "update", "add": "update", "restart": "start", "stop": "end", "done": "end",
           "quit": "end", "exit": "end"}
MAX_PLAIN_WORDS = 7

# What the Telegram buttons send (the label without its emoji).
BUTTONS = {"find jobs": "find", "my profile": "profile", "practice interview": "practice interview",
           "daily updates": "daily", "help": "help"}
BUTTON_ROWS = [["🔍 Find jobs", "👤 My profile"], ["🎤 Practice interview", "⏰ Daily updates"], ["❓ Help"]]

FORGET_ME = re.compile(r"^/?forget\s+me\b[\s!.,]*(?:please\s*)?(confirm)?[\s!.]*$", re.I)


def button_text(text: str) -> str | None:
    """'🔍 Find jobs' -> 'find'. None if the text isn't a button label."""
    return BUTTONS.get(re.sub(r"^[^A-Za-z]+", "", text or "").strip().lower())


def parse(text: str) -> tuple[str, str] | None:
    """(command, argument) or None when the message is conversation."""
    text = (text or "").strip()
    if forget := FORGET_ME.match(text):
        return "reset", "confirm" if forget.group(1) else ""
    if re.fullmatch(r"/reset_confirm(?:@\w+)?", text, re.I):
        return "reset", "confirm"  # the tappable link in the reset question
    if button := button_text(text):
        text = button
    slash = text.startswith("/")
    first, _, arg = text.lstrip("/").partition(" ")
    first = first.lower().split("@")[0]  # Telegram adds @botname in groups
    arg = arg.strip()
    if first == "no" and arg.lower() == "portfolio":
        return "portfolio", "none"
    if first == "find" and re.fullmatch(r"more|next(?: jobs?)?", arg, re.I):
        return "find", "more"
    if first == "last" and arg and not re.fullmatch(r"(?:jobs?|list|search|results?)", arg, re.I):
        return None
    if first == "more" and not arg:
        return "find", "more"
    if first not in PLAIN and not (slash and first in SLASH_ONLY):
        return None
    if first in ("skills", "cvtips") and arg and not slash:
        return None  # "skills I have are excel and python" is conversation
    if first in ("hi", "hello", "hey") and arg:
        return None  # "hello world" is conversation; only a bare greeting is handled here
    if not slash and (len(text.split()) > MAX_PLAIN_WORDS or "\n" in text or text.endswith("?")):
        return None
    return ALIASES.get(first, first), arg


LAST_LIST = re.compile(r"\b(?:which|what|show|send|see|repeat|resend)\b.*\b(?:jobs?|list)\b.*"
                       r"\b(?:last|again|before|earlier|showed|sent|gave)\b|\blast (?:jobs?|list)\b", re.I)


def asks_for_last_list(text: str) -> bool:
    """"which jobs did you show me last?": a question about the previous list, not a request for a new search."""
    return len(text) < 120 and bool(LAST_LIST.search(text))
