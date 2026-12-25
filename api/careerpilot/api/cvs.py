"""CVs: what to change on one for a job, what people notice, and the finished thing on paper."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.sse import EventSourceResponse
from sqlalchemy import select

from careerpilot.api.files import A_FILE, FileFormat, file_of, set_in_type
from careerpilot.api.problems import LIMIT, NONE, NOT_NOW, in_plain_words
from careerpilot.api.profile import full_profile
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    CvChangeOut,
    CvDecisionIn,
    CvDocumentOut,
    CvEntriesIn,
    CvEntryIn,
    CvLengthOut,
    CvOut,
    CvWordingIn,
    DiffPartOut,
    FullProfileOut,
    NoticeLeftIn,
    NoticeOut,
    NoticesOut,
    SourceLineOut,
    TypoIn,
    WritingStepOut,
)
from careerpilot.applications import board
from careerpilot.core.auth import CurrentUserDep, not_in_the_demo
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.core.live import Live
from careerpilot.cv import store
from careerpilot.cv.changes import TEXTS, Change, diff
from careerpilot.cv.document import language_written
from careerpilot.cv.entries import put_on_cv
from careerpilot.cv.noticed import notices
from careerpilot.cv.typos import correct
from careerpilot.db import repositories
from careerpilot.db.models import Application, Preferences
from careerpilot.db.usage import DAILY_LIMITS, left_today
from careerpilot.profile.store import read_parts
from careerpilot.typeset.store import cv_for, own_cv, read_choices

router = APIRouter(tags=["cvs"], responses=ERROR_RESPONSES)

# Of the things someone wants to leave the way they are, the last ones they said so about.
MOST_LEFT = 200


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
        skills_left_out=found.skills_left_out,
        gaps=list(found.gaps),
        can_write=found.can_write,
        new_wordings=found.new_wordings,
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


# Their CV for no job in particular


@router.put("/profile/cv/entries", responses=NONE)
async def keep_off_cv(
    body: CvEntriesIn, user: CurrentUserDep, session: SessionDep
) -> FullProfileOut:
    """Keep jobs, projects or sections of their own off every CV, or put them on it again. They
    stay on the profile."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    if not await put_on_cv(session, user.id, body.keys, on=not body.left_out):
        raise ApiError(404, "not_found", "That isn't on your profile any more.")
    await session.commit()
    return await full_profile(session, user)


# What people notice


@router.get("/profile/cv/noticed")
async def read_notices(user: CurrentUserDep, session: SessionDep) -> NoticesOut:
    """What people would miss in their CV, or stumble over. An empty profile has none yet."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    parts = await read_parts(session, user.id)
    if not parts.items and not parts.skills:
        return NoticesOut(notices=[])
    design = (await read_choices(session, user.id)).design(language_written(profile, parts))
    found = notices(profile, parts, design, await board.today_for(session, user.id))
    left = (await repositories.get_preferences(session, user.id)).cv_left_as_is
    return NoticesOut(
        notices=[NoticeOut(**asdict(notice), left=notice.key in left) for notice in found]
    )


@router.put("/profile/cv/noticed", status_code=204)
async def leave_notice(body: NoticeLeftIn, user: CurrentUserDep, session: SessionDep) -> None:
    """Say that something is fine the way it is, or that it isn't after all."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    theirs = Preferences.user_id == user.id
    left = await session.scalar(select(Preferences.cv_left_as_is).where(theirs).with_for_update())
    keys = [key for key in left or [] if key != body.key]
    if body.left:
        keys = [*keys, body.key][-MOST_LEFT:]
    await repositories.save_quietly(session, theirs, {"cv_left_as_is": keys})


@router.post("/profile/cv/noticed/correct", responses=NONE)
async def correct_typo(body: TypoIn, user: CurrentUserDep, session: SessionDep) -> FullProfileOut:
    """Put a typo right, everywhere it stands on the profile."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    parts = await read_parts(session, user.id)
    if not await correct(session, profile, parts, body.word, body.meant):
        raise ApiError(404, "not_found", "That word isn't on your profile any more.")
    await session.commit()
    return await full_profile(session, user)


# On paper


@router.get("/applications/{application_id}/cv/length", responses={**NONE, **LIMIT})
async def measure_cv(application: Mine, session: SessionDep) -> CvLengthOut:
    """How many pages the PDF takes. Only LaTeX can tell, so it's set in type to find out."""
    paper = await cv_for(session, application)
    design = (await read_choices(session, application.user_id)).design(paper.written)
    fitted = await set_in_type(session, application.user_id, paper, design)
    return CvLengthOut(pages=fitted.printed.pages, at_most=design.pages)


@router.get(
    "/applications/{application_id}/cv/{format}",
    response_class=Response,
    responses={**NONE, **LIMIT, **A_FILE},
)
async def cv_as_file(format: FileFormat, application: Mine, session: SessionDep) -> Response:
    """The CV for one job, with the changes that were accepted."""
    paper = await cv_for(session, application)
    return await file_of(session, application.user_id, paper, format)


@router.get("/profile/cv/{format}", response_class=Response, responses={**LIMIT, **A_FILE})
async def profile_as_file(
    format: FileFormat, user: CurrentUserDep, session: SessionDep
) -> Response:
    """The whole profile as a CV, for no job in particular."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    return await file_of(session, user.id, await own_cv(session, profile), format)
