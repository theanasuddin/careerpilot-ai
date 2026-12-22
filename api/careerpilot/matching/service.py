"""Keeping everyone's scores up to date.

A score depends on the ad, the profile, the preferences and the scorer itself. Each stored
score remembers what it was made from, so only what has changed is computed again. Scoring
1,400 jobs takes about a tenth of a second, so the web pages can do it when they need to.
"""

import hashlib
import json
import logging
import uuid
from collections.abc import Iterable
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Row, Select, and_, case, delete, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import (
    Job,
    JobRequirements,
    JobVector,
    Match,
    MatchProfile,
    Preferences,
    Profile,
)
from careerpilot.db.vectors import similarity
from careerpilot.matching.meaning import EMBEDDER
from careerpilot.matching.person import Person, describe_person
from careerpilot.matching.score import SCORER_VERSION, Ad, Fit, score
from careerpilot.profile.store import read_parts

log = logging.getLogger(__name__)

CHUNK = 500
# Starts every MatchProfile.source, so a query can find scores made by an older scorer.
VERSION = f"{SCORER_VERSION}:"
# With fewer vectors than this share of the open ads, "close" and "far" aren't known yet.
_ENOUGH_VECTORS = 0.8
# An ordinary ad counts as 0 and the closest few as 1.
_LOW, _HIGH = 0.2, 0.99

AD_COLUMNS = (
    Job.id,
    Job.title,
    Job.language,
    Job.countries,
    Job.cities,
    Job.location_scope,
    Job.work_mode,
    Job.employment_type,
    JobRequirements.roles,
    JobRequirements.seniority,
    JobRequirements.years,
    JobRequirements.must,
    JobRequirements.nice,
    JobRequirements.mentioned_skills,
    JobRequirements.languages,
    JobRequirements.degree,
)


def ad_from(row: Any) -> Ad:
    """From a row with AD_COLUMNS, or anything with those names."""
    return Ad(**{name: getattr(row, name) for name in Ad.__dataclass_fields__})


async def read_person(session: AsyncSession, user_id: uuid.UUID) -> Person | None:
    """What we know about someone, or None while their profile has nothing to compare."""
    row = (
        await session.execute(
            select(Profile, Preferences)
            .join(Preferences, Preferences.user_id == Profile.user_id)
            .where(Profile.user_id == user_id)
        )
    ).one_or_none()
    if row is None:
        return None
    parts = await read_parts(session, user_id)
    if not parts.skills and not any(item.kind == "experience" for item in parts.items):
        return None
    return describe_person(row[0], parts, row[1])


async def refresh_matches(session: AsyncSession, user_id: uuid.UUID) -> Person | None:
    """Score the open jobs whose score is missing or out of date. Returns the person, or None
    when there's nothing to compare. The caller commits."""
    person = await read_person(session, user_id)
    if person is None:
        # They may have emptied their profile. Old scores would say something untrue.
        await session.execute(delete(Match).where(Match.user_id == user_id))
        return None
    # One refresh at a time for each person: the scheduler and a page may both want one.
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(user_id)))))
    known = await _match_profile(session, user_id)
    low, high = await _scale(session, known)
    source = _source(person, known, low, high)
    if known.source != source:
        known.source, known.low, known.high = source, low, high
        await session.flush()
    rows = (await session.execute(_out_of_date(user_id, source))).all()
    if rows:
        # Never before what the scores are based on, whatever that machine's clock said.
        newest = [when for row in rows for when in (row.read_at, row.vector_at) if when]
        now = max(datetime.now(UTC), *newest)
        values = [_values(user_id, person, row, low, high, source, now) for row in rows]
        for start in range(0, len(values), CHUNK):
            await _store(session, values[start : start + CHUNK])
    return person


