"""Storing what a board lists: new jobs, changed jobs, duplicates and jobs that are gone.

A board's own ID identifies a posting. Postings that describe the same opening (the same
title and ad at the same employer, for example one posting per city) share one job, so
people see each opening once.
"""

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher

from sqlalchemy import and_, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Company, Job, JobPosting
from careerpilot.sources.base import NormalizedJob
from careerpilot.sources.locations import place_job
from careerpilot.sources.text import (
    fold,
    guess_language,
    html_to_text,
    is_open_application,
    normalize_language,
    sanitize_html,
)
from careerpilot.sources.urls import canonical_url, job_key

# A job that disappears and comes back within this window keeps its place in the list.
# Boards sometimes drop a posting for a fetch or two.
REOPEN_GRACE = timedelta(days=2)
# Postings with the same title whose ads are at least this alike are one opening listed in
# several places. Below it they're separate openings (other teams, other countries).
SAME_AD = 0.9
# Part of every content hash. Raise it when the way we clean ads changes, so the next read
# of each board rewrites its jobs with the new cleaning.
NORMALIZER_VERSION = 3


@dataclass
class IngestResult:
    seen: int = 0
    created: int = 0
    updated: int = 0
    merged: int = 0
    skipped: int = 0
    closed: int = 0


@dataclass
class _Prepared:
    job: NormalizedJob
    title: str
    description_html: str
    description_text: str
    countries: list[str]
    cities: list[str]
    scope: str
    content_hash: str
    fingerprint: str


def content_hash(job: NormalizedJob, description_html: str) -> str:
    fields = {
        "title": job.title,
        "description": description_html,
        "url": job.url,
        "apply_url": job.apply_url,
        "department": job.department,
        "locations": job.locations,
        "country_codes": job.country_codes,
        "work_mode": job.work_mode,
        "employment_type": job.employment_type,
        "language": job.language,
        "published_at": job.published_at.isoformat() if job.published_at else None,
        "normalizer": NORMALIZER_VERSION,
    }
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def fingerprint(company_id: int, title: str, description_text: str) -> str:
    key = f"{company_id}|{fold(title)}|{fold(description_text)[:1500]}"
    return hashlib.sha256(key.encode()).hexdigest()


def _prepare(company: Company, job: NormalizedJob) -> _Prepared:
    description_html = sanitize_html(job.description_html)
    description_text = html_to_text(description_html)
    placement = place_job(job.locations, job.country_codes, job.title)
    return _Prepared(
        job=job,
        title=" ".join(job.title.split()),
        description_html=description_html,
        description_text=description_text,
        countries=placement.countries,
        cities=placement.cities,
        scope=placement.scope(job.work_mode == "remote"),
        content_hash=content_hash(job, description_html),
        fingerprint=fingerprint(company.id, job.title, description_text),
    )


def same_ad(first: str, second: str) -> bool:
    a, b = fold(first)[:3000], fold(second)[:3000]
    if a == b:
        return True
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    return matcher.quick_ratio() >= SAME_AD and matcher.ratio() >= SAME_AD


def web_link(url: str | None) -> str | None:
    """The link if it's http(s), so a feed can't slip a javascript: link into the app."""
    if url and url.strip().lower().startswith(("https://", "http://")):
        return url.strip()
    return None


def _union(first: list[str], second: list[str]) -> list[str]:
    return list(dict.fromkeys([*first, *second]))


def _location_text(locations: list[str]) -> str | None:
    return "; ".join(dict.fromkeys(locations)) or None


def _apply_fields(row: Job, item: _Prepared, company: Company) -> None:
    """Copy what the posting says onto the job."""
    job = item.job
    row.company_name = company.name
    row.title = item.title
    row.department = job.department
    row.work_mode = job.work_mode
    row.employment_type = job.employment_type
    row.description_html = item.description_html
    row.description_text = item.description_text
    # The text itself is the better witness: some boards send the board's language, or a
    # country code such as "se", for every ad.
    row.language = guess_language(item.description_text) or normalize_language(job.language)
    row.url = job.url
    row.apply_url = web_link(job.apply_url)
    row.canonical_url = canonical_url(job.url)
    row.published_at = job.published_at
    row.reader_version = 0  # What the ad asks for may have changed, so read it again.


def _set_places(row: Job, item: _Prepared) -> None:
    """For a job with one posting, which may have moved."""
    before = (row.countries, row.cities, row.location_scope)
    row.countries, row.cities, row.location_scope = item.countries, item.cities, item.scope
    row.location_text = _location_text(item.job.locations)
    if (row.countries, row.cities, row.location_scope) != before:
        row.reader_version = 0


def _merge_places(row: Job, item: _Prepared) -> None:
    before = (row.countries, row.cities, row.location_scope)
    row.countries = _union(row.countries, item.countries)
    row.cities = _union(row.cities, item.cities)
    row.location_text = _location_text(
        [*(row.location_text.split("; ") if row.location_text else []), *item.job.locations]
    )
    if row.location_scope != item.scope and "europe" in (row.location_scope, item.scope):
        row.location_scope = "europe"
    if (row.countries, row.cities, row.location_scope) != before:
        # Scores depend on the place, and every new reading makes them again.
        row.reader_version = 0


