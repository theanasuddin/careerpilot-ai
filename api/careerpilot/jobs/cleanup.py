"""Ads that are of no use any more. The free database has room for about a year of them."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Application, Company, Job, JobFeedback, JobPosting, JobRating

# After so long without a look at its board, nobody can say whether a job is still open.
UNREAD = timedelta(days=14)
KEEP_CLOSED = timedelta(days=90)
# Scores and what an ad asks for go with it, so a lot of them at once would take a while.
AT_ONCE = 100
# Someone has something to do with a job that's in one of these.
KEPT_FOR = (Application, JobRating, JobFeedback)


async def close_unread_jobs(session: AsyncSession, now: datetime | None = None) -> int:
    """Close the jobs on boards that we haven't been able to read for two weeks. When a board
    answers again, those still on it come back. The caller commits."""
    now = now or datetime.now(UTC)
    last_read = func.coalesce(Company.last_success_at, Company.created_at)
    silent = await session.scalars(
        update(Company)
        .where(Company.open_jobs > 0, last_read < now - UNREAD)
        .values(open_jobs=0)
        .returning(Company.id)
        .execution_options(synchronize_session=False)
    )
    ids = silent.all()
    if not ids:
        return 0
    await session.execute(
        update(JobPosting)
        .where(JobPosting.company_id.in_(ids), JobPosting.closed_at.is_(None))
        .values(closed_at=now)
        .execution_options(synchronize_session=False)
    )
    closed = await session.scalars(
        update(Job)
        .where(Job.company_id.in_(ids), Job.closed_at.is_(None))
        .values(closed_at=now)
        .returning(Job.id)
        .execution_options(synchronize_session=False)
    )
    return len(closed.all())


async def delete_old_jobs(session: AsyncSession, now: datetime | None = None) -> int:
    """Delete the jobs that closed long ago, and all we worked out about them. One that's on
    somebody's board or that they judged stays, and so does an ad they pasted in. The caller
    commits."""
    now = now or datetime.now(UTC)
    old = (
        select(Job.id)
        .where(Job.closed_at < now - KEEP_CLOSED, Job.added_by.is_(None))
        .where(*(~exists().where(theirs.job_id == Job.id) for theirs in KEPT_FOR))
        .order_by(Job.closed_at)
        .limit(AT_ONCE)
    )
    gone = await session.scalars(
        delete(Job)
        .where(Job.id.in_(old))
        .returning(Job.id)
        .execution_options(synchronize_session=False)
    )
    return len(gone.all())
