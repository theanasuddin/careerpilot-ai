"""Daily limits, so one person can't use up everyone's free models in a morning."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import DailyUsage

Action = Literal["read_cv", "add_job"]
DAILY_LIMITS: dict[Action, int] = {"read_cv": 5, "add_job": 20}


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


async def left_today(session: AsyncSession, user_id: uuid.UUID, action: Action) -> int:
    used = await session.scalar(
        select(DailyUsage.used).where(
            DailyUsage.user_id == user_id,
            DailyUsage.action == action,
            DailyUsage.day == datetime.now(UTC).date(),
        )
    )
    return max(DAILY_LIMITS[action] - (used or 0), 0)
