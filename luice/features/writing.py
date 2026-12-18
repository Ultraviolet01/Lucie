"""proposal, email and portfolio."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from .. import texts
from ..jobs.model import is_web_link
from ..rules import links_in
from ..writing.cold_email import write_cold_email
from . import checkins
from .jobs import shown_job

if TYPE_CHECKING:
    from ..core import Luice, Turn


def opportunity_text(job) -> str:
    return (f"{job.title} at {job.company}\nLocation: {job.location}\nType: {job.job_type}\n"
            f"{job.description}").strip()


async def proposal(app: "Luice", t: "Turn", arg: str) -> list[str]:
    number = re.fullmatch(r"#?(\d+)", arg.strip())
    if number:
        job = shown_job(t.session, number.group(1))
        if not job:
            return [texts.PROPOSAL_UNKNOWN.format(n=number.group(1))]
        title, text, url = job.title[:80], opportunity_text(job), job.url
    elif len(arg.strip()) >= 25:
        # A pasted job description. Links in it are the person's to apply with, but never copied by the model.
        title, text, url = "this role", arg.strip(), ""
    else:
        return [texts.PROPOSAL_ASK]
    body = await app.writer.proposal(t.profile, text, url)
    if number:
        checkins.note_action(app, t.key, "proposal for", f"{job.title[:50]} at {job.company}", job.id)
    return [texts.PROPOSAL_TIPS_HEAD.format(title=title) + "\n\n" + body]


def normalise_site(text: str) -> str | None:
    found = links_in(text)
    if not found:
        return None
    url = found[0] if found[0].startswith("http") else "https://" + found[0]
    return url if is_web_link(url) else None


async def email(app: "Luice", t: "Turn", arg: str) -> list[str]:
    parts = arg.split(None, 1)
    if not parts or not re.fullmatch(r"#?\d+", parts[0]):
        return [texts.EMAIL_ASK]
    if app.researcher is None:
        return [texts.EMAIL_UNAVAILABLE]
    number = parts[0].lstrip("#")
    job = shown_job(t.session, number)
    if not job:
        return [texts.PROPOSAL_UNKNOWN.format(n=number)]
    given = normalise_site(parts[1]) if len(parts) > 1 else None
    site = given or await app.researcher.find_site(job.company, job.description, job.url)
    research = await app.researcher.read(site, job.url)
    result = await write_cold_email(app.writer, t.profile, job.company, research, opportunity_text(job),
                                    site_was_guessed=bool(site and not given), job_url=job.url)
    checkins.note_action(app, t.key, "cold email to", job.company, job.id)
    return result.messages


async def portfolio(app: "Luice", t: "Turn", arg: str) -> list[str]:
    arg = arg.strip()
    if not arg:
        link = t.profile.get("portfolio")
        return [texts.PORTFOLIO_STATUS.format(link=link) if link else texts.PORTFOLIO_NONE_SET]
    if arg.lower() == "none":
        app.store.update_profile(t.key, {"portfolio": None, "portfolio_declined": True})
        return [texts.PORTFOLIO_DECLINED]
    link = normalise_site(arg)
    if not link or urlsplit(link).username:
        return [texts.PORTFOLIO_BAD]
    app.store.update_profile(t.key, {"portfolio": link, "portfolio_declined": None})
    return [texts.PORTFOLIO_SAVED.format(link=link)]
