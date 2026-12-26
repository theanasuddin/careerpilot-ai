"""Daily limits, so one person can't use up everyone's free models in a morning."""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal, get_args

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import DailyUsage

# What everyone gets so much of per day.
Share = Literal[
    "read_cv",
    "add_job",
    "open_link",
    "read_picture",
    "add_employer",
    "explain_match",
    "run_agent",
    "write_letter",
    "write_answer",
    "write_sentence",
    "suggest_cv",
    "prepare_interview",
    "practise_answer",
    "hear_answer",
    "try_email",
]
Action = Literal[
    Share, "send_message", "set_document", "add_attachment", "change_in_demo", "watch_letter"
]
SHARES: tuple[Share, ...] = get_args(Share)

DAILY_LIMITS: dict[Action, int] = {
    "read_cv": 5,
    "add_job": 20,
    # A page of another site, which takes us up to 20 seconds.
    "open_link": 40,
    # One question to a model, about a screenshot or a scan of an ad.
    "read_picture": 10,
    # Each brings a whole board of jobs, for everyone.
    "add_employer": 5,
    "explain_match": 15,
    # About five questions to a model each, and the models take some 300 a day.
    "run_agent": 10,
    # Up to three questions each.
    "write_letter": 8,
    "write_answer": 12,
    "write_sentence": 40,
    # Up to two questions each.
    "suggest_cv": 8,
    # One question each. Practising is what these are for, so there's room for a long evening.
    "prepare_interview": 8,
    "practise_answer": 40,
    # A recording of up to three minutes. The free plan hears 7,200 seconds a day.
    "hear_answer": 30,
    "try_email": 3,
    "send_message": 10,
    # Previews and PDFs. Each takes our server up to a second, and it has 4 hours a month.
    "set_document": 300,
    # Certificates and the like. Each can take one question to a small model.
    "add_attachment": 40,
    # Nobody changes this much by hand in a day. A script might, and the free database is small.
    "change_in_demo": 500,
    # The demo's letter is a recording, so this asks no model. There are twelve of them.
    "watch_letter": 40,
}


def _today() -> date:
    return datetime.now(UTC).date()


def next_day() -> datetime:
    """When the counting starts again."""
    return datetime.combine(_today() + timedelta(days=1), time(), UTC)


async def use_one(session: AsyncSession, user_id: uuid.UUID, action: Action) -> bool:
    """Count one use today. Returns False, counting nothing, when the limit is reached."""
    statement = (
        insert(DailyUsage)
        .values(user_id=user_id, action=action, day=_today(), used=1)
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
            DailyUsage.day == _today(),
            DailyUsage.used > 0,
        )
        .values(used=DailyUsage.used - 1)
        .execution_options(synchronize_session=False)
    )


async def left_today(session: AsyncSession, user_id: uuid.UUID, action: Action) -> int:
    return (await all_left_today(session, user_id))[action]


async def all_left_today(session: AsyncSession, user_id: uuid.UUID) -> dict[Action, int]:
    rows = await session.execute(
        select(DailyUsage.action, DailyUsage.used).where(
            DailyUsage.user_id == user_id, DailyUsage.day == _today()
        )
    )
    used = {action: times for action, times in rows}
    return {action: max(most - used.get(action, 0), 0) for action, most in DAILY_LIMITS.items()}
