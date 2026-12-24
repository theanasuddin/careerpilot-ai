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


async def renew_invitation(session: AsyncSession, email: str) -> None:
    """Supabase only sends sign-in links to a confirmed address. The link in an invitation confirms
    it, but only for an hour, and whoever comes later could ask for a new link and never get one.

    So asking for one confirms the address of someone who was invited. That lets nobody else in,
    because the new link goes to the same inbox as the invitation. The caller commits."""
    if await session.scalar(_THERE):
        confirmed = text(
            "update auth.users set email_confirmed_at = now(), updated_at = now() "
            "where email = lower(:email) and invited_at is not null "
            "and email_confirmed_at is null and deleted_at is null"
        )
        await session.execute(confirmed, {"email": email})


async def delete(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Their sessions and linked GitHub accounts go with it. The caller commits."""
    if await session.scalar(_THERE):
        gone = text("delete from auth.users where id = :user_id")
        await session.execute(gone, {"user_id": user_id})
