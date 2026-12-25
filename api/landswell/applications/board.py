"""Moving an application along, and keeping the history of what happened to it.

The web app and the agent both go through here, so the history says who did what.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Literal, get_args
from zoneinfo import ZoneInfo

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import (
    Application,
    ApplicationCv,
    ApplicationEvent,
    ApplicationText,
    Interview,
    InterviewQuestion,
    Preferences,
)

Stage = Literal["saved", "applied", "interview", "offer", "closed"]
Outcome = Literal["accepted", "rejected", "no_answer", "withdrawn"]

ORDER: dict[str, int] = {"saved": 0, "applied": 1, "interview": 2, "offer": 3, "closed": 4}
# Going back this soon after a move corrects it, so the history keeps only where it ended. Going
# on doesn't: that's how someone adds a job they applied to a while ago.
SLIP = timedelta(minutes=10)


class NoSuchApplication(Exception):
    """There's none with this ID, or it's someone else's."""


class NoSuchNote(Exception):
    """It isn't one of this application's notes."""


async def today_for(session: AsyncSession, user_id: uuid.UUID) -> date:
    """The day it is where the person lives."""
    zone = await session.scalar(select(Preferences.timezone).where(Preferences.user_id == user_id))
    return datetime.now(ZoneInfo(zone) if zone else UTC).date()


async def keep(
    session: AsyncSession,
    user_id: uuid.UUID,
    job_id: int,
    *,
    reason: str | None = None,
    by_agent: bool = False,
    run_id: uuid.UUID | None = None,
) -> Application:
    """Put a job on the person's list. One that's there already stays where it is, and gets
    the agent's reason when there's a new one."""
    added = await session.scalar(
        insert(Application)
        .values(user_id=user_id, job_id=job_id, reason=reason, run_id=run_id)
        .on_conflict_do_nothing(index_elements=["user_id", "job_id"])
        .returning(Application.id)
    )
    mine = (Application.user_id == user_id, Application.job_id == job_id)
    if added:
        session.add(
            ApplicationEvent(application_id=added, kind="stage", stage="saved", by_agent=by_agent)
        )
    elif reason:
        await session.execute(update(Application).where(*mine).values(reason=reason, run_id=run_id))
    await session.flush()
    return (await session.execute(select(Application).where(*mine))).scalar_one()


async def count_stages(session: AsyncSession, user_id: uuid.UUID) -> dict[Stage, int]:
    """How many jobs someone has at each stage, in the order an application takes."""
    rows = await session.execute(
        select(Application.stage, func.count())
        .where(Application.user_id == user_id)
        .group_by(Application.stage)
    )
    counts = {stage: count for stage, count in rows}
    stages: tuple[Stage, ...] = get_args(Stage)
    return {stage: counts[stage] for stage in stages if stage in counts}


async def let_go(session: AsyncSession, user_id: uuid.UUID, job_id: int) -> bool:
    """Take a job off the list again, unless there's something in its application. Returns
    whether it's off."""
    mine = (Application.user_id == user_id, Application.job_id == job_id)
    await session.execute(delete(Application).where(*mine, Application.started.is_(False)))
    return await session.scalar(select(Application.id).where(*mine)) is None


async def find(
    session: AsyncSession, user_id: uuid.UUID, application_id: uuid.UUID, *, to_change: bool = False
) -> Application:
    query = select(Application).where(
        Application.id == application_id, Application.user_id == user_id
    )
    if to_change:
        # Two moves at the same moment would each add an event after the same one.
        query = query.with_for_update().execution_options(populate_existing=True)
    if (application := await session.scalar(query)) is None:
        raise NoSuchApplication
    return application


async def move(
    session: AsyncSession,
    application: Application,
    stage: Stage,
    outcome: Outcome | None = None,
    *,
    today: date,
    by_agent: bool = False,
) -> None:
    """Take an application to another stage, and write that down."""
    if (stage, outcome) == (application.stage, application.outcome):
        return
    came_from = application.stage
    corrected = await _write_down_move(session, application, stage, outcome, by_agent=by_agent)
    application.stage, application.outcome = stage, outcome
    if stage == "applied" and not (application.applied_on and (corrected or came_from != "saved")):
        application.applied_on = today
    passed = application.next_on is not None and application.next_on < today
    onwards = ORDER[came_from] < ORDER[stage] < ORDER["closed"]
    # What someone planned to do before they applied is done now, and so is a step whose day
    # has passed by the time they move on.
    if onwards and (came_from == "saved" or passed):
        application.next_step = application.next_on = None
    await see_if_started(session, application)


