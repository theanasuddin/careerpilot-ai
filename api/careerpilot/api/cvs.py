"""CVs: what to change on one for a job, and the finished thing on paper."""

import uuid
from collections.abc import AsyncIterator
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, Response
from fastapi.sse import EventSourceResponse

from careerpilot.api.problems import LIMIT, NONE, NOT_NOW, Responses, in_plain_words
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    CvChangeOut,
    CvDecisionIn,
    CvDocumentOut,
    CvEntryIn,
    CvOut,
    CvWordingIn,
    DiffPartOut,
    SourceLineOut,
    WritingStepOut,
)
from careerpilot.applications import board
from careerpilot.core.auth import CurrentUserDep, not_in_the_demo
from careerpilot.core.db import SessionDep
from careerpilot.core.live import Live
from careerpilot.cv import store
from careerpilot.cv.changes import TEXTS, Change, diff
from careerpilot.cv.document import Cv, compose
from careerpilot.db import repositories
from careerpilot.db.models import Application, Job, Profile
from careerpilot.db.usage import DAILY_LIMITS, left_today
from careerpilot.documents.extract import MIME_TYPES
from careerpilot.profile.store import read_parts

router = APIRouter(tags=["cvs"], responses=ERROR_RESPONSES)

WORD = MIME_TYPES["docx"]
_A_FILE: Responses = {200: {"content": {WORD: {}}, "description": "A Word file"}}


def _change(change: Change) -> CvChangeOut:
    return CvChangeOut(
        id=change.id,
        kind=change.kind,
        state=change.state,
        before=list(change.before),
        after=list(change.after),
        diff=[DiffPartOut.model_validate(part) for part in diff(change.was, change.text)]
        if change.kind in TEXTS
        else [],
        why=change.why,
        ad=[SourceLineOut(text=line.text, where=line.where) for line in change.ad],
        doubts=list(change.doubts),
        by_hand=change.by_hand,
    )


async def _out(session: SessionDep, application: Application, found: store.Look) -> CvOut:
    row = found.row
    return CvOut(
        status=row.status if row else "none",  # type: ignore[arg-type]
        cv=CvDocumentOut.model_validate(found.marked),
        changes=[_change(change) for change in found.changes],
        open=found.count("open"),
        accepted=found.count("accepted"),
        pages=found.final.pages,
        gaps=list(found.gaps),
        can_write=found.can_write,
        steps=[WritingStepOut(**step) for step in row.steps] if row else [],
        made_by=row.made_by if row else None,
        problem=row.problem if row else None,  # type: ignore[arg-type]
        retry_at=row.retry_at if row else None,
        left=await left_today(session, application.user_id, "suggest_cv"),
        a_day=DAILY_LIMITS["suggest_cv"],
        updated_at=row.updated_at if row else None,
    )


