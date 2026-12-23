"""Ads that nobody needs any more. The free database has room for about a year of them."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Application, Job, JobFeedback, JobRating

KEEP_CLOSED = timedelta(days=90)
# Scores and what an ad asks for go with it, so a lot of them at once would take a while.
AT_ONCE = 100
# Someone has something to do with a job that's in one of these.
KEPT_FOR = (Application, JobRating, JobFeedback)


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
