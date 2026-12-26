"""What someone's CV and letters look like, with a preview of their own."""

import asyncio
import uuid
from base64 import b64encode
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime

from fastapi import APIRouter

from landswell.api.files import set_in_type, typesetting
from landswell.api.problems import LIMIT, NONE, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    CvPieceOut,
    DesignOut,
    PaperIn,
    PreviewIn,
    PreviewOut,
    ReadingIn,
    ReadingOut,
    ShorterOut,
    SpareOut,
    TypefaceOut,
)
from landswell.applications import board
from landswell.core.auth import CurrentUserDep
from landswell.core.db import SessionDep
from landswell.cv.changes import key_of, key_of_own
from landswell.cv.document import kinds_in_order, language_written
from landswell.cv.shorter import spare
from landswell.cv.wording import WORDINGS, Headed
from landswell.db import repositories
from landswell.db.models import Profile
from landswell.insights.market import often_asked
from landswell.jobs.search import read_viewer
from landswell.profile.store import ProfileParts, read_parts
from landswell.typeset import store
from landswell.typeset.advice import MOST_ADVISED
from landswell.typeset.design import (
    COLOURS,
    TYPEFACES,
    Choices,
    Part,
    measures,
    styles_for,
)
from landswell.typeset.example import example_cv, example_letter, example_names
from landswell.typeset.fit import NEARLY_EMPTY, enough
from landswell.typeset.ink import Ink
from landswell.typeset.pages import pictures
from landswell.typeset.paper import CvPaper, Paper, title_of
from landswell.typeset.plain import as_text
from landswell.typeset.reading import odd_headings, read_back
from landswell.typeset.tex import left_out

router = APIRouter(prefix="/design", tags=["design"], responses=ERROR_RESPONSES)


@router.get("")
async def read_design(user: CurrentUserDep, session: SessionDep) -> DesignOut:
    """What they chose, and what the styles have when they choose nothing else."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    today = await board.today_for(session, user.id)
    parts = await read_parts(session, user.id)
    # Everyone has skills and languages, sooner or later.
    has = {"skills", "languages", *(item.kind for item in parts.items)}
    if profile.own_sections:
        has.add("own")
    order: list[Part] = ["skills", *kinds_in_order(parts, today), "languages", "own"]
    written = language_written(profile, parts)
    shown: list[Part] = [part for part in order if part in has]
    headed: list[Headed] = [part for part in shown if part != "own"]
    if profile.summary:
        headed.append("summary")
    return DesignOut(
        choices=await store.read_choices(session, user.id),
        styles=styles_for(written),
        typefaces={
            name: TypefaceOut(size=face.size, small_caps=face.small_caps)
            for name, face in TYPEFACES.items()
        },
        colours=COLOURS,
        usual_order=order,
        parts=shown,
        summary=bool(profile.summary),
        pieces=list(_pieces(profile, parts)),
        headings={language: dict(words.headings) for language, words in WORDINGS.items()},
        uploaded_headings=await store.headings_they_had(session, user.id, headed),
        skills=len(parts.skills),
        language=written,
        signature=await store.read_signature(session, user.id),
        file_names=example_names(profile.full_name, written, today),
    )


def _pieces(profile: Profile, parts: ProfileParts) -> Iterator[CvPieceOut]:
    """In the order they have on the profile."""
    for item in parts.items:
        yield CvPieceOut(
            key=key_of(item),
            part=item.kind,  # type: ignore[arg-type]
            name=item.title,
            about=item.organization or "",
            start_date=item.start_date,
            end_date=item.end_date,
            is_current=item.is_current,
            on_cv=item.on_cv,
        )
    for own in profile.own_sections:
        yield CvPieceOut(
            key=key_of_own(own["heading"]),
            part="own",
            name=own["heading"],
            about="",
            start_date=None,
            end_date=None,
            is_current=False,
            on_cv=own.get("on_cv", True),
        )


@router.put("")
async def save_design(body: Choices, user: CurrentUserDep, session: SessionDep) -> Choices:
    await repositories.get_or_create_profile(session, user.id, user.email)
    await store.save_choices(session, user.id, body)
    return body


@router.put("/signature")
async def save_signature(body: Ink, user: CurrentUserDep, session: SessionDep) -> Ink:
    """It stands above their name in every letter, as long as the design has room for one."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await store.save_signature(session, user.id, body)
    await session.commit()
    return body


