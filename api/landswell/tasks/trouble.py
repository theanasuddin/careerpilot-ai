"""What keeps going wrong in the background, for whoever looks after the app.

Nobody sees these on a page: an employer who moved to another job board, a model that a
provider took down, a database that fills up. What a model or a board does wrong once is left
to the retries.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import Company, ModelCall, Task
from landswell.db.repositories import read_setting
from landswell.llm.plain import tidy_line

DAY = timedelta(days=1)
# Boards are fetched every four hours, so these have failed about six times in a row.
UNREAD = DAY
# With more boards than this in trouble it's hardly the employers.
MOST_BOARDS = 3
# A model with fewer questions than this in a day may only have had bad luck.
ENOUGH_QUESTIONS = 3
# Supabase's free plan has 500 MB, and turns a database that's full read-only.
FREE_MEGABYTES, GETTING_FULL = 500, 400
# The scheduler runs every minute.
SILENT = timedelta(minutes=30)
LAST_TICK = "last_tick"

# What it means when a task has failed for good: for one, for several, and how many of them it
# takes in a day. Boards have a check of their own.
_TASKS = {
    "read_cv": ("A CV couldn't be read", "{} CVs couldn't be read", 1),
    "daily_round": ("A daily round failed", "{} daily rounds failed", 1),
    "alert_look": ("A look for new jobs failed", "{} looks for new jobs failed", 1),
    "closing_note": ("A note on a closing job failed", "{} notes on closing jobs failed", 1),
    "interview_note": ("A note on an interview failed", "{} notes on interviews failed", 1),
    "week_note": ("A weekly email failed", "{} weekly emails failed", 1),
    "send_email": ("An email didn't go out", "{} emails didn't go out", 1),
    "demo_day": ("The demo is still at yesterday", "The demo failed to begin a day {} times", 1),
    "demo_ahead": ("The demo gets nothing new", "The demo got nothing new {} times", 1),
    "prepare_interview": ("An interview isn't prepared", "{} interviews aren't prepared", 1),
    "keep_up_models": ("OpenRouter sent no list", "OpenRouter sent no list {} times", 1),
    # An ad in Finnish is still there to read, and the free models do run out some days.
    "english_ad": ("", "{} ads couldn't be put into English", 5),
}


@dataclass(frozen=True)
class Trouble:
    # The same trouble has the same key every day.
    key: str
    # "We can't read the jobs at Example Oy"
    title: str
    # "Not since 21 December. There's no board called 'example'."
    text: str


async def find_trouble(session: AsyncSession, now: datetime) -> list[Trouble]:
    return [
        *await _boards(session, now),
        *await _tasks(session, now),
        *await _models(session, now),
        *await _space(session),
    ]


async def last_tick(session: AsyncSession) -> datetime | None:
    """When the scheduler last got through a run."""
    said = await read_setting(session, LAST_TICK)
    return datetime.fromisoformat(said) if said else None


async def _boards(session: AsyncSession, now: datetime) -> list[Trouble]:
    watched = list(
        await session.scalars(
            select(Company).where(Company.on_watchlist).order_by(func.lower(Company.name))
        )
    )
    unread = [each for each in watched if (each.last_success_at or each.created_at) < now - UNREAD]
    if len(unread) > MOST_BOARDS:
        names = ", ".join(company.name for company in unread[:MOST_BOARDS])
        said = next((company.last_error for company in unread if company.last_error), None)
        title = f"We can't read {len(unread)} of {len(watched)} job boards"
        return [Trouble("boards", title, f"{names} and others. {_last(said)}")]
    return [
        Trouble(
            f"board:{company.slug}",
            f"We can't read the jobs at {company.name}",
            (
                f"Not since {company.last_success_at:%-d %B}. "
                if company.last_success_at
                else "It has never worked. "
            )
            + _last(company.last_error),
        )
        for company in unread
    ]


async def _tasks(session: AsyncSession, now: datetime) -> list[Trouble]:
    rows = await session.execute(
        select(Task.kind, Task.last_error)
        .where(Task.status == "failed", Task.finished_at > now - DAY, Task.kind != "fetch_board")
        .order_by(Task.finished_at.desc())
    )
    errors: dict[str, list[str | None]] = defaultdict(list)
    for kind, error in rows:
        errors[kind].append(error)
    found: list[Trouble] = []
    for kind, said in errors.items():
        one, several, enough = _TASKS.get(kind, (f"{kind} failed", f"{kind} failed {{}} times", 1))
        if len(said) >= enough:
            title = one if len(said) == 1 else several.format(len(said))
            found.append(Trouble(f"task:{kind}", title, _last(said[0])))
    return found


async def _models(session: AsyncSession, now: datetime) -> list[Trouble]:
    """Models without a single good answer in a day. One that's only used up for the day has
    said so, and that's no fault."""
    asked, worked = func.count(), func.count().filter(ModelCall.status == "ok")
    rows = await session.execute(
        select(
            ModelCall.provider,
            ModelCall.model,
            asked,
            func.max(ModelCall.id),
        )
        .where(
            ModelCall.created_at > now - DAY,
            ModelCall.status != "rate_limited",
            # What's wrong with someone's own account is for them to know, and they're told.
            ModelCall.provider != "openrouter",
        )
        .group_by(ModelCall.provider, ModelCall.model)
        .having(asked >= ENOUGH_QUESTIONS, worked == 0)
        .order_by(ModelCall.provider, ModelCall.model)
    )
    return [
        Trouble(
            f"model:{provider}/{model}",
            f"{model.split('/')[-1]} on {provider.capitalize()} gives no answers",
            f"Asked {count} times in a day. "
            + _last(await session.scalar(select(ModelCall.error).where(ModelCall.id == last))),
        )
        for provider, model, count, last in rows.all()
    ]


async def _space(session: AsyncSession) -> list[Trouble]:
    size = await session.scalar(select(func.pg_database_size(func.current_database())))
    megabytes = round((size or 0) / 1024 / 1024)
    if megabytes < GETTING_FULL:
        return []
    return [
        Trouble(
            "database",
            "The database is almost full",
            f"It holds {megabytes} MB, and {FREE_MEGABYTES} MB are free. Once it's full, "
            "nothing can be saved any more.",
        )
    ]


def _last(error: str | None) -> str:
    """The first line of an error is enough to know where to look."""
    lines = (error or "").strip().splitlines()
    return f"The last error: {tidy_line(lines[0], 200)}" if lines else "There's no error on file."
