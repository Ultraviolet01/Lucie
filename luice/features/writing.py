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
    from ..core import Lucie, Turn


def opportunity_text(job) -> str:
    return (f"{job.title} at {job.company}\nLocation: {job.location}\nType: {job.job_type}\n"
            f"{job.description}").strip()


async def proposal(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    number = re.fullmatch(r"#?(s?\d+)", arg.strip(), re.I)
    if number:
        job = shown_job(t.session, number.group(1).lower())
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


async def email(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    parts = arg.split(None, 1)
    if not parts:
        return [texts.EMAIL_ASK]
    if app.researcher is None:
        return [texts.EMAIL_UNAVAILABLE]
    if not re.fullmatch(r"#?s?\d+", parts[0], re.I):
        return await email_for_company(app, t, arg)
    number = parts[0].lstrip("#").lower()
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


def split_company(arg: str) -> tuple[str, str | None]:
    """"Acme Robotics acme.com" -> ("Acme Robotics", "https://acme.com")."""
    site = normalise_site(arg)
    company = re.sub(r"\s+", " ", re.sub(r"https?://\S+|\b[\w-]+(?:\.[\w-]+)+\S*", " ", arg)).strip(" ,.-")
    return company[:80], site


async def email_for_company(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    """A cold email to a company the person names, not one of the numbered jobs."""
    company, site = split_company(arg)
    if len(company) < 2:
        return [texts.EMAIL_ASK]
    if site:
        return await send_company_email(app, t, company, site, "")
    app.store.update_session(t.key, {"mode": "awaiting_email", "pending": {"company": company, "step": "site"}})
    return [texts.EMAIL_SITE_ASK.format(company=company)]


async def send_company_email(app: "Lucie", t: "Turn", company: str, site: str | None, about: str) -> list[str]:
    research = await app.researcher.read(site, None) if site else await app.researcher.read(None, None)
    result = await write_cold_email(app.writer, t.profile, company, research, about)
    checkins.note_action(app, t.key, "cold email to", company, "")
    return result.messages


async def email_answer(app: "Lucie", t: "Turn") -> list[str]:
    """The next answer in "email <company>": first the site, or "skip" and then a few lines about them."""
    pending = dict(t.session.get("pending") or {})
    company = pending.get("company") or "them"
    word = t.text.strip().lower()
    if pending.get("step") == "site" and word not in ("skip", "no", "dont know", "don't know", "idk"):
        site = normalise_site(t.text)
        if not site:
            return [texts.EMAIL_SITE_ASK.format(company=company)]
        app.store.update_session(t.key, {"mode": "ready", "pending": None})
        return await send_company_email(app, t, company, site, "")
    if pending.get("step") == "site":
        pending["step"] = "about"
        app.store.update_session(t.key, {"pending": pending})
        return [texts.EMAIL_ABOUT_ASK.format(company=company)]
    if len(t.text.split()) < 8:
        return [texts.EMAIL_ABOUT_SHORT.format(company=company)]
    app.store.update_session(t.key, {"mode": "ready", "pending": None})
    return await send_company_email(app, t, company, None, t.text[:3000])


async def portfolio(app: "Lucie", t: "Turn", arg: str) -> list[str]:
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
