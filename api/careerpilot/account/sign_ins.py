"""Supabase Auth's own table of people who can sign in, in the `auth` schema.

There's no such table without Supabase, on a laptop or in the tests. Everyone who shows a
valid token has an account there.
"""

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.core.errors import ApiError

_THERE = text("select to_regclass('auth.users') is not null")


async def is_known(session: AsyncSession, user_id: uuid.UUID) -> bool:
    """A token stays valid for up to an hour, also when the account it's for has been deleted."""
    if not await session.scalar(_THERE):
        return True
    known = text("select exists (select 1 from auth.users where id = :user_id)")
    return bool(await session.scalar(known, {"user_id": user_id}))


def deleted() -> ApiError:
    return ApiError(401, "account_deleted", "This account has been deleted.")


async def delete(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Their sessions and linked GitHub accounts go with it. The caller commits."""
    if await session.scalar(_THERE):
        gone = text("delete from auth.users where id = :user_id")
        await session.execute(gone, {"user_id": user_id})