async def plan(
    session: AsyncSession, application: Application, step: str | None, on: date | None
) -> None:
    """Set what to do next. None when there's nothing to do for now."""
    application.next_step, application.next_on = step, on
    await see_if_started(session, application)


async def see_if_started(session: AsyncSession, application: Application) -> None:
    """Someone has started on an application once there's more in it than their bookmark. From
    then on it takes a question to get rid of it."""
    events = await session.scalar(
        select(func.count()).where(ApplicationEvent.application_id == application.id)
    )
    written = await session.scalar(
        select(
            exists().where(ApplicationText.application_id == application.id)
            | exists().where(ApplicationCv.application_id == application.id)
            | exists().where(Interview.application_id == application.id)
            | exists().where(InterviewQuestion.application_id == application.id)
        )
    )
    application.started = application.next_step is not None or (events or 0) > 1 or bool(written)


async def write_down(
    session: AsyncSession, application: Application, kind: str, text: str | None = None
) -> None:
    """Add to the history that a letter, an answer or a CV is ready. Doing it again soon after
    counts as the same event."""
    now = datetime.now(UTC)
    await session.execute(
        delete(ApplicationEvent).where(
            ApplicationEvent.application_id == application.id,
            ApplicationEvent.kind == kind,
            ApplicationEvent.text.is_not_distinct_from(text),
            ApplicationEvent.at > now - SLIP,
        )
    )
    session.add(ApplicationEvent(application_id=application.id, kind=kind, text=text, at=now))
    await see_if_started(session, application)


async def _write_down_move(
    session: AsyncSession,
    application: Application,
    stage: Stage,
    outcome: Outcome | None,
    *,
    by_agent: bool,
) -> bool:
    """Add the move to the history. Returns whether it only corrected the one before."""
    now = datetime.now(UTC)
    moves = (
        await session.scalars(
            select(ApplicationEvent)
            .where(
                ApplicationEvent.application_id == application.id, ApplicationEvent.kind == "stage"
            )
            .order_by(ApplicationEvent.at.desc(), ApplicationEvent.id.desc())
            .limit(2)
        )
    ).all()
    if (
        len(moves) == 2
        and moves[0].at > now - SLIP
        and moves[0].by_agent == by_agent
        and ORDER[stage] <= ORDER[application.stage]
    ):
        last, before = moves
        if (before.stage, before.outcome) == (stage, outcome):
            await session.delete(last)
            application.moved_at = before.at
        else:
            last.stage, last.outcome, last.at = stage, outcome, now
            application.moved_at = now
        return True
    session.add(
        ApplicationEvent(
            application_id=application.id,
            kind="stage",
            stage=stage,
            outcome=outcome,
            by_agent=by_agent,
            at=now,
        )
    )
    application.moved_at = now
    return False


# Notes


async def add_note(
    session: AsyncSession, application: Application, text: str, *, by_agent: bool = False
) -> None:
    session.add(
        ApplicationEvent(application_id=application.id, kind="note", text=text, by_agent=by_agent)
    )
    await see_if_started(session, application)


async def edit_note(
    session: AsyncSession, application: Application, event_id: int, text: str
) -> None:
    note = await _note(session, application, event_id)
    if note.text != text:
        note.text, note.edited_at = text, func.now()


async def delete_note(session: AsyncSession, application: Application, event_id: int) -> None:
    await session.delete(await _note(session, application, event_id))
    await see_if_started(session, application)


async def _note(session: AsyncSession, application: Application, event_id: int) -> ApplicationEvent:
    note = await session.get(ApplicationEvent, event_id)
    if note is None or note.application_id != application.id or note.kind != "note":
        raise NoSuchNote
    return note


async def history(session: AsyncSession, application: Application) -> Sequence[ApplicationEvent]:
    """The newest first."""
    return (
        await session.scalars(
            select(ApplicationEvent)
            .where(ApplicationEvent.application_id == application.id)
            .order_by(ApplicationEvent.at.desc(), ApplicationEvent.id.desc())
        )
    ).all()
