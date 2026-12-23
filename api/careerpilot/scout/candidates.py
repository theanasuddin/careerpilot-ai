"""Which jobs the scout has to look at: open ones in the right place that fit on paper, and
that the person hasn't settled yet.

Scores do the sorting, because there are over a thousand open jobs and a model can read eight.
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import (
    Application,
    Job,
    JobFeedback,
    JobRating,
    Match,
    Preferences,
    ScoutedJob,
)
from careerpilot.jobs.search import TAKES_APPLICATIONS, at_companies, with_details
from careerpilot.matching.score import POSSIBLE

# New to us, and to the employer's page. An ad from last year that we found yesterday isn't new.
FOUND_LATELY, LISTED_LATELY = timedelta(days=7), timedelta(days=30)
# Someone who hears at once about a job from three weeks ago would wonder why.
JUST_LISTED = timedelta(days=7)
# Some employers keep an ad open for years.
LONG_OPEN = timedelta(days=365)
# An older job has been there for the taking, so it has to fit better to come up now.
LEAST_FOR_OLD = 65
NEW_COUNTS_FOR = 10
MOST = 8
PER_EMPLOYER = 2
# A job that others were better than twice won't come up a third time.
LOOKS = 2


@dataclass(frozen=True)
class Shortlist:
    # The best first.
    ids: tuple[int, ...]
    new: frozenset[int]
    # How many open jobs there were to look through.
    looked_through: int


async def shortlist(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    since: datetime | None = None,
    at_least: int = POSSIBLE,
    most: int = MOST,
) -> Shortlist:
    """`since` leaves only jobs we found after that and haven't looked at for them, for
    someone who wants to hear at once."""
    now = datetime.now(UTC)
    skipped, only_mine = (
        await session.execute(
            select(Preferences.excluded_companies, Preferences.only_my_places).where(
                Preferences.user_id == user_id
            )
        )
    ).one()
    in_reach = _in_reach(skipped, only_mine=only_mine)
    new = and_(Job.first_seen_at >= now - FOUND_LATELY, Job.listed_at >= now - LISTED_LATELY)
    if since is None:
        old_but_good = and_(Match.score >= LEAST_FOR_OLD, Job.listed_at >= now - LONG_OPEN)
        comes_up = and_(or_(new, old_but_good), func.coalesce(ScoutedJob.looks, 0) < LOOKS)
    else:
        fresh = Job.listed_at >= now - JUST_LISTED
        comes_up = and_(Job.first_seen_at >= since, fresh, ScoutedJob.job_id.is_(None))
    looked_through = await session.scalar(
        with_details(select(func.count()), user_id).select_from(Job).where(*in_reach)
    )
    rows = (
        await session.execute(
            with_details(
                select(
                    Job.id,
                    func.lower(Job.company_name).label("employer"),
                    Job.listed_at,
                    Match.score,
                    new.label("new"),
                ),
                user_id,
            )
            .outerjoin(ScoutedJob, and_(ScoutedJob.job_id == Job.id, ScoutedJob.user_id == user_id))
            .outerjoin(JobRating, and_(JobRating.job_id == Job.id, JobRating.user_id == user_id))
            .where(
                *in_reach,
                Match.score >= at_least,
                comes_up,
                JobFeedback.job_id.is_(None),
                Application.id.is_(None),
                JobRating.rating.is_distinct_from("none"),
                ScoutedJob.picked_at.is_(None),
            )
        )
    ).all()
    best = _best(rows, most)
    return Shortlist(
        tuple(row.id for row in best),
        frozenset(row.id for row in best if row.new),
        looked_through or 0,
    )


def _in_reach(skipped: list[str], *, only_mine: bool) -> list[ColumnElement[bool]]:
    """Open jobs that someone could take. Those they pasted in themselves are no news."""
    conditions = [Job.closed_at.is_(None), TAKES_APPLICATIONS, Job.added_by.is_(None)]
    if only_mine:
        conditions.append(Match.in_my_places)
    if skipped:
        conditions.append(not_(at_companies(skipped)))
    return conditions


def _best(rows: Any, most: int) -> list[Any]:
    ranked = sorted(
        rows,
        key=lambda row: (row.score + NEW_COUNTS_FOR * row.new, row.listed_at, row.id),
        reverse=True,
    )
    shown: Counter[str] = Counter()
    kept: list[Any] = []
    for row in ranked:
        shown[row.employer] += 1
        if shown[row.employer] <= PER_EMPLOYER:
            kept.append(row)
    return kept[:most]
