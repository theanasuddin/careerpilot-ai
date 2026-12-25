"""The first email after someone has signed in for the first time: what to do first, and in what
order. Once and never again, so there's nothing to switch off."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Text, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import Email, Preferences, Profile
from landswell.emails.outbox import put
from landswell.emails.page import Buttons, Item, Link, Listing, Page, Steps

# Whoever came before we had this email doesn't need it any more.
JUST_CAME = timedelta(hours=12)


async def put_welcomes(
    session: AsyncSession, settings: Settings, now: datetime | None = None
) -> int:
    """Leave one for everyone who's new. The caller commits."""
    now = now or datetime.now(UTC)
    key = func.concat("welcome:", cast(Profile.user_id, Text))
    new = await session.scalars(
        select(Preferences)
        .join(Profile, Profile.user_id == Preferences.user_id)
        .where(
            Profile.email.is_not(None),
            Profile.created_at > now - JUST_CAME,
            ~select(Email.id).where(Email.key == key).exists(),
        )
    )
    count = 0
    for wants in new.all():
        page, key_ = write_welcome(settings, wants), f"welcome:{wants.user_id}"
        added = await put(session, page, kind="welcome", key=key_, user_id=wants.user_id)
        count += added is not None
    return count


def write_welcome(settings: Settings, wants: Preferences) -> Page:
    web = settings.web_url
    return Page(
        subject="Welcome to Landswell: three things to do first",
        preview="Your CV, the jobs you want, and your first picks.",
        heading="Welcome to Landswell",
        date="",
        summary="These three things take about five minutes. After that it looks for jobs every "
        "day, and you hear from it when there's something to say.",
        blocks=(
            Steps(
                (
                    Item(
                        "Upload your CV",
                        "A PDF or a Word file. You check what the app read in it, and then it's "
                        "your profile.",
                        f"{web}/documents",
                    ),
                    Item(
                        "Say which jobs and places you want",
                        "Job titles, towns or countries, and how often you'd like to work from "
                        "home.",
                        f"{web}/settings#preferences",
                    ),
                    Item(
                        "Look at your first picks",
                        "They come a minute or two later: up to five jobs, each with a reason.",
                        f"{web}/today",
                    ),
                )
            ),
            Buttons((Link("Upload your CV", f"{web}/documents"),)),
            Listing(
                "Good to know",
                (
                    Item(
                        "Nothing goes out without you",
                        "The app drafts letters and emails. You approve them, and you send them.",
                    ),
                    Item(
                        "What it keeps is yours",
                        "You can download all of it, or delete your account, in Settings.",
                        f"{web}/privacy",
                    ),
                    Item(
                        f"The daily email comes at {wants.digest_hour}:00",
                        "Only on days when there's a job for you, or something coming up.",
                        f"{web}/settings#emails",
                    ),
                ),
            ),
        ),
        small_print="You get this once, because you've just signed in for the first time.",
        small_links=(
            Link("Choose your emails", f"{web}/settings#emails"),
            Link("What Landswell keeps about you", f"{web}/privacy"),
        ),
    )
