"""The email about a job that just came in and fits very well."""

from collections.abc import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from landswell.agent.answer import JobNote
from landswell.agent.jobs import read_jobs
from landswell.core.config import Settings
from landswell.db.models import Preferences
from landswell.emails.page import Jobs, Lead, Link, Page
from landswell.emails.parts import job_card, named, small_links, the_ad
from landswell.jobs.search import Viewer


async def write_alert(
    session: AsyncSession, settings: Settings, viewer: Viewer, notes: Sequence[JobNote]
) -> Page | None:
    """None when there's no job to tell about."""
    by_job = {note.job_id: note for note in notes}
    rows = await read_jobs(session, viewer, by_job)
    if not rows:
        return None
    wants = await session.get_one(Preferences, viewer.user_id)
    zone = ZoneInfo(wants.timezone)
    today = datetime.now(zone).date()
    count, others = len(rows), len(rows) - 1
    first = min(row.job.first_seen_at for row in rows).astimezone(zone)
    day = "today" if first.date() == today else "yesterday"
    best, *rest = [
        job_card(row, viewer, today, settings.web_url, by_job[row.job.id]) for row in rows
    ]
    return Page(
        subject=f"New: {named(rows[0].job)}" + (f", and {others} more" if others else ""),
        preview=by_job[rows[0].job.id].text,
        heading=f"{count} new jobs that fit you well" if others else "A new job that fits you well",
        date=f"{today:%A %-d %B}",
        summary=f"We found {'the first one' if others else 'it'} {day} at {first:%-H:%M}.",
        blocks=(
            Lead(best, buttons=(Link("See the job", best.url), *the_ad(rows[0].job))),
            Jobs(tuple(rest)),
        ),
        small_print=(
            f"You get one of these when a new job scores {wants.alert_threshold} or more, "
            "at most every four hours."
        ),
        small_links=small_links(settings, wants),
    )
