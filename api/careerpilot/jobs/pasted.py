"""Ads people paste in themselves, from sites whose jobs we can't read by link.

A pasted ad belongs to the person who pasted it. Nobody else sees it, and no board ever
closes it.
"""

import hashlib
import html
import re
import uuid
from collections.abc import Iterator
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Job
from careerpilot.jobs.reading import read_ads
from careerpilot.reading.blocks import classify_heading
from careerpilot.reading.skills import find_skills
from careerpilot.sources.locations import place
from careerpilot.sources.text import (
    employment_type_from,
    fold,
    guess_language,
    html_to_text,
    sanitize_html,
    work_mode_from,
)
from careerpilot.sources.urls import canonical_url

MIN_TEXT = 200
MAX_TEXT = 40_000

# Google Docs wraps everything it copies in a <b> that isn't bold.
_NOT_BOLD = re.compile(r"<b\s[^>]*font-weight:\s*(?:normal|400)[^>]*>", re.IGNORECASE)
_WORK_MODE = re.compile(
    r"\bhybrid (?:work\w*|model|role|position|set-?up|office)\b|\bwork\w* hybrid\b|"
    r"\b(?:fully|100 ?%) remote\b|\bremote(?:ly)?[- ](?:first|work\w*|role|position|friendly)\b|"
    r"\bwork (?:fully )?remotely\b|\bhybridi(?:työ|malli)\w*|\betätyö\w*",
    re.IGNORECASE,
)


class NotAnAd(Exception):
    """The pasted text can't be an ad. The message is shown to people."""


async def add_pasted_ad(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    title: str,
    company: str,
    text: str,
    pasted_html: str | None = None,
    location: str | None = None,
    url: str | None = None,
) -> int:
    """Store and read a pasted ad. Returns the job's ID. The caller commits."""
    values = as_a_job(title, company, text, pasted_html=pasted_html, location=location, url=url)
    digest = hashlib.sha256(f"{fold(title)}|{fold(values['description_text'])}".encode())
    fingerprint = f"pasted:{user_id}:{digest.hexdigest()[:40]}"
    await session.execute(
        insert(Job)
        .values(added_by=user_id, fingerprint=fingerprint, **values)
        .on_conflict_do_nothing(index_elements=["fingerprint"])
    )
    job_id = (
        await session.execute(select(Job.id).where(Job.fingerprint == fingerprint))
    ).scalar_one()
    await read_ads(session, job_ids=[job_id])
    return job_id


def as_a_job(
    title: str,
    company: str,
    text: str,
    *,
    pasted_html: str | None = None,
    location: str | None = None,
    url: str | None = None,
) -> dict[str, Any]:
    """What a job has in its columns when all we have is the text of its ad."""
    description = sanitize_html(_NOT_BOLD.sub("<b>", pasted_html)) if pasted_html else ""
    if pasted_html and _NOT_BOLD.search(pasted_html):
        description = re.sub(r"</?b>", "", description)
    description_text = html_to_text(description)
    # The formatted copy has to say the same as the text the person saw in the box.
    length = len(fold(text))
    if abs(len(fold(description_text)) - length) > 0.2 * length:
        description = sanitize_html(text_to_html(text))
        description_text = html_to_text(description)
    if len(description_text) < MIN_TEXT:
        raise NotAnAd("Paste the whole ad. This is too short to read what they ask for.")
    if len(description_text) > MAX_TEXT:
        raise NotAnAd("This is too long for a job ad. Paste only the ad itself.")

    placement = place([location] if location else [], [])
    mode_cue = _WORK_MODE.search(description_text)
    work_mode = work_mode_from(title, location, mode_cue.group() if mode_cue else None)
    return {
        "company_name": company,
        "title": title,
        "location_text": location,
        "countries": placement.countries,
        "cities": placement.cities,
        "location_scope": placement.scope(work_mode == "remote"),
        "work_mode": work_mode,
        "employment_type": employment_type_from(title),
        "description_html": description,
        "description_text": description_text,
        "language": guess_language(description_text),
        "url": url or "",
        "canonical_url": canonical_url(url) if url else "",
    }


