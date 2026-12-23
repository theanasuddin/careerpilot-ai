"""The board: every job someone saved or applied to, and what happened since."""

import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from fastapi import APIRouter

from careerpilot.api.job_views import summary
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    ApplicationDetailOut,
    ApplicationIn,
    ApplicationListOut,
    ApplicationOut,
    ApplicationRefOut,
    CvStandingOut,
    ErrorOut,
    EventOut,
    LetterStandingOut,
    NextStep,
    NoteIn,
    NotNowIn,
    NudgeOut,
)
from careerpilot.applications import board, nudges
from careerpilot.core.auth import CurrentUserDep
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.cv import store as cvs
from careerpilot.db import repositories
from careerpilot.db.models import Application
from careerpilot.jobs.search import JobRow, Viewer, read_viewer, select_jobs
from careerpilot.letters import store as letters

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
class _Papers:
    """How far the letters and the CVs are, by application."""

    letters: Mapping[uuid.UUID, letters.Standing]
    cvs: Mapping[uuid.UUID, cvs.CvStanding]


async def _papers(session: SessionDep, user_id: uuid.UUID) -> _Papers:
    return _Papers(await letters.standings(session, user_id), await cvs.standings(session, user_id))


def _out(row: JobRow, viewer: Viewer, papers: _Papers) -> ApplicationOut:
    application = row.application
    assert application is not None
    letter, cv = papers.letters.get(application.id), papers.cvs.get(application.id)
    return ApplicationOut(
        **ApplicationRefOut.model_validate(application).model_dump(),
        job=summary(row, viewer),
        # They're kept for someone who moves it back again.
        applied_on=application.applied_on if application.stage != "saved" else None,
        next=NextStep(text=application.next_step, on=application.next_on)
        if application.next_step and application.stage != "closed"
        else None,
        letter=LetterStandingOut.model_validate(letter) if letter else None,
        cv=CvStandingOut.model_validate(cv) if cv else None,
        moved_at=application.moved_at,
    )


async def _detail(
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
    row = JobRow(*found.one())
    return ApplicationDetailOut(
        **_out(row, viewer, await _papers(session, user_id)).model_dump(),
        apply_url=row.job.apply_url or row.job.url or None,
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
    papers = await _papers(session, user.id)
    return ApplicationListOut(items=[_out(JobRow(*row), viewer, papers) for row in rows])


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
    return await _detail(session, user.id, application_id)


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
    return await _detail(session, user.id, application_id)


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
    return await _detail(session, user.id, application_id)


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
    return await _detail(session, user.id, application_id)


@router.delete("/{application_id}/notes/{note_id}", responses=_NONE)
async def delete_note(
    application_id: uuid.UUID, note_id: int, user: CurrentUserDep, session: SessionDep
) -> ApplicationDetailOut:
    with _in_plain_words():
        application = await board.find(session, user.id, application_id)
        await board.delete_note(session, application, note_id)
    await session.commit()
    return await _detail(session, user.id, application_id)
