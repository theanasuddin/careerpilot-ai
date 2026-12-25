"""Jobs that people add themselves, from any site, text, file or picture.

Only the person who adds one sees it, and no job board ever closes it. They've looked at what we
found in the ad, so what they say about the job goes before what our rules read in it.
"""

import hashlib
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, time
from typing import Any

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.ads.found import FoundAd
from landswell.ads.look import MAX_TEXT, MIN_TEXT
from landswell.ads.tidy import tidy_html
from landswell.db.models import Job
from landswell.jobs.reading import as_stated, facts_in_ad, read_ads
from landswell.sources.locations import place
from landswell.sources.text import fold, guess_language, html_to_text
from landswell.sources.urls import canonical_url


class NotAnAd(Exception):
    """The text can't be an ad. The message is shown to people."""


async def add_job(session: AsyncSession, user_id: uuid.UUID, ad: FoundAd, url: str | None) -> int:
    """Store a job and read its ad. Whoever adds the same ad again gets the same job, with what
    they say about it now. Returns the job's ID. The caller commits."""
    values = as_a_job(ad, url)
    digest = hashlib.sha256(fold(values["description_text"]).encode()).hexdigest()
    job_id = await session.scalar(
        insert(Job)
        .values(added_by=user_id, fingerprint=f"added:{user_id}:{digest[:40]}", **values)
        .on_conflict_do_update(
            index_elements=["fingerprint"],
            set_={**values, "reader_version": 0, "closed_at": None, "updated_at": func.now()},
        )
        .returning(Job.id)
    )
    assert job_id is not None
    session.expire_all()
    await read_ads(session, job_ids=[job_id])
    return job_id


async def correct_job(session: AsyncSession, job: Job, ad: FoundAd, url: str | None) -> None:
    """Take over what someone says now about a job of theirs. Its ad stays as it is, but is read
    again: which employer it's from can change what a line means. The caller commits."""
    for name, value in _facts(ad, url, job.description_html, job.listed_at.date()).items():
        setattr(job, name, value)
    job.reader_version = 0
    await session.flush()
    await read_ads(session, job_ids=[job.id])


def as_a_job(ad: FoundAd, url: str | None = None) -> dict[str, Any]:
    """What a job has in its columns. Raises NotAnAd."""
    description = tidy_html(ad.html)
    text = html_to_text(description)
    if len(text) < MIN_TEXT:
        raise NotAnAd("That's too short to read what they ask for. Add the whole ad.")
    if len(text) > MAX_TEXT:
        raise NotAnAd("That's too long for a job ad. Keep only the ad itself.")
    published = ad.published_on and datetime.combine(ad.published_on, time(12), UTC)
    return {
        **_facts(ad, url, description, datetime.now(UTC).date()),
        "description_html": description,
        "description_text": text,
        "language": guess_language(text),
        "published_at": published,
    }


def _facts(ad: FoundAd, url: str | None, description: str, listed: date) -> dict[str, Any]:
    where = place([ad.location] if ad.location else [], [])
    closing, salary, contacts = facts_in_ad(description, listed, where.countries)
    read = as_stated(closing.on if closing else None, salary, contacts)
    said = as_stated(ad.closes_on, ad.salary, ad.contacts)
    if ad.salary and salary and replace(ad.salary, text=salary.text) == salary:
        said["salary"] = read["salary"]
    return {
        "title": ad.title,
        "company_name": ad.company,
        "location_text": ad.location,
        "countries": where.countries,
        "cities": where.cities,
        "location_scope": where.scope(ad.work_mode == "remote"),
        "work_mode": ad.work_mode,
        "employment_type": ad.employment_type,
        "url": url or "",
        "canonical_url": canonical_url(url) if url else "",
        # What our rules find by themselves isn't written down, so that they can get better at it.
        "stated": {name: value for name, value in said.items() if value != read[name]} or None,
    }
