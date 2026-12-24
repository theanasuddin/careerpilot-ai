"""What people want to hear from us, and when."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Email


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
