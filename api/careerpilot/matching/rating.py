"""A sample of jobs that someone rates by hand, to measure how often the scores are right.

The sample holds what each way of ranking puts first, and a random choice of the rest. With
only the scorer's own favourites in it, no other way could ever look better.
"""

import random
import uuid
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, and_, cast, delete, func, literal, select
from sqlalchemy.dialects.postgresql import REGCONFIG, insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.core.config import Settings
from careerpilot.db.models import (
    Job,
    JobRating,
    JobRequirements,
    JobVector,
    Match,
    Preferences,
    Profile,
)
from careerpilot.db.vectors import HalfVector, similarity
from careerpilot.llm.router import EMBEDDERS, NoModelAvailable, make_vectors
from careerpilot.matching.meaning import about_person
from careerpilot.matching.measure import Quality, Rating, measure
from careerpilot.matching.service import AD_COLUMNS, HIGH, LOW, Matcher, ad_from
from careerpilot.matching.words import Strength, strength
from careerpilot.profile.store import read_parts

SAMPLE = 40
FROM_SCORES = 10
FROM_EACH_OTHER_WAY = 5
# The rest is drawn at random, always from the strength that is furthest below its share.
SHARES: dict[Strength, int] = {"strong": 14, "possible": 13, "weak": 13}
PER_EMPLOYER = 2
# With fewer ratings the numbers say more about chance than about the scores.
ENOUGH = 20
# The model we don't use for the scores, to see whether it would do better.
OTHER_EMBEDDER = EMBEDDERS[1]

WayName = Literal["score", "other_model", "without_meaning", "meaning", "other_meaning", "keywords"]
_SAME: dict[Rating, Strength] = {"strong": "strong", "possible": "possible", "none": "weak"}


@dataclass(frozen=True)
class Way:
    """A way of ranking jobs, and how well it does."""

    name: WayName
    quality: Quality


@dataclass(frozen=True)
class FarOff:
    """A strong match they'd never apply to, or a weak one they would."""

    job_id: int
    title: str
    company: str
    score: int
    rating: Rating


@dataclass(frozen=True)
class Report:
    rated: int
    # Jobs where the score and the person used the same word.
    agree: int
    far_off: tuple[FarOff, ...]
    # The scores as they are now come first.
    ways: tuple[Way, ...]


@dataclass(frozen=True)
class _Yardsticks:
    """What else jobs can be ranked by."""

    keywords: ColumnElement[float]
    other_meaning: ColumnElement[float] | None


async def make_sample(
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    draw: random.Random | None = None,
) -> int:
    """Choose the jobs to rate. Returns how many. Replaces an earlier sample. Commits."""
    draw = draw or random.Random()  # noqa: S311
    others = await _yardsticks(session, settings, user_id)
    other_meaning = others.other_meaning
    statement = select(
        Job.id,
        Job.company_name,
        Match.score,
        Match.similarity.label("meaning"),
        (literal(0.0) if other_meaning is None else other_meaning).label("other_meaning"),
        others.keywords.label("keywords"),
    )
    rows = (
        await session.execute(
            _joined(statement, user_id)
            .where(Job.closed_at.is_(None), Job.added_by.is_(None), Match.in_my_places)
            .order_by(Match.score.desc(), Job.listed_at.desc(), Job.id.desc())
        )
    ).all()
    chosen: dict[int, Any] = {row.id: row for row in rows[:FROM_SCORES]}
    employers = Counter(row.company_name.lower() for row in chosen.values())
    most = PER_EMPLOYER

    def add(candidates: Sequence[Any], count: int = 1) -> None:
        for row in candidates:
            if count == 0:
                return
            employer = row.company_name.lower()
            if row.id not in chosen and employers[employer] < most:
                chosen[row.id] = row
                employers[employer] += 1
                count -= 1

    for name in ("meaning", "other_meaning", "keywords"):
        best_first = sorted(rows, key=lambda row: getattr(row, name) or 0.0, reverse=True)
        add(best_first, FROM_EACH_OTHER_WAY)
    while len(chosen) < min(SAMPLE, len(rows)):
        waiting: dict[Strength, list[Any]] = {kind: [] for kind in SHARES}
        for row in draw.sample(rows, len(rows)):
            waiting[strength(row.score)].append(row)
        while len(chosen) < SAMPLE and any(waiting.values()):
            taken = Counter(strength(row.score) for row in chosen.values())
            left: list[Strength] = [kind for kind in SHARES if waiting[kind]]
            add([waiting[max(left, key=lambda kind: SHARES[kind] - taken[kind])].pop()])
        # Still too few? Then few employers have jobs in these places, and each gives one more.
        most += 1
    order = draw.sample(list(chosen), len(chosen))
    await session.execute(delete(JobRating).where(JobRating.user_id == user_id))
    if order:
        await session.execute(
            insert(JobRating).values(
                [
                    {"user_id": user_id, "job_id": job_id, "position": position}
                    for position, job_id in enumerate(order)
                ]
            )
        )
    await session.commit()
    return len(order)


