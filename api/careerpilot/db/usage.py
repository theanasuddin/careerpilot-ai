"""Daily limits, so one person can't use up everyone's free models in a morning."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import DailyUsage

Action = Literal[
    "read_cv",
    "add_job",
    "explain_match",
    "run_agent",
    "write_letter",
    "write_answer",
    "write_sentence",
    "suggest_cv",
    "try_email",
]
DAILY_LIMITS: dict[Action, int] = {
    "read_cv": 5,
    "add_job": 20,
    "explain_match": 15,
    # About five questions to a model each, and the models take some 300 a day.
    "run_agent": 10,
    # Up to three questions each.
    "write_letter": 8,
    "write_answer": 12,
    "write_sentence": 40,
    # Up to two questions each.
    "suggest_cv": 8,
    "try_email": 3,
}


async def use_one(session: AsyncSession, user_id: uuid.UUID, action: Action) -> bool:
    """Count one use today. Returns False, counting nothing, when the limit is reached."""
    statement = (
        insert(DailyUsage)
        .values(user_id=user_id, action=action, day=datetime.now(UTC).date(), used=1)
        .on_conflict_do_update(
            index_elements=["user_id", "action", "day"],
            set_={"used": DailyUsage.used + 1},
            where=DailyUsage.used < DAILY_LIMITS[action],
        )
        .returning(DailyUsage.used)
    )
    return await session.scalar(statement) is not None


async def give_back(session: AsyncSession, user_id: uuid.UUID, action: Action) -> None:
    """Don't count the last use, because nothing came of it."""
    await session.execute(
        update(DailyUsage)
        .where(
            DailyUsage.user_id == user_id,
            DailyUsage.action == action,
            DailyUsage.day == datetime.now(UTC).date(),
            DailyUsage.used > 0,
        )
        .values(used=DailyUsage.used - 1)
        .execution_options(synchronize_session=False)
    )


async def left_today(session: AsyncSession, user_id: uuid.UUID, action: Action) -> int:
    used = await session.scalar(
        select(DailyUsage.used).where(
            DailyUsage.user_id == user_id,
            DailyUsage.action == action,
            DailyUsage.day == datetime.now(UTC).date(),
        )
    )
    return max(DAILY_LIMITS[action] - (used or 0), 0)
