"""Turn Lucie's plain text (with **bold** headings) into messages a chat app accepts."""
from __future__ import annotations

import html
import re

LIMIT = 4096
CHUNK = 4000  # leaves room: escaping makes text longer, so the limit is checked on the escaped text

BOLD = re.compile(r"\*\*([^*\n]+)\*\*")


def to_html(text: str) -> str:
    """Escape everything, then turn **x** into <b>x</b>. Order matters: the other way round, text from a
    job listing could inject tags."""
    return BOLD.sub(lambda m: f"<b>{m.group(1)}</b>", html.escape(text, quote=False))


def split(text: str, limit: int = CHUNK) -> list[str]:
    """Pieces of the plain text whose escaped, formatted form fits one message. Cuts at blank lines,
    then at line ends, then at spaces, and only as a last resort in the middle of a word."""
    def fits(piece: str) -> bool:
        return len(to_html(piece)) <= limit

    out: list[str] = []
    rest = text.strip()
    while rest:
        if fits(rest):
            out.append(rest)
            break
        cut = len(rest)
        while cut > 1 and not fits(rest[:cut]):
            cut = max(1, int(cut * 0.9)) if cut > 200 else cut - 1
        head = rest[:cut]
        for mark in ("\n\n", "\n", " "):
            at = head.rfind(mark)
            if at > cut * 0.4:
                head, cut = rest[:at], at
                break
        out.append(head.strip())
        rest = rest[cut:].strip()
    return [p for p in out if p]


def messages(replies: list[str]) -> list[str]:
    """Each reply as one or more HTML messages."""
    return [to_html(piece) for reply in replies for piece in split(reply)]