# Plain text to HTML

_BULLET = re.compile(r"^\s*(?:[-*\u2022\u25cf\u25aa\u25e6\u2023\u00b7\u2013\u2014]|\d{1,2}[.)])\s+")
_STARTS_LIKE_A_HEADING = re.compile(
    r"^\W*(?:what|who|how|why|where|about|your|our|you|we|the|must|nice|good to|bonus|key|main|"
    r"requirements?|qualifications?|responsibilit\w+|skills|experience$|benefits|perks|tech|"
    r"mitä|mikä|miksi|kuka|sinä|sinulla|me|tehtäv\w+|tarjoamme|odotamme|vaatimukset|"
    r"edellyt\w+|arvostamme|eduksi|katsomme|vad|varför|vi|du|din|dina|om|krav|kvalifikationer|"
    r"was|warum|wir|dein\w*|ihr\w*|über|anforderungen|aufgaben|das)\b",
    re.IGNORECASE,
)
MAX_ITEM = 320


def text_to_html(text: str) -> str:
    """Paragraphs, headings and lists from an ad pasted as plain text.

    Browsers drop the bullets when they copy a list as text, so several lines right under a
    heading count as a list too.
    """
    lines = [" ".join(line.split()) for line in text.replace("\r\n", "\n").split("\n")]
    parts: list[str] = []
    under_heading = False
    for run in _runs(lines):
        first, *rest = run
        if _is_heading(first, alone=not rest, spaced="" in lines):
            parts.append(f"<h3>{html.escape(first)}</h3>")
            under_heading = True
            run = rest
        if run:
            parts.append(_run_html(run, under_heading))
            under_heading = False
    return "".join(parts)


def _runs(lines: list[str]) -> Iterator[list[str]]:
    """Lines that belong together: up to a blank line or the next heading."""
    run: list[str] = []
    spaced = "" in lines
    for line in lines:
        if not line or (run and _is_heading(line, alone=False, spaced=spaced)):
            if run:
                yield run
            run = [line] if line else []
        else:
            run.append(line)
    if run:
        yield run


def _is_heading(line: str, *, alone: bool, spaced: bool) -> bool:
    if _BULLET.match(line) or len(line) > 130:
        return False
    if line.endswith(":"):
        return True
    if len(line) > 80 or line.endswith((".", "!", ",", ";")) or classify_heading(line) is None:
        return False
    if find_skills(line) and not _STARTS_LIKE_A_HEADING.match(line):
        return False
    # Without blank lines around it, "Good communication skills" could be either. A heading
    # tends to start like one.
    return (alone and spaced) or _STARTS_LIKE_A_HEADING.match(line) is not None


def _run_html(run: list[str], under_heading: bool) -> str:
    bulleted = [bool(_BULLET.match(line)) for line in run]
    if any(bulleted):
        out, items = "", ""
        for line, is_item in zip(run, bulleted, strict=True):
            if is_item:
                items += f"<li>{html.escape(_BULLET.sub('', line))}</li>"
            elif items and line[:1].islower():
                items = f"{items.removesuffix('</li>')} {html.escape(line)}</li>"  # wrapped
            else:
                out += (f"<ul>{items}</ul>" if items else "") + f"<p>{html.escape(line)}</p>"
                items = ""
        return out + (f"<ul>{items}</ul>" if items else "")
    wrapped = sum(line[:1].islower() for line in run[1:]) >= max(1, len(run) // 3)
    if wrapped:
        return f"<p>{html.escape(' '.join(run))}</p>"
    if under_heading and len(run) > 1 and all(len(line) <= MAX_ITEM for line in run):
        return "<ul>" + "".join(f"<li>{html.escape(line)}</li>" for line in run) + "</ul>"
    return "".join(f"<p>{html.escape(line)}</p>" for line in run)