@router.delete("/signature", status_code=204)
async def delete_signature(user: CurrentUserDep, session: SessionDep) -> None:
    await store.save_signature(session, user.id, None)
    await session.commit()


@router.post("/preview", responses={**NONE, **LIMIT})
async def preview(body: PreviewIn, user: CurrentUserDep, session: SessionDep) -> PreviewOut:
    """Their CV or letter as it'd be with these choices, without saving them. Someone who has
    none yet sees the made-up person's."""
    paper, application, example = await _paper(session, user, body)
    design = body.choices.design(paper.written)
    fitted = await set_in_type(session, user.id, paper, design)
    printed = fitted.printed
    theirs = body.show == "cv" and not example
    asks = theirs and design.pages is None and printed.pages > 1
    return PreviewOut(
        pages=[b64encode(page).decode() for page in await pictures(printed.pdf)],
        size=measures(design, fitted.squeeze).size,
        tighter=fitted.tighter,
        fits=fitted.fits,
        crowded=theirs and not application and fitted.crowded,
        advice=await store.advice_on(session, user.id, fitted.length) if asks else None,
        nearly_empty=printed.pages > 1 and printed.last_page < NEARLY_EMPTY,
        left_out=left_out(paper, design),
        odd_headings=odd_headings(paper.cv, design) if isinstance(paper, CvPaper) else [],
        title=title_of(paper),
        application=application,
        example=example,
    )


@router.post("/shorter", responses=LIMIT)
async def shorter(body: Choices, user: CurrentUserDep, session: SessionDep) -> ShorterOut:
    """What they could take off their CV so that it fits on as many pages as they want. When they
    haven't said how many, that's as many as the guides say."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    paper = await store.own_cv(session, profile)
    design = body.design(paper.written)
    pages = design.pages or MOST_ADVISED
    wanted = await often_asked(session, await read_viewer(session, user.id))
    today = await board.today_for(session, user.id)
    could_go = spare(profile, await read_parts(session, user.id), wanted, today)
    async with typesetting(session, user.id):
        gone = await enough(paper, design, pages, [each.key for each in could_go])
    return ShorterOut(
        pages=pages,
        spare=[SpareOut.model_validate(each) for each in could_go if each.key in gone],
    )


@router.post("/reading", responses={**NONE, **LIMIT})
async def reading(body: ReadingIn, user: CurrentUserDep, session: SessionDep) -> ReadingOut:
    """What software gets out of the PDF, and whether everything on it comes through."""
    paper, _, _ = await _paper(session, user, body)
    design = (body.choices or await store.read_choices(session, user.id)).design(paper.written)
    pdf = (await set_in_type(session, user.id, paper, design)).printed.pdf
    read = await asyncio.to_thread(read_back, pdf, paper, design)
    return ReadingOut(text=read.text, parts=read.parts, plain=as_text(paper, design))


async def _paper(
    session: SessionDep, user: CurrentUserDep, wanted: PaperIn
) -> tuple[Paper, uuid.UUID | None, bool]:
    """With the application it's for, and whether it's the made-up person's."""
    paper, application = await _own(session, user, wanted)
    if paper:
        return paper, application, False
    today = datetime.now(UTC).date()
    if wanted.show == "cv":
        return example_cv(today), None, True
    # With their own signature, so they see that it's there.
    ink = await store.read_signature(session, user.id)
    return replace(example_letter(today), ink=ink), None, True


async def _own(
    session: SessionDep, user: CurrentUserDep, wanted: PaperIn
) -> tuple[Paper | None, uuid.UUID | None]:
    """What they have to show, and which application it's for."""
    if wanted.show == "letter":
        found = await store.last_letter(session, user.id, wanted.application)
        return (await store.letter_for(session, *found), found[0].id) if found else (None, None)
    if wanted.application:
        with in_plain_words():
            application = await board.find(session, user.id, wanted.application)
        paper = await store.cv_for(session, application)
    else:
        profile = await repositories.get_or_create_profile(session, user.id, user.email)
        paper = await store.own_cv(session, profile)
    if paper.cv.skills or paper.cv.sections:
        return paper, wanted.application
    return None, None
