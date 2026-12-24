"""What people want to hear from us, and when."""

import uuid
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Email, Preferences


async def save_wishes(
    session: AsyncSession, whose: ColumnElement[bool], values: dict[str, Any]
) -> Preferences | None:
    """Commits. No score depends on these, so it doesn't count as a change to the preferences,
    which would have every job scored again."""
    saved = await session.scalar(
        update(Preferences)
        .where(whose)
        .values(**values, updated_at=Preferences.updated_at)
        .returning(Preferences)
        .execution_options(populate_existing=True)
    )
    await session.commit()
    return saved


async def is_a_timezone(session: AsyncSession, name: str) -> bool:
    """Whether the database knows it, which works out whose hour it is."""
    try:
        await session.scalar(select(func.timezone(name, func.now())))
    except DBAPIError:
        await session.rollback()
        return False
    return True


async def last_email(session: AsyncSession, user_id: uuid.UUID) -> Email | None:
    """The last one that went out, or that we couldn't send."""
    return await session.scalar(
        select(Email)
        .where(
            Email.user_id == user_id,
            # That one is from them.
            Email.kind != "message",
            or_(Email.status == "sent", Email.error.is_not(None)),
        )
        .order_by(Email.created_at.desc())
        .limit(1)
    )
