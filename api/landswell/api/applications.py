"""The board: every job someone saved or applied to, and what happened since."""

import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter

from landswell.api.job_views import summary
from landswell.api.schemas import (
    ERROR_RESPONSES,
    ApplicationDetailOut,
    ApplicationIn,
    ApplicationListOut,
    ApplicationOut,
    ApplicationRefOut,
    CvStandingOut,
    ErrorOut,
    EventOut,
    InterviewOut,
    LetterStandingOut,
    NextStep,
    NoteIn,
    NotNowIn,
    NudgeOut,
)
from landswell.applications import board, nudges
from landswell.core.auth import CurrentUserDep
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.cv import store as cvs
from landswell.db import repositories
from landswell.db.models import Application, Interview
from landswell.interviews import planned
from landswell.jobs.search import JobRow, Viewer, read_viewer, select_jobs
from landswell.letters import store as letters

router = APIRouter(prefix="/applications", tags=["applications"], responses=ERROR_RESPONSES)

_NONE: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorOut, "description": "No such application"}
}


@contextmanager
def _in_plain_words() -> Iterator[None]:
    try:
        yield
    except board.NoSuchApplication as exc:
        raise ApiError(404, "not_found", "We couldn't find that application.") from exc
    except board.NoSuchNote as exc:
        raise ApiError(404, "not_found", "We couldn't find that note.") from exc


@dataclass(frozen=True)
class _Board:
    """How far the letters and the CVs are, the answers and the interviews, by application."""

    letters: Mapping[uuid.UUID, letters.Standing]
    answers: Mapping[uuid.UUID, int]
    cvs: Mapping[uuid.UUID, cvs.CvStanding]
    interviews: Mapping[uuid.UUID, Sequence[Interview]]
    # What the person's clock says.
    now: datetime


async def _read_board(session: SessionDep, user_id: uuid.UUID) -> _Board:
    return _Board(
        await letters.standings(session, user_id),
        await letters.answers_there(session, user_id),
        await cvs.standings(session, user_id),
        await planned.of_everyone(session, user_id),
        await planned.now_for(session, user_id),
    )


def interview_out(interview: Interview, now: datetime) -> InterviewOut:
    return InterviewOut(
        id=interview.id,
        name=interview.name,
        on=interview.held_on,
        at=interview.starts_at,
        kind=interview.kind,  # type: ignore[arg-type]
        minutes=interview.minutes,
        place=interview.place,
        people=interview.people,
        notes=interview.notes,
        over=planned.is_over(interview, now),
    )


def _out(row: JobRow, viewer: Viewer, there: _Board) -> ApplicationOut:
    application = row.application
    assert application is not None
    letter, cv = there.letters.get(application.id), there.cvs.get(application.id)
    ahead = planned.next_of(there.interviews.get(application.id, ()), there.now)
    return ApplicationOut(
        **ApplicationRefOut.model_validate(application).model_dump(),
        job=summary(row, viewer),
        # They're kept for someone who moves it back again.
        applied_on=application.applied_on if application.stage != "saved" else None,
        next=NextStep(text=application.next_step, on=application.next_on)
        if application.next_step and application.stage != "closed"
        else None,
        interview=interview_out(ahead, there.now)
        if ahead and application.stage != "closed"
        else None,
        letter=LetterStandingOut.model_validate(letter) if letter else None,
        cv=CvStandingOut.model_validate(cv) if cv else None,
        answers=there.answers.get(application.id, 0),
        moved_at=application.moved_at,
    )


async def detail_of(
    session: SessionDep, user_id: uuid.UUID, application_id: uuid.UUID
) -> ApplicationDetailOut:
    viewer = await read_viewer(session, user_id)
    with _in_plain_words():
        application = await board.find(session, user_id, application_id)
    found = await session.execute(
        select_jobs(user_id)
        .where(Application.id == application_id)
        .execution_options(populate_existing=True)
    )
    row, there = JobRow(*found.one()), await _read_board(session, user_id)
    return ApplicationDetailOut(
        **_out(row, viewer, there).model_dump(),
        apply_url=row.job.apply_url or row.job.url or None,
        interviews=[
            interview_out(each, there.now) for each in there.interviews.get(application_id, ())
        ],
        events=[
            EventOut.model_validate(event) for event in await board.history(session, application)
        ],
    )