async def make_report(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID, matcher: Matcher
) -> Report | None:
    """Measure the scores as they are today, and other ways of ranking, against the ratings.
    None while there are too few. Commits."""
    rated = await session.scalar(
        select(func.count()).where(JobRating.user_id == user_id, JobRating.rating.is_not(None))
    )
    if (rated or 0) < ENOUGH:
        return None
    others = await _yardsticks(session, settings, user_id)
    other_meaning = others.other_meaning
    other_scale = None
    if other_meaning is not None:
        other_scale = await _scale(session, other_meaning)
    statement = select(
        *AD_COLUMNS,
        Job.company_name,
        Job.listed_at,
        JobRating.rating,
        Match.similarity.label("meaning"),
        (literal(None) if other_meaning is None else other_meaning).label("other_meaning"),
        others.keywords.label("keywords"),
    )
    rows = (
        await session.execute(
            _joined(statement, user_id)
            .join(JobRating, and_(JobRating.job_id == Job.id, JobRating.user_id == user_id))
            .where(JobRating.rating.is_not(None))
            # Jobs with the same score stand in this order on the Jobs page too.
            .order_by(Job.listed_at.desc(), Job.id.desc())
        )
    ).all()
    scores = {row.id: matcher.fit(ad_from(row), row.meaning).total for row in rows}
    plain = Matcher(matcher.person)

    def way(name: WayName, value: Callable[[Any], float]) -> Way:
        ranked = sorted(rows, key=value, reverse=True)
        return Way(name, measure([(value(row), row.rating) for row in ranked]))

    ways = [way("score", lambda row: scores[row.id])]
    if other_scale:
        other = Matcher(matcher.person, *other_scale)
        ways.append(
            way("other_model", lambda row: other.fit(ad_from(row), row.other_meaning).total)
        )
    ways.append(way("without_meaning", lambda row: plain.fit(ad_from(row), None).total))
    ways.append(way("meaning", lambda row: row.meaning or 0.0))
    if other_scale:
        ways.append(way("other_meaning", lambda row: row.other_meaning or 0.0))
    ways.append(way("keywords", lambda row: row.keywords or 0.0))
    far_off = [
        FarOff(row.id, row.title, row.company_name, scores[row.id], row.rating)
        for row in rows
        if {strength(scores[row.id]), _SAME[row.rating]} == {"strong", "weak"}
    ]
    return Report(
        rated=len(rows),
        agree=sum(strength(scores[row.id]) == _SAME[row.rating] for row in rows),
        far_off=tuple(sorted(far_off, key=lambda found: found.score, reverse=True)),
        ways=tuple(ways),
    )


async def rate(
    session: AsyncSession, user_id: uuid.UUID, job_id: int, rating: Rating | None, now: datetime
) -> bool:
    """Returns whether the job is in the sample. The caller commits."""
    row = await session.get(JobRating, (user_id, job_id))
    if row is None:
        return False
    row.rating = rating
    row.rated_at = now if rating else None
    return True


def _joined(statement: Any, user_id: uuid.UUID) -> Any:
    vector = and_(JobVector.job_id == Job.id, JobVector.model == OTHER_EMBEDDER.name)
    return (
        statement.join(JobRequirements, JobRequirements.job_id == Job.id)
        .outerjoin(Match, and_(Match.job_id == Job.id, Match.user_id == user_id))
        .outerjoin(JobVector, vector)
    )


async def _yardsticks(session: AsyncSession, settings: Settings, user_id: uuid.UUID) -> _Yardsticks:
    profile = await session.get_one(Profile, user_id)
    preferences = await session.get_one(Preferences, user_id)
    parts = await read_parts(session, user_id)
    words = [*preferences.job_titles, *(skill.name for skill in parts.skills)]
    # What someone could do on any job site: search for their titles and skills.
    query = func.websearch_to_tsquery(
        cast(literal("english"), REGCONFIG),
        " or ".join(f'"{word.replace('"', " ")}"' for word in words),
    )
    keywords = func.ts_rank(Job.search_vector, query, 1)
    text = OTHER_EMBEDDER.search.format(text=about_person(profile, parts, preferences))
    try:
        found = await make_vectors(
            session, settings, "embed_profile", OTHER_EMBEDDER, [text], user_id=user_id
        )
    except NoModelAvailable:
        return _Yardsticks(keywords, None)
    theirs = literal(found.vectors[0], HalfVector())
    return _Yardsticks(keywords, similarity(JobVector.embedding, theirs))


async def _scale(session: AsyncSession, close: ColumnElement[float]) -> tuple[float, float] | None:
    """The similarity of an ordinary ad and of a very close one, as the scores use them."""
    low, high = (
        await session.execute(
            select(
                func.percentile_cont(LOW).within_group(close.asc()),
                func.percentile_cont(HIGH).within_group(close.asc()),
            )
            .select_from(JobVector)
            .join(Job, Job.id == JobVector.job_id)
            .where(Job.closed_at.is_(None), JobVector.model == OTHER_EMBEDDER.name)
        )
    ).one()
    return (low, high) if low is not None and high > low else None


__all__ = ["ENOUGH", "FarOff", "Report", "Way", "WayName", "make_report", "make_sample", "rate"]
