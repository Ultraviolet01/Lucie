"""CV review: the skills people in the same field have that you may not, what to change in the CV, and skills to add.

The skills come from the model, but where the job boards can back them up, Lucie counts how many current listings in
that field actually mention each one, so the advice rests on real listings and not only on the model's opinion.
The CV itself is never kept; only the short review (skills and tips) is saved so the person can ask for it again.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from .. import texts
from ..chat import ChatError
from ..jobs.matching import STOPWORDS, has_word
from ..jobs.sources import Query
from ..profile import brief, parse_place
from ..rules import clean_dashes, remove_unknown_links
from ..writing import prompts

if TYPE_CHECKING:
    from ..core import Lucie, Turn

MIN_LISTINGS = 8     # fewer matching listings than this is too thin to count from
MAX_LISTINGS = 80


def lines(values: Any, limit: int, size: int) -> list[str]:
    out = []
    for v in values if isinstance(values, list) else []:
        text = remove_unknown_links(clean_dashes(re.sub(r"\s+", " ", str(v))), [], "").strip(" -*\u2022")[:size]
        if len(text) >= 3 and text.lower() not in (o.lower() for o in out):
            out.append(text)
    return out[:limit]


def tidy(data: dict[str, Any]) -> dict[str, Any] | None:
    skills = []
    for item in data.get("skills_to_build") if isinstance(data.get("skills_to_build"), list) else []:
        name, why = (item.get("skill"), item.get("why")) if isinstance(item, dict) else (item, "")
        for skill in lines([name], 1, 40):
            skills.append({"skill": skill, "why": (lines([why], 1, 110) or [""])[0]})
    review = {"field": (lines([data.get("field")], 1, 40) or [""])[0], "roles": lines(data.get("roles"), 4, 40),
              "skills": skills[:6], "add": lines(data.get("add_if_true"), 5, 40), "tips": lines(data.get("cv_tips"), 6, 220)}
    return review if review["skills"] or review["tips"] else None


async def analyze(app: "Lucie", source: str) -> dict[str, Any] | None:
    """The review of a CV's text or a profile. None when the model can't produce one."""
    try:
        data = await app.chat.complete_json([{"role": "system", "content": prompts.CV_REVIEW},
                                             {"role": "user", "content": source[:8000]}],
                                            temperature=0.3, max_tokens=900)
    except ChatError:
        return None
    return tidy(data) if isinstance(data, dict) else None


def role_words(role: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9+#.]+", role.lower()) if w not in STOPWORDS]


async def listing_counts(app: "Lucie", profile: dict[str, Any], review: dict[str, Any]) -> tuple[dict[str, int], int]:
    """How many current listings in this field mention each skill. ({}, 0) when there are too few to count from."""
    if app.board is None or not review["roles"] or not review["skills"]:
        return {}, 0
    city, country = parse_place(str(profile.get("location") or ""))
    try:
        found = await app.board.all_jobs(Query(tuple(r.lower() for r in review["roles"]), city, country))
    except Exception:   # a board's outage must not lose the review
        return {}, 0
    wanted = [role_words(r) for r in review["roles"]]
    pool = [j for j in found if any(w and all(has_word(j.title, x) for x in w) for w in wanted)][:MAX_LISTINGS]
    if len(pool) < MIN_LISTINGS:
        return {}, 0
    counts = {}
    for item in review["skills"]:
        counts[item["skill"]] = sum(1 for j in pool if has_word(f"{j.title} {' '.join(j.tags)} {j.description}", item["skill"]))
    return counts, len(pool)


def skills_block(review: dict[str, Any], counts: dict[str, int], total: int) -> str:
    field = f" in {review['field']}" if review["field"] else ""
    skills = sorted(review["skills"], key=lambda s: -counts.get(s["skill"], 0))
    rows = []
    for s in skills:
        note = f" Mentioned in {counts[s['skill']]} of {total} current listings." if counts.get(s["skill"]) else ""
        rows.append(f"- {s['skill']}: {s['why']}{note}".replace(":  ", ": ").rstrip(": "))
    text = f"**Skills to build** to keep up with others{field}\n" + "\n".join(rows)
    if total:
        text += f"\n(Counted from {total} current listings that match your field.)"
    return text + "\nAdd a skill to your CV only once you really have it."


def tips_block(review: dict[str, Any]) -> str:
    parts = []
    if review["add"]:
        parts.append("**Skills you may already have** but didn't list: " + ", ".join(review["add"])
                     + ". If they're true, add them to your CV.")
    if review["tips"]:
        parts.append("**Make your CV stronger**\n" + "\n".join(f"- {t}" for t in review["tips"]))
    return "\n\n".join(parts)


async def after_cv(app: "Lucie", t: "Turn", text: str) -> list[str]:
    """The review sent right after a CV is read. Nothing at all if the model can't make one."""
    review = await analyze(app, text)
    if not review:
        return []
    counts, total = await listing_counts(app, t.profile, review)
    app.store.update_session(t.key, {"cv_review": {k: review[k] for k in ("field", "skills", "add", "tips")}})
    body = [b for b in (skills_block(review, counts, total) if review["skills"] else "", tips_block(review)) if b]
    return [texts.CV_REVIEW_HEAD + "\n\n" + "\n\n".join(body) + "\n\n" + texts.CV_REVIEW_TAIL]


async def skills(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    """skills: what people in the same field have that this profile doesn't show."""
    if brief(t.profile) == "(nothing known yet)":
        return [texts.SKILLS_NEED_PROFILE]
    review = await analyze(app, brief(t.profile))
    if not review or not review["skills"]:
        return [texts.SKILLS_FAILED]
    counts, total = await listing_counts(app, t.profile, review)
    return [skills_block(review, counts, total) + "\n\n" + texts.SKILLS_TAIL]


async def cvtips(app: "Lucie", t: "Turn", arg: str) -> list[str]:
    """cvtips: the CV advice from the last CV sent."""
    saved = t.session.get("cv_review") or {}
    if not saved.get("tips") and not saved.get("add"):
        return [texts.CVTIPS_NONE]
    return [tips_block(saved) + "\n\n" + texts.CVTIPS_TAIL]