async def ingest_board(
    session: AsyncSession,
    company: Company,
    jobs: list[NormalizedJob],
    *,
    keep_keys: frozenset[str] = frozenset(),
    now: datetime | None = None,
) -> IngestResult:
    """Bring the stored jobs of one company in line with what its board lists now.

    `keep_keys` are jobs someone imported by link; they're stored even when they're
    outside Europe. The caller commits.
    """
    now = now or datetime.now(UTC)
    result = IngestResult()

    prepared: list[_Prepared] = []
    seen_ids: set[tuple[str, str]] = set()
    for job in jobs:
        if (job.source, job.external_id) in seen_ids or not job.title.strip():
            continue
        if web_link(job.url) is None:
            result.skipped += 1
            continue
        seen_ids.add((job.source, job.external_id))
        if is_open_application(job.title) and job_key(job) not in keep_keys:
            result.skipped += 1
            continue
        prepared.append(_prepare(company, job))
    result.seen = len(prepared)

    postings: dict[tuple[str, str], JobPosting] = {}
    by_source: dict[str, list[str]] = {}
    for item in prepared:
        by_source.setdefault(item.job.source, []).append(item.job.external_id)
    for source, external_ids in by_source.items():
        rows = await session.scalars(
            select(JobPosting).where(
                JobPosting.source == source, JobPosting.external_id.in_(external_ids)
            )
        )
        postings.update({(row.source, row.external_id): row for row in rows})
    listed = Counter(posting.job_id for posting in postings.values())

    job_ids = {posting.job_id for posting in postings.values()}
    fingerprints = [item.fingerprint for item in prepared]
    jobs_by_id: dict[int, Job] = {}
    if job_ids or fingerprints:
        rows = await session.scalars(
            select(Job).where((Job.id.in_(job_ids)) | (Job.fingerprint.in_(fingerprints)))
        )
        jobs_by_id = {row.id: row for row in rows}
    jobs_by_fingerprint = {row.fingerprint: row for row in jobs_by_id.values()}

    seen_posting_ids: list[int] = []
    new_postings: list[JobPosting] = []
    touched_jobs: dict[int, Job] = {}
    by_title: dict[str, list[Job]] = {}

    async def same_title_jobs(title: str) -> list[Job]:
        key = fold(title)
        if key not in by_title:
            rows = await session.scalars(
                select(Job).where(
                    Job.company_id == company.id,
                    Job.closed_at.is_(None),
                    func.lower(Job.title) == title.lower(),
                )
            )
            by_title[key] = list(rows)
        return by_title[key]

    for item in prepared:
        job = item.job
        if item.scope == "outside" and job_key(job) not in keep_keys:
            # A posting that has moved out of Europe is closed below, as if it were gone.
            result.skipped += 1
            continue
        posting = postings.get((job.source, job.external_id))
        if posting is not None:
            row = jobs_by_id[posting.job_id]
            if posting.content_hash != item.content_hash:
                if row.url == posting.url:
                    _apply_fields(row, item, company)
                if listed[row.id] == 1:
                    _set_places(row, item)
                else:
                    _merge_places(row, item)
                posting.url = job.url
                posting.content_hash = item.content_hash
                posting.raw = job.raw
                result.updated += 1
            posting.last_seen_at = now
            posting.closed_at = None
            seen_posting_ids.append(posting.id)
            touched_jobs[row.id] = row
            continue

        row = jobs_by_fingerprint.get(item.fingerprint)
        if row is None:
            row = next(
                (
                    candidate
                    for candidate in await same_title_jobs(item.title)
                    if same_ad(candidate.description_text, item.description_text)
                ),
                None,
            )
        if row is None:
            listed_at = min(job.published_at, now) if job.published_at else now
            row = Job(
                company_id=company.id,
                countries=item.countries,
                cities=item.cities,
                location_text=_location_text(job.locations),
                location_scope=item.scope,
                fingerprint=item.fingerprint,
                listed_at=listed_at,
                first_seen_at=now,
                last_seen_at=now,
            )
            _apply_fields(row, item, company)
            session.add(row)
            await session.flush()
            jobs_by_fingerprint[item.fingerprint] = row
            (await same_title_jobs(item.title)).append(row)
            result.created += 1
        else:
            _merge_places(row, item)
            result.merged += 1
        posting = JobPosting(
            job_id=row.id,
            company_id=company.id,
            source=job.source,
            external_id=job.external_id,
            url=job.url,
            content_hash=item.content_hash,
            raw=job.raw,
            first_seen_at=now,
            last_seen_at=now,
        )
        session.add(posting)
        postings[(job.source, job.external_id)] = posting
        new_postings.append(posting)
        touched_jobs[row.id] = row
    await session.flush()
    seen_posting_ids.extend(posting.id for posting in new_postings)

    for row in touched_jobs.values():
        row.last_seen_at = now
        if row.closed_at is not None:
            if now - row.closed_at > REOPEN_GRACE:
                row.listed_at = now
            row.closed_at = None

    closed = await session.execute(
        update(JobPosting)
        .where(
            JobPosting.company_id == company.id,
            JobPosting.closed_at.is_(None),
            JobPosting.id.not_in(seen_posting_ids),
        )
        .values(closed_at=now)
        .returning(JobPosting.job_id)
        .execution_options(synchronize_session=False)
    )
    closed_job_ids = {job_id for (job_id,) in closed}
    if closed_job_ids:
        open_posting = exists().where(
            and_(JobPosting.job_id == Job.id, JobPosting.closed_at.is_(None))
        )
        closed_jobs = await session.execute(
            update(Job)
            .where(Job.id.in_(closed_job_ids), Job.closed_at.is_(None), ~open_posting)
            .values(closed_at=now, updated_at=now)
            .returning(Job.id)
            .execution_options(synchronize_session=False)
        )
        result.closed = len(closed_jobs.all())

    await session.flush()
    company.open_jobs = (
        await session.scalar(
            select(func.count())
            .select_from(Job)
            .where(Job.company_id == company.id, Job.closed_at.is_(None))
        )
        or 0
    )
    company.last_fetched_at = now
    company.last_success_at = now
    company.last_error = None
    return result
