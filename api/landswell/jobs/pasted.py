"""Ads people paste in themselves, from sites whose jobs we can't read by link.

A pasted ad belongs to the person who pasted it. Nobody else sees it, and no board ever
closes it.
"""

import hashlib
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.ads.plain import text_to_html
from landswell.db.models import Job
from landswell.jobs.reading import read_ads
from landswell.sources.locations import place
from landswell.sources.text import (
    employment_type_from,
    fold,
    guess_language,
    html_to_text,
    sanitize_html,
    work_mode_from,
)
from landswell.sources.urls import canonical_url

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
