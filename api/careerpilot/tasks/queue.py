"""A small task queue in the `tasks` table.

Workers lease a task with FOR UPDATE SKIP LOCKED, so two ticks never take the same one. A
lease runs out if a worker dies, and the task is picked up again until it has used its
attempts.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import DailyUsage, ModelCall, Task

LEASE = timedelta(minutes=3)
KEEP_FINISHED = timedelta(days=7)
KEEP_MODEL_CALLS = timedelta(days=60)


def retry_delay(attempts: int) -> timedelta:
    """2, 8, 32 minutes, then at most 2 hours."""
    return min(timedelta(minutes=2 * 4 ** (attempts - 1)), timedelta(hours=2))


async def enqueue(
    session: AsyncSession,
    kind: str,
    payload: dict[str, Any],
    *,
    idempotency_key: str,
    run_after: datetime | None = None,
    priority: int = 0,
) -> bool:
    """Add a task unless one with the same key exists. Returns whether it was added."""
    statement = (
        insert(Task)
        .values(
            kind=kind,
            payload=payload,
            idempotency_key=idempotency_key,
            run_after=run_after or text("now()"),
            priority=priority,
        )
        .on_conflict_do_nothing(index_elements=["idempotency_key"])
        .returning(Task.id)
    )
    return (await session.scalar(statement)) is not None


@dataclass(frozen=True)
class LeasedTask:
    """A task a worker holds. Plain values, so they survive a rollback."""

    id: int
    kind: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int

    @property
    def attempts_left(self) -> bool:
        return self.attempts < self.max_attempts


async def lease_next(session: AsyncSession, now: datetime | None = None) -> LeasedTask | None:
    now = now or datetime.now(UTC)
    due = (
        select(Task.id)
        .where(
            Task.attempts < Task.max_attempts,
            or_(
                (Task.status == "queued") & (Task.run_after <= now),
                (Task.status == "running") & (Task.leased_until < now),
            ),
        )
        .order_by(Task.priority.desc(), Task.run_after, Task.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    statement = (
        update(Task)
        .where(Task.id == due)
        .values(
            status="running",
            attempts=Task.attempts + 1,
            leased_until=now + LEASE,
            updated_at=now,
        )
        .returning(Task.id, Task.kind, Task.payload, Task.attempts, Task.max_attempts)
        .execution_options(synchronize_session=False)
    )
    row = (await session.execute(statement)).one_or_none()
    return LeasedTask(*row) if row else None


async def mark_done(session: AsyncSession, task_id: int, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    await session.execute(
        update(Task)
        .where(Task.id == task_id)
        .values(status="done", leased_until=None, last_error=None, finished_at=now, updated_at=now)
    )


async def mark_failed(
    session: AsyncSession,
    task: LeasedTask,
    error: str,
    *,
    retryable: bool,
    retry_at: datetime | None = None,
    now: datetime | None = None,
) -> None:
    """Retry later with backoff, or give up when the error is final or attempts run out."""
    now = now or datetime.now(UTC)
    if retryable and task.attempts_left:
        again = now + retry_delay(task.attempts)
        values: dict[str, Any] = {
            "status": "queued",
            "run_after": max(again, retry_at) if retry_at else again,
        }
    else:
        values = {"status": "failed", "finished_at": now}
    await session.execute(
        update(Task)
        .where(Task.id == task.id)
        .values(leased_until=None, last_error=error[:2000], updated_at=now, **values)
    )


async def expire_abandoned(session: AsyncSession, now: datetime | None = None) -> int:
    """Fail tasks whose last attempt died mid-run with no attempts left."""
    now = now or datetime.now(UTC)
    result = await session.execute(
        update(Task)
        .where(
            Task.status == "running",
            Task.leased_until < now,
            Task.attempts >= Task.max_attempts,
        )
        .values(status="failed", finished_at=now, updated_at=now, last_error="Ran out of time.")
        .returning(Task.id)
    )
    return len(result.all())


async def prune(session: AsyncSession, now: datetime | None = None) -> int:
    """Delete finished tasks and old counts. Returns how many tasks went."""
    now = now or datetime.now(UTC)
    await session.execute(delete(ModelCall).where(ModelCall.created_at < now - KEEP_MODEL_CALLS))
    await session.execute(delete(DailyUsage).where(DailyUsage.day < (now - KEEP_FINISHED).date()))
    result = await session.execute(
        delete(Task)
        .where(Task.status.in_(("done", "failed")), Task.finished_at < now - KEEP_FINISHED)
        .returning(Task.id)
    )
    return len(result.all())
