"""The interviews of an application: when, where and with whom."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Request, Response

from landswell.api.applications import detail_of
from landswell.api.problems import NONE, NOT_NOW
from landswell.api.problems import in_plain_words as _in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    ApplicationDetailOut,
    InterviewIn,
    InvitationIn,
    InvitationOut,
)
from landswell.applications import board
from landswell.core.auth import CurrentUserDep
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.db.models import Job, Preferences, Profile
from landswell.documents.naming import name_of_file
from landswell.interviews import planned
from landswell.interviews.calendar import as_calendar
from landswell.interviews.invitation import read_invitation
from landswell.interviews.store import get_ready_soon

router = APIRouter(tags=["interviews"], responses=ERROR_RESPONSES)

_A_CALENDAR: dict[int | str, dict[str, Any]] = {
    200: {"content": {"text/calendar": {}}, "description": "A file for a calendar"}
}


@contextmanager
def in_plain_words() -> Iterator[None]:
    try:
        with _in_plain_words():
            yield
    except planned.NoSuchInterview as exc:
        raise ApiError(404, "not_found", "We couldn't find that interview.") from exc
    except planned.TooManyInterviews as exc:
        said = f"There's room for {planned.MOST} interviews. Delete one you don't need."
        raise ApiError(409, "too_many_interviews", said) from exc


def _details(body: InterviewIn) -> planned.Details:
    return planned.Details(
        name=body.name,
        held_on=body.on,
        kind=body.kind,
        starts_at=body.at,
        minutes=body.minutes,
        place=body.place,
        people=tuple(body.people),
        notes=body.notes,
    )


@router.post("/interviews/read")
async def read_an_invitation(
    body: InvitationIn, user: CurrentUserDep, session: SessionDep
) -> InvitationOut:
    """What an invitation says. Rules read it, and nothing of it is kept."""
    profile = await session.get(Profile, user.id)
    now = await planned.now_for(session, user.id)
    said = read_invitation(body.text, now, me=profile and profile.full_name)
    return InvitationOut.model_validate(said)


@router.post(
    "/applications/{application_id}/interviews", status_code=201, responses={**NONE, **NOT_NOW}
)
async def add_interview(
    application_id: uuid.UUID, body: InterviewIn, user: CurrentUserDep, session: SessionDep
) -> ApplicationDetailOut:
    """The application goes on to the interviews, if it isn't there yet."""
    today = await board.today_for(session, user.id)
    with in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
        await planned.add(session, application, _details(body), today=today)
    if not user.in_demo:
        await get_ready_soon(session, application)
    await session.commit()
    return await detail_of(session, user.id, application_id)


@router.put("/interviews/{interview_id}", responses=NONE)
async def change_interview(
    interview_id: uuid.UUID, body: InterviewIn, user: CurrentUserDep, session: SessionDep
) -> ApplicationDetailOut:
    with in_plain_words():
        interview, application = await planned.find(session, user.id, interview_id)
    await planned.change(session, interview, _details(body))
    await session.commit()
    return await detail_of(session, user.id, application.id)


@router.delete("/interviews/{interview_id}", responses=NONE)
async def remove_interview(
    interview_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> ApplicationDetailOut:
    with in_plain_words():
        interview, application = await planned.find(session, user.id, interview_id)
    await planned.remove(session, interview, application)
    await session.commit()
    return await detail_of(session, user.id, application.id)


@router.get(
    "/interviews/{interview_id}/calendar",
    response_class=Response,
    responses={**NONE, **_A_CALENDAR},
)
async def calendar_file(
    interview_id: uuid.UUID, request: Request, user: CurrentUserDep, session: SessionDep
) -> Response:
    """The interview as a file that every calendar can open."""
    with in_plain_words():
        interview, application = await planned.find(session, user.id, interview_id)
    job = await session.get_one(Job, application.job_id)
    wants = await session.get(Preferences, user.id)
    text = as_calendar(
        interview,
        company=job.company_name,
        job=job.title,
        zone=wants.timezone if wants else "UTC",
        page=f"{request.app.state.settings.web_url}/applications/{application.id}/interview",
    )
    name = name_of_file("Interview", job.company_name)
    return Response(
        text.encode(),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}.ics"},
    )