async def _mine(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> Application:
    with in_plain_words():
        return await board.find(session, user.id, application_id)


async def _mine_to_change(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> Application:
    with in_plain_words():
        return await board.find(session, user.id, application_id, to_change=True)


type Mine = Annotated[Application, Depends(_mine)]
type MineToChange = Annotated[Application, Depends(_mine_to_change)]


@router.get("/applications/{application_id}/cv", responses=NONE)
async def read_cv(application: Mine, session: SessionDep) -> CvOut:
    """The CV for one job, with every change in its place."""
    return await _out(session, application, await store.look(session, application))


async def _begun(
    application: MineToChange, session: SessionDep, request: Request
) -> AsyncIterator[Live]:
    application_id = application.id
    with in_plain_words():
        await store.begin(session, application)
    state = request.app.state
    async with store.write(state.sessionmaker, state.settings, application_id) as live:
        yield live


@router.post(
    "/applications/{application_id}/cv",
    response_class=EventSourceResponse,
    responses={**NONE, **NOT_NOW, **LIMIT},
    dependencies=[
        not_in_the_demo(
            "The demo asks no models. You can change any line of this CV yourself. To see what a "
            "model suggests, open the CV for Kaarnavene Labs."
        )
    ],
)
async def suggest_changes(
    live: Annotated[Live, Depends(_begun)], request: Request
) -> AsyncIterator[CvOut]:
    """Look for what to change. The answer is a stream: the whole CV again after every step.
    What the person accepted or skipped before stays.

    Closing the stream doesn't stop it. GET the CV to see how it went.
    """
    async for _ in live.changes():
        async with request.app.state.sessionmaker() as session:
            if application := await session.get(Application, live.id):
                yield await _out(session, application, await store.look(session, application))


@router.put("/applications/{application_id}/cv/changes/{change_id}", responses={**NONE, **NOT_NOW})
async def decide_on_change(
    change_id: str, body: CvDecisionIn, application: MineToChange, session: SessionDep
) -> CvOut:
    """Accept a change, skip it, or open it again."""
    with in_plain_words():
        found = await store.decide(session, application, change_id, body.state)
    return await _out(session, application, found)


@router.post("/applications/{application_id}/cv/accept", responses={**NONE, **NOT_NOW})
async def accept_all_changes(application: MineToChange, session: SessionDep) -> CvOut:
    """Accept what's still open, but for those with something that only the person can tell."""
    with in_plain_words():
        found = await store.accept_all(session, application)
    return await _out(session, application, found)


@router.put("/applications/{application_id}/cv/wording", responses={**NONE, **NOT_NOW})
async def write_by_hand(body: CvWordingIn, application: MineToChange, session: SessionDep) -> CvOut:
    """A headline, a summary or a line in the person's own words, or a line less."""
    with in_plain_words():
        found = await store.write_by_hand(session, application, body.kind, body.line, body.text)
    return await _out(session, application, found)


@router.put("/applications/{application_id}/cv/entries/{key}", responses={**NONE, **NOT_NOW})
async def leave_out_entry(
    key: str, body: CvEntryIn, application: MineToChange, session: SessionDep
) -> CvOut:
    """Do without a job, a project or a degree on this CV, or put it back."""
    with in_plain_words():
        found = await store.leave_out(session, application, key, out=body.left_out)
    return await _out(session, application, found)


@router.delete("/applications/{application_id}/cv", responses={**NONE, **NOT_NOW})
async def start_over(application: MineToChange, session: SessionDep) -> CvOut:
    """Forget every change."""
    with in_plain_words():
        found = await store.start_over(session, application)
    return await _out(session, application, found)


# On paper


@router.get("/applications/{application_id}/cv/final", responses=NONE)
async def read_final_cv(application: Mine, session: SessionDep) -> CvDocumentOut:
    """The CV with the changes that were accepted, to print."""
    return CvDocumentOut.model_validate((await store.look(session, application)).final)


@router.get("/applications/{application_id}/cv/word", responses={**NONE, **_A_FILE})
async def cv_as_word(application: Mine, session: SessionDep) -> Response:
    final = (await store.look(session, application)).final
    job = await session.get_one(Job, application.job_id)
    profile = await session.get_one(Profile, application.user_id)
    return _word_file(final, profile, f"CV, {job.company_name}")


@router.get("/profile/cv")
async def read_profile_as_cv(user: CurrentUserDep, session: SessionDep) -> CvDocumentOut:
    """The whole profile as a CV, for no job in particular."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    return CvDocumentOut.model_validate(compose(profile, await read_parts(session, user.id)))


@router.get("/profile/cv/word", responses=_A_FILE)
async def profile_as_word(user: CurrentUserDep, session: SessionDep) -> Response:
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    return _word_file(compose(profile, await read_parts(session, user.id)), profile, "CV")


def _word_file(cv: Cv, profile: Profile, name: str) -> Response:
    # It takes a moment to load, and few requests need it.
    from careerpilot.cv.word import cv_to_word
    from careerpilot.letters.word import sender_of

    return Response(
        cv_to_word(cv, sender_of(profile)),
        media_type=WORD,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(f'{name}.docx')}"},
    )
