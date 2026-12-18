"""A cold email to a startup, written from what Lucie read on the startup's own website.

Steps: study the research against the person's profile (a brief), show that brief to the person,
then write the email from it. With nothing real to say about the company, Lucie refuses rather than invent.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..chat import ChatError
from ..profile import brief as profile_brief
from ..research.pages import Research, short_url
from ..rules import clean_dashes, remove_unknown_links
from . import prompts
from .documents import Writer


def _strings(value: Any, count: int, size: int = 220) -> list[str]:
    if not isinstance(value, list):
        return []
    return [re.sub(r"\s+", " ", v).strip()[:size] for v in value if isinstance(v, str) and v.strip()][:count]


def clean_brief(data: dict[str, Any], known_text: str) -> dict[str, Any]:
    """Keep only well-formed parts of the model's brief, without links or addresses Lucie didn't read."""
    if not isinstance(data, dict):
        return {}
    one = lambda v, n: re.sub(r"\s+", " ", str(v or "")).strip()[:n]  # noqa: E731
    out: dict[str, Any] = {"what_they_do": one(data.get("what_they_do"), 300), "project": one(data.get("project"), 450),
                           "details": _strings(data.get("details"), 6),
                           "needs": _strings(data.get("needs"), 3), "hooks": _strings(data.get("hooks"), 2),
                           "gaps": _strings(data.get("gaps"), 2), "matches": [], "contact": ""}
    for m in data.get("matches") if isinstance(data.get("matches"), list) else []:
        if isinstance(m, dict) and m.get("they_need") and m.get("you_have") and len(out["matches"]) < 3:
            out["matches"].append({"they_need": one(m["they_need"], 200), "you_have": one(m["you_have"], 200)})
    contact = one(data.get("contact"), 160)
    addresses = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", contact)
    if contact and all(a.lower() in known_text.lower() for a in addresses):
        out["contact"] = contact
    for key in ("what_they_do", "project", "details", "needs", "hooks", "gaps"):
        out[key] = (remove_unknown_links(out[key], [], known_text) if isinstance(out[key], str)
                    else [remove_unknown_links(v, [], known_text) for v in out[key]])
    return out if any(out[k] for k in ("what_they_do", "project", "details", "needs", "matches")) else {}


def brief_for_writer(b: dict[str, Any]) -> str:
    if not b:
        return "(none: work from the company research)"
    lines = [f"What they do: {b['what_they_do']}"] if b.get("what_they_do") else []
    if b.get("project"):
        lines.append(f"Project: {b['project']}")
    for key, label in (("details", "Detail"), ("needs", "They need"), ("hooks", "Hook")):
        lines += [f"{label}: {v}" for v in b.get(key, [])]
    lines += [f"Match: they need {m['they_need']}; the person has {m['you_have']}" for m in b.get("matches", [])]
    if b.get("contact"):
        lines.append(f"Who to address: {b['contact']}")
    return "\n".join(lines)


def brief_for_person(b: dict[str, Any], company: str, pages: int) -> str:
    """What Lucie learned about the startup and how the person's CV fits, shown before the email."""
    if not b:
        return ""
    lines = [f"What I learned about {company}" + (f" from {pages} page{'s' if pages != 1 else ''} of their site:"
                                                   if pages else " from the job listing:")]
    if b.get("what_they_do"):
        lines.append(b["what_they_do"])
    if b.get("project"):
        lines += ["", "The project: " + b["project"]]
    lines += [f"- {v}" for v in b.get("details", [])[:4]]
    if b.get("needs"):
        lines.append("What they need: " + "; ".join(b["needs"]))
    if b.get("matches"):
        lines += ["", "How your CV fits:"] + [f"- {m['they_need']}: {m['you_have']}" for m in b["matches"]]
    if b.get("gaps"):
        lines += ["", "They also ask for (not in your profile yet): " + "; ".join(b["gaps"])]
    if b.get("contact"):
        lines += ["", f"Who to send it to: {b['contact']}"]
    return clean_dashes("\n".join(lines))


@dataclass
class ColdEmail:
    messages: list[str] = field(default_factory=list)  # what to send the person, in order


async def write_cold_email(writer: Writer, profile: dict[str, Any], company: str, research: Research,
                           about_job: str = "", site_was_guessed: bool = False, job_url: str = "") -> ColdEmail:
    """The brief, the email and notes about what was read. If nothing was read and there is no listing,
    says so instead of writing."""
    if not research.pages and not about_job:
        what = short_url(research.failed[0]) if research.failed else "their site"
        return ColdEmail([f"I couldn't open {what} from here, so I have nothing real to say about them yet, and I won't "
                          "make it up. Check the address, or send a few lines about what they do."])
    known = research.text + about_job
    portfolio = profile.get("portfolio") or None
    try:
        data = await writer.chat.complete_json([
            {"role": "system", "content": prompts.RESEARCH_BRIEF},
            {"role": "user", "content": f"PERSON:\n{profile_brief(profile)}\n\nSTARTUP: {company}\n\n"
                                        f"COMPANY RESEARCH:\n{research.text or '(none)'}\n\n{about_job}"}],
            temperature=0.2, max_tokens=900)
        brief = clean_brief(data, known)
    except ChatError:
        brief = {}
    if portfolio:
        about = f"PORTFOLIO: {portfolio}"
    else:
        about = "PORTFOLIO: none (say the CV is attached)"
    email = await writer.draft(
        prompts.COLD_EMAIL,
        f"PERSON:\n{profile_brief(profile)}\n\n{about}\n\nSTARTUP: {company}\n\nRESEARCH BRIEF:\n{brief_for_writer(brief)}\n\n"
        f"COMPANY RESEARCH (the most relevant part):\n{research.text[:7000]}\n\n{about_job}", allowed_links=[], portfolio=portfolio, known_text=known)
    out: list[str] = []
    if summary := brief_for_person(brief, company, len(research.site_pages)):
        out.append(summary)
    out.append(f"Your cold email to {company}:\n\n{email}")
    notes = []
    if site_was_guessed and research.site_pages:
        notes.append(f"I found their website from the job listing: {short_url(research.site_pages[0].url)}. If that's the "
                     "wrong company, send the right site.")
    if research.pages:
        n = len(research.pages)
        notes.append(f"I read {n} page{'s' if n != 1 else ''} in depth: {research.read_list()}. Check anything specific "
                     "I mention before you send it.")
    if research.failed:
        notes.append(f"I couldn't open {', '.join(short_url(u) for u in research.failed)}, so this is based on the job "
                     "listing only. Check the facts before you send it.")
    if job_url:
        notes.append(f"Job link: {job_url}")
    if notes:
        out.append("\n".join(notes))
    return ColdEmail(out)