@router.get("")
async def list_applications(user: CurrentUserDep, session: SessionDep) -> ApplicationListOut:
    """Every job on the person's list, wherever it is and whether or not the ad is still open."""
    viewer = await read_viewer(session, user.id)
    rows = await session.execute(
        select_jobs(user.id)
        .where(Application.id.is_not(None))
        .order_by(Application.moved_at.desc(), Application.id)
    )
    there = await _read_board(session, user.id)
    return ApplicationListOut(items=[_out(JobRow(*row), viewer, there) for row in rows])


@router.get("/nudges")
async def list_nudges(user: CurrentUserDep, session: SessionDep) -> list[NudgeOut]:
    """What slips on the board: letters that never went out, applications nobody answered."""
    found = await nudges.find_nudges(session, user.id)
    return [NudgeOut.model_validate(nudge) for nudge in found]


@router.put("/nudges/not-now", status_code=204)
async def put_off_nudge(body: NotNowIn, user: CurrentUserDep, session: SessionDep) -> None:
    await repositories.get_or_create_profile(session, user.id, user.email)
    await nudges.put_off(session, user.id, body.key)
    await session.commit()


@router.get("/{application_id}", responses=_NONE)
async def read_application(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> ApplicationDetailOut:
    return await detail_of(session, user.id, application_id)


@router.patch("/{application_id}", responses=_NONE)
async def change_application(
    application_id: uuid.UUID, body: ApplicationIn, user: CurrentUserDep, session: SessionDep
) -> ApplicationDetailOut:
    """Move it to another stage, or change its dates. Whatever is left out stays."""
    given = body.model_fields_set
    today = await board.today_for(session, user.id)
    # Midnight comes a day earlier in some places.
    if body.applied_on and body.applied_on > today + timedelta(days=1):
        raise ApiError(422, "invalid", "That day hasn't come yet.", field="applied_on")
    with _in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
    if body.stage:
        await board.move(session, application, body.stage, body.outcome, today=today)
    if "applied_on" in given:
        application.applied_on = body.applied_on
    if "next" in given:
        step = body.next
        await board.plan(session, application, step and step.text, step and step.on)
    await session.commit()
    return await detail_of(session, user.id, application_id)


@router.delete("/{application_id}", status_code=204, responses=_NONE)
async def remove_application(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> None:
    """Delete an application with its notes and its history. The job itself stays."""
    with _in_plain_words():
        application = await board.find(session, user.id, application_id)
    await session.delete(application)
    await session.commit()


@router.post("/{application_id}/notes", status_code=201, responses=_NONE)
async def add_note(
    application_id: uuid.UUID, body: NoteIn, user: CurrentUserDep, session: SessionDep
) -> ApplicationDetailOut:
    with _in_plain_words():
        application = await board.find(session, user.id, application_id)
    await board.add_note(session, application, body.text)
    await session.commit()
    return await detail_of(session, user.id, application_id)


@router.put("/{application_id}/notes/{note_id}", responses=_NONE)
async def edit_note(
    application_id: uuid.UUID,
    note_id: int,
    body: NoteIn,
    user: CurrentUserDep,
    session: SessionDep,
) -> ApplicationDetailOut:
    with _in_plain_words():
        application = await board.find(session, user.id, application_id)
        await board.edit_note(session, application, note_id, body.text)
    await session.commit()
    return await detail_of(session, user.id, application_id)


@router.delete("/{application_id}/notes/{note_id}", responses=_NONE)
async def delete_note(
    application_id: uuid.UUID, note_id: int, user: CurrentUserDep, session: SessionDep
) -> ApplicationDetailOut:
    with _in_plain_words():
        application = await board.find(session, user.id, application_id)
        await board.delete_note(session, application, note_id)
    await session.commit()
    return await detail_of(session, user.id, application_id)
