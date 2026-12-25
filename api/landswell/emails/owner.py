"""An email to whoever looks after the app, when something in the background keeps failing.

It goes to OWNER_EMAIL, once a day at most, and the same trouble comes up once a week. When
the scheduler stands still or the mail server turns us away, it can't go out. The workflow
watch.yml looks at that from outside.
"""

import json
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.repositories import read_setting, write_setting
from landswell.emails.outbox import put
from landswell.emails.page import Buttons, Item, Link, Listing, Page
from landswell.tasks.queue import enqueue
from landswell.tasks.trouble import Trouble, find_trouble

OWNER_REPORT = "owner_report"
# Morning in Europe.
FROM_HOUR_UTC = 6
AGAIN = timedelta(days=7)
# When they last heard about what: {"board:example": "2026-12-23T06:00:12+00:00"}
TOLD = "owner_told"
WHAT_TO_DO = (
    "https://github.com/theanasuddin/landswell/blob/main/docs/deploy.md#when-something-fails"
)


async def queue_report(session: AsyncSession, now: datetime | None = None) -> bool:
    """A look at what keeps failing, once a day."""
    now = now or datetime.now(UTC)
    if now.astimezone(UTC).hour < FROM_HOUR_UTC:
        return False
    key = f"{OWNER_REPORT}:{now.astimezone(UTC):%Y-%m-%d}"
    return await enqueue(session, OWNER_REPORT, {}, idempotency_key=key)


async def put_report(session: AsyncSession, now: datetime | None = None) -> uuid.UUID | None:
    """Leave the email for the scheduler to send, if there's something they haven't heard
    about lately. Commits, and returns its ID."""
    now = now or datetime.now(UTC)
    trouble = await find_trouble(session, now)
    known = json.loads(await read_setting(session, TOLD) or "{}")
    # What has gone away and comes back is news again.
    told = {each.key: known[each.key] for each in trouble if each.key in known}
    email_id = None
    if any(datetime.fromisoformat(told.get(each.key, _NEVER)) < now - AGAIN for each in trouble):
        key = f"owner:{now.astimezone(UTC):%Y-%m-%d}"
        email_id = await put(session, _page(trouble, now), kind="owner", key=key, user_id=None)
        told = {each.key: now.isoformat() for each in trouble}
    await write_setting(session, TOLD, json.dumps(told))
    await session.commit()
    return email_id


_NEVER = "2000-01-01T00:00:00+00:00"


def _page(trouble: Sequence[Trouble], now: datetime) -> Page:
    count = len(trouble)
    return Page(
        subject=f"Landswell: {trouble[0].title if count == 1 else f'{count} things need a look'}",
        preview=trouble[0].text if count == 1 else ". ".join(each.title for each in trouble),
        heading="Something needs a look" if count == 1 else f"{count} things need a look",
        date=f"{now:%A %-d %B}",
        summary="This kept going wrong in the background. It won't go away by itself.",
        blocks=(
            Listing("", tuple(Item(each.title, each.text) for each in trouble)),
            Buttons((Link("What to do about it", WHAT_TO_DO),)),
        ),
        small_print=(
            "You get this because you look after Landswell: once a day at most, and about "
            "the same trouble once a week."
        ),
    )
