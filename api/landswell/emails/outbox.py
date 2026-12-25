"""Emails on their way out. Each is stored first and sent by a task of its own, so a mail server
that's down for a while costs nothing but time, and nobody gets the same email twice."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal, cast

from sqlalchemy import delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import Email, Preferences, Profile
from landswell.emails.page import Page, as_html, as_plain
from landswell.emails.send import REFUSED_ADDRESS, NotSent, as_message, send
from landswell.tasks.errors import TaskError
from landswell.tasks.queue import enqueue

SEND_EMAIL = "send_email"
# The last two go to whoever looks after the app, whatever people's settings say.
Kind = Literal["welcome", "daily", "alert", "closing", "interview", "week", "owner", "message"]
TO_THE_OWNER = ("owner", "message")
# Those that someone can do without, and what switches each of them off.
SWITCHES: dict[Kind, str] = {
    "daily": "digest_enabled",
    "alert": "alerts_enabled",
    "closing": "closing_enabled",
    "interview": "interview_enabled",
    "week": "weekly_enabled",
}
# Before anything else that nobody waits for.
PRIORITY = 8
# This morning's jobs are no news in the evening.
GOOD_FOR = timedelta(hours=12)
KEEP = timedelta(days=30)


async def put(
    session: AsyncSession, page: Page, *, kind: Kind, key: str, user_id: uuid.UUID | None
) -> uuid.UUID | None:
    """Store an email for the scheduler to send. None when there's one with this key already."""
    email_id = await session.scalar(
        insert(Email)
        .values(
            user_id=user_id,
            kind=kind,
            key=key,
            subject=page.subject,
            plain=as_plain(page),
            html=as_html(page),
        )
        .on_conflict_do_nothing(index_elements=["key"])
        .returning(Email.id)
    )
    if email_id:
        await enqueue(
            session,
            SEND_EMAIL,
            {"email_id": str(email_id)},
            idempotency_key=f"{SEND_EMAIL}:{email_id}",
            priority=PRIORITY,
        )
    return email_id


async def send_stored(session: AsyncSession, settings: Settings, email_id: uuid.UUID) -> None:
    """Commits. Raises TaskError when it didn't go out."""
    email = await session.get(Email, email_id)
    if email is None or email.status != "ready":
        return
    ours = email.kind in TO_THE_OWNER
    # Nobody but the person themselves may get the link that stops their emails.
    wants = None if ours else await session.get(Preferences, email.user_id)
    to = await _address(session, settings, email)
    if to is None or not (ours or _still_wanted(email, wants)):
        await session.delete(email)
        await session.commit()
        return
    if email.kind != "message" and email.created_at < datetime.now(UTC) - GOOD_FOR:
        email.status, email.error = "failed", "By the time we could send it, it was old news."
        await session.commit()
        return
    try:
        await _deliver(session, settings, email, to, wants)
    except NotSent as exc:
        raise TaskError(str(exc), retryable=not exc.for_good) from exc


async def send_now(
    session: AsyncSession, settings: Settings, page: Page, user_id: uuid.UUID
) -> None:
    """For someone who waits for it. Commits. Raises NotSent, and then nobody tries again."""
    email = Email(
        user_id=user_id,
        kind="daily",
        key=f"try:{uuid.uuid4()}",
        subject=page.subject,
        plain=as_plain(page),
        html=as_html(page),
    )
    session.add(email)
    await session.flush()
    wants = await session.get(Preferences, user_id)
    to = await _address(session, settings, email)
    if to is None:
        raise NotSent("There's no address to send it to.", for_good=True)
    await _deliver(session, settings, email, to, wants, once=True)


async def _deliver(
    session: AsyncSession,
    settings: Settings,
    email: Email,
    to: str,
    wants: Preferences | None,
    *,
    once: bool = False,
) -> None:
    """Commits. When it doesn't go out, people can see in their settings why nothing came."""
    switch = email.kind in SWITCHES
    message = as_message(
        settings,
        to=to,
        subject=email.subject,
        plain=email.plain,
        html=email.html,
        key=str(email.id),
        stop_url=stop_url(settings, wants, email.kind) if wants and switch else None,
        reply_to=await _their_address(session, email) if email.kind == "message" else None,
    )
    this = update(Email).where(Email.id == email.id)
    # A mail server can take a few seconds, and we don't hold a connection that long.
    await session.commit()
    try:
        await send(settings, message)
    except NotSent as exc:
        status = "failed" if once or exc.for_good else "ready"
        await session.execute(this.values(status=status, error=str(exc)))
        await session.commit()
        raise
    await session.execute(this.values(status="sent", sent_at=datetime.now(UTC), error=None))
    await session.commit()


async def why_stuck(session: AsyncSession, now: datetime) -> str | None:
    """Why the last email that we tried in a day didn't go out. None when it did."""
    last = await session.scalar(
        select(Email)
        .where(
            Email.created_at > now - timedelta(days=1),
            or_(Email.status == "sent", Email.error.is_not(None)),
            Email.error.is_distinct_from(REFUSED_ADDRESS),
        )
        .order_by(Email.created_at.desc())
        .limit(1)
    )
    return last.error if last else None


async def prune_emails(session: AsyncSession, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    gone = await session.execute(
        delete(Email).where(Email.created_at < now - KEEP).returning(Email.id)
    )
    return len(gone.all())


def off_url(settings: Settings, wants: Preferences) -> str:
    """Works without signing in, and does nothing until they press a button there."""
    return f"{settings.web_url}/emails/off?token={wants.email_token}"


def stop_url(settings: Settings, wants: Preferences, kind: str) -> str:
    """For the button that mail programs show beside the sender. They ask people first, and then
    they post to this, which stops the emails of that kind at once."""
    return f"{settings.web_url}/emails/stop/{wants.email_token}?kind={kind}"


async def _address(session: AsyncSession, settings: Settings, email: Email) -> str | None:
    if email.kind in TO_THE_OWNER:
        return settings.owner_email
    return await _their_address(session, email)


async def _their_address(session: AsyncSession, email: Email) -> str | None:
    return await session.scalar(select(Profile.email).where(Profile.user_id == email.user_id))


def _still_wanted(email: Email, wants: Preferences | None) -> bool:
    switch = SWITCHES.get(cast(Kind, email.kind))
    return wants is not None and (switch is None or getattr(wants, switch))