async def _match_profile(session: AsyncSession, user_id: uuid.UUID) -> MatchProfile:
    await session.execute(insert(MatchProfile).values(user_id=user_id).on_conflict_do_nothing())
    # The lock may have made us wait for a refresh that changed the row.
    return (
        await session.execute(
            select(MatchProfile)
            .where(MatchProfile.user_id == user_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


async def _scale(session: AsyncSession, known: MatchProfile) -> tuple[float | None, float | None]:
    """The similarity of an ordinary ad and of a very close one, for this person."""
    if known.embedding is None or known.model != EMBEDDER.name:
        return None, None
    if known.low is not None and known.high is not None:
        # The column holds fewer digits than Python does, and the hash below depends on them.
        return round(known.low, 4), round(known.high, 4)
    open_ads = select(func.count()).select_from(Job).where(Job.closed_at.is_(None))
    close = similarity(JobVector.embedding, MatchProfile.embedding)
    found = (
        await session.execute(
            select(
                func.count(),
                func.percentile_cont(_LOW).within_group(close.asc()),
                func.percentile_cont(_HIGH).within_group(close.asc()),
                open_ads.scalar_subquery(),
            )
            .select_from(JobVector)
            .join(Job, Job.id == JobVector.job_id)
            .join(MatchProfile, MatchProfile.user_id == known.user_id)
            .where(Job.closed_at.is_(None), JobVector.model == EMBEDDER.name)
        )
    ).one()
    count, low, high, total = found
    if not count or count < _ENOUGH_VECTORS * total or high <= low:
        return None, None
    return round(low, 4), round(high, 4)


def _source(person: Person, known: MatchProfile, low: float | None, high: float | None) -> str:
    facts = {
        "person": asdict(person),
        "meaning": [known.embedding_source, low, high] if low is not None else None,
    }
    text = json.dumps(facts, sort_keys=True, default=_plain)
    return VERSION + hashlib.sha256(text.encode()).hexdigest()[:32]


def _plain(value: object) -> object:
    if isinstance(value, frozenset | set):
        return sorted(value)
    raise TypeError(f"{type(value).__name__} has no plain form")


def _out_of_date(user_id: uuid.UUID, source: str) -> Select[*tuple[Any, ...]]:
    vector = and_(JobVector.job_id == Job.id, JobVector.model == EMBEDDER.name)
    return (
        select(
            *AD_COLUMNS,
            case(
                (
                    MatchProfile.low.is_not(None),
                    similarity(JobVector.embedding, MatchProfile.embedding),
                ),
                else_=literal(None),
            ).label("similarity"),
            JobRequirements.read_at,
            JobVector.made_at.label("vector_at"),
        )
        .join(JobRequirements, JobRequirements.job_id == Job.id)
        .join(MatchProfile, MatchProfile.user_id == user_id)
        .outerjoin(JobVector, vector)
        .outerjoin(Match, and_(Match.job_id == Job.id, Match.user_id == user_id))
        .where(
            Job.closed_at.is_(None),
            or_(Job.added_by.is_(None), Job.added_by == user_id),
            or_(
                Match.job_id.is_(None),
                Match.source != source,
                Match.made_at < JobRequirements.read_at,
                and_(MatchProfile.low.is_not(None), Match.made_at < JobVector.made_at),
            ),
        )
        # Two refreshes that touch the same rows in the same order can't block each other.
        .order_by(Job.id)
    )


def meaning_of(value: float | None, low: float | None, high: float | None) -> float | None:
    if value is None or low is None or high is None:
        return None
    return min(max((value - low) / (high - low), 0.0), 1.0)


def _values(
    user_id: uuid.UUID,
    person: Person,
    row: Row[Any],
    low: float | None,
    high: float | None,
    source: str,
    now: datetime,
) -> dict[str, Any]:
    fit = score(person, ad_from(row), meaning_of(row.similarity, low, high))
    return {
        "user_id": user_id,
        "job_id": row.id,
        "score": fit.total,
        "parts": {part: round(value, 3) for part, value in fit.values.items()},
        "limited_by": fit.limits[0].name if fit.limits else None,
        "in_my_places": fit.place.in_my_places,
        "similarity": row.similarity,
        "source": source,
        "made_at": now,
    }


async def _store(session: AsyncSession, values: list[dict[str, Any]]) -> None:
    upsert = insert(Match).values(values)
    keys = ("user_id", "job_id")
    await session.execute(
        upsert.on_conflict_do_update(
            index_elements=list(keys),
            set_={name: upsert.excluded[name] for name in values[0] if name not in keys},
        )
    )


async def fit_for(
    session: AsyncSession, user_id: uuid.UUID, person: Person, job_id: int
) -> Fit | None:
    """The score of one job with everything it's based on, for the job page."""
    row = (
        await session.execute(
            select(*AD_COLUMNS, Match.similarity, MatchProfile.low, MatchProfile.high)
            .join(JobRequirements, JobRequirements.job_id == Job.id)
            .outerjoin(Match, and_(Match.job_id == Job.id, Match.user_id == user_id))
            .outerjoin(MatchProfile, MatchProfile.user_id == user_id)
            .where(Job.id == job_id)
        )
    ).one_or_none()
    if row is None:
        return None
    return score(person, ad_from(row), meaning_of(row.similarity, row.low, row.high))


def by_job(rows: Iterable[Match]) -> dict[int, Match]:
    return {row.job_id: row for row in rows}
