"""Certificates, diplomas, references and work samples: what each one is, what it can add to the
profile, what of it nobody needs to see, and the file itself under a proper name."""

import asyncio
import logging
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import UTC, datetime
from functools import partial
from typing import Annotated, get_args

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from sqlalchemy import select

from landswell.api.files import streamed
from landswell.api.problems import Responses
from landswell.api.schemas import (
    ERROR_RESPONSES,
    ArrivedIn,
    AttachmentAddedOut,
    AttachmentDetailOut,
    AttachmentIn,
    AttachmentListOut,
    AttachmentOut,
    CoverIn,
    ErrorOut,
    FactsIn,
    PaperFactOut,
    SpotOut,
)
from landswell.applications import board
from landswell.attachments import pages, service
from landswell.attachments.advice import called
from landswell.attachments.facts import Fact, accept, facts_in
from landswell.attachments.kinds import file_names, label
from landswell.attachments.pages import Spot
from landswell.attachments.recognise import misplaced
from landswell.core.auth import CurrentUserDep, not_in_the_demo
from landswell.core.config import Settings
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.cv.document import language_written
from landswell.db import repositories
from landswell.db.models import Attachment, Profile
from landswell.db.usage import DAILY_LIMITS, use_one
from landswell.documents.extract import MIME_TYPES, UnreadableFile
from landswell.documents.identity import PrivateKind
from landswell.documents.storage import CvStorage, StorageError
from landswell.profile.store import read_parts

log = logging.getLogger(__name__)

router = APIRouter(
    prefix="/attachments",
    tags=["attachments"],
    responses={
        **ERROR_RESPONSES,
        404: {"model": ErrorOut, "description": "No such document"},
        502: {"model": ErrorOut, "description": "The file storage didn't answer"},
    },
)
_NO_ROOM: Responses = {
    409: {"model": ErrorOut, "description": "Too many documents, or too much of them"},
    429: {"model": ErrorOut, "description": "Today's documents are used up"},
}
_NOT_FROM_A_VISITOR = not_in_the_demo(
    "The demo doesn't take files. With an account, a certificate is sorted and named in a second, "
    "and it offers your profile what's in it."
)
# As wide as half of a large screen, and as an icon.
_WIDE, _SMALL = 1240, 240


def _storage(request: Request, user: CurrentUserDep) -> CvStorage:
    return CvStorage(request.app.state.settings, user.access_token)


Storage = Annotated[CvStorage, Depends(_storage)]


async def _own(attachment_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> Attachment:
    attachment = await session.scalar(
        select(Attachment)
        .where(Attachment.id == attachment_id, Attachment.user_id == user.id)
        .execution_options(populate_existing=True)
    )
    if attachment is None:
        raise ApiError(404, "not_found", "We couldn't find that document. It may be deleted.")
    return attachment


Mine = Annotated[Attachment, Depends(_own)]


@contextmanager
def in_plain_words() -> Iterator[None]:
    try:
        yield
    except UnreadableFile as exc:
        raise ApiError(422, "file_unreadable", str(exc)) from exc
    except service.TooMany as exc:
        raise ApiError(409, "too_many_documents", str(exc)) from exc
    except StorageError as exc:
        log.error("The storage of a document: %s", exc)
        raise ApiError(
            502, "storage_unavailable", "We couldn't get to your files. Try again in a minute."
        ) from exc


def what_it_shows(attachment: Attachment) -> list[PrivateKind]:
    """What nobody needs to see, and what isn't under a bar."""
    bars = service.spots_of(attachment.covered)
    private = service.spots_of(attachment.private)
    seen = {spot.kind for spot in private if spot.kind and not pages.is_under(spot, bars)}
    return [kind for kind in get_args(PrivateKind) if kind in seen]


def _out(attachment: Attachment, name: str, facts: Sequence[Fact]) -> dict[str, object]:
    return {
        "id": attachment.id,
        "kind": attachment.kind,
        "title": attachment.title,
        "issuer": attachment.issuer,
        "issued_on": attachment.issued_on,
        "language": attachment.language,
        "label": label(called(attachment)),
        "name": f"{name}.pdf",
        "file_name": attachment.file_name,
        "size_bytes": attachment.covered_bytes or attachment.size_bytes,
        "pages": attachment.pages,
        "is_scan": attachment.is_scan,
        "signed": attachment.signed,
        "shows": what_it_shows(attachment),
        "covered": bool(attachment.covered),
        "checked": attachment.checked_at is not None,
        "offers": len(facts),
        "created_at": attachment.created_at,
    }


async def _facts_of(
    session: SessionDep, user: CurrentUserDep, attachment: Attachment
) -> tuple[list[Fact], str]:
    """What it can add to the profile, and what it's called when it goes out."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    parts = await read_parts(session, user.id)
    written = language_written(profile, parts)
    person = profile.full_name or ""
    today = await board.today_for(session, user.id)
    everything = await service.all_of(session, user.id)
    names = file_names(person, [called(each) for each in everything], written)
    name = next(
        name for each, name in zip(everything, names, strict=True) if each.id == attachment.id
    )
    # The rules look for many words, and a thesis has many pages.
    facts = await asyncio.to_thread(
        facts_in, attachment, parts, today,
        person=person, written=written, stories=profile.stories,
    )  # fmt: skip
    return facts, name


async def _detail(
    session: SessionDep, user: CurrentUserDep, attachment: Attachment
) -> AttachmentDetailOut:
    facts, name = await _facts_of(session, user, attachment)
    return AttachmentDetailOut.model_validate(
        {
            **_out(attachment, name, facts),
            "link": attachment.link,
            "looks_like": None
            if attachment.checked_at
            else misplaced(attachment.plain_text, attachment.file_name),
            "is_read": bool(attachment.plain_text),
            "read_by": attachment.read_by,
            "found": [_spot(spot) for spot in service.spots_of(attachment.private)],
            "bars": [_spot(spot) for spot in service.spots_of(attachment.covered)],
            "facts": [PaperFactOut.model_validate(fact, from_attributes=True) for fact in facts],
        }
    )


def _spot(spot: Spot) -> SpotOut:
    return SpotOut(**asdict(spot))


@router.get("")
async def list_attachments(user: CurrentUserDep, session: SessionDep) -> AttachmentListOut:
    """The newest first."""
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    parts = await read_parts(session, user.id)
    written = language_written(profile, parts)
    person = profile.full_name or ""
    today = await board.today_for(session, user.id)
    everything = await service.all_of(session, user.id)
    names = file_names(person, [called(each) for each in everything], written)
    _, bytes_used = await service.kept(session, user.id)

    def look() -> list[AttachmentOut]:
        offers = partial(facts_in, person=person, written=written, stories=profile.stories)
        return [
            AttachmentOut.model_validate(_out(each, name, offers(each, parts, today)))
            for each, name in zip(everything, names, strict=True)
        ]

    return AttachmentListOut(
        items=await asyncio.to_thread(look),
        bytes_used=bytes_used,
        bytes_at_most=service.MAX_BYTES,
        items_at_most=service.MAX_ATTACHMENTS,
    )


async def _use_one(session: SessionDep, user: CurrentUserDep) -> None:
    await repositories.get_or_create_profile(session, user.id, user.email)
    if not await use_one(session, user.id, "add_attachment"):
        raise ApiError(
            429,
            "daily_limit",
            f"You've added {DAILY_LIMITS['add_attachment']} documents today. Go on tomorrow.",
        )


@router.post("", responses=_NO_ROOM, dependencies=[_NOT_FROM_A_VISITOR])
async def add_attachment(
    request: Request,
    files: Annotated[list[UploadFile], File()],
    user: CurrentUserDep,
    session: SessionDep,
    storage: Storage,
    file_name: Annotated[str, Form(max_length=300)] = "",
) -> AttachmentAddedOut:
    """A PDF, or photos of the pages in their order, up to 4 MB together. It's sorted at once."""
    if len(files) > service.MAX_PHOTOS:
        raise ApiError(
            422, "too_many_files", f"Up to {service.MAX_PHOTOS} photos make one document."
        )
    parts = [await file.read(service.MAX_FILE_BYTES + 1) for file in files]
    if sum(map(len, parts)) > service.MAX_FILE_BYTES:
        raise ApiError(422, "file_too_large", "This is over 4 MB.")
    if not all(parts):
        raise ApiError(422, "file_empty", "This file is empty.")
    await _use_one(session, user)
    today = await board.today_for(session, user.id)
    settings: Settings = request.app.state.settings
    with in_plain_words():
        attachment, is_new = await service.add(
            session, settings, storage, user.id, file_name or files[0].filename or "", parts, today
        )
    detail = await _detail(session, user, attachment)
    return AttachmentAddedOut(**detail.model_dump(), was_there=not is_new)


@router.post("/arrived", responses=_NO_ROOM, dependencies=[_NOT_FROM_A_VISITOR])
async def add_large_attachment(
    request: Request,
    body: ArrivedIn,
    user: CurrentUserDep,
    session: SessionDep,
    storage: Storage,
) -> AttachmentAddedOut:
    """A PDF of up to 20 MB, which the browser has put into the person's own folder, because so
    much doesn't fit through here. A heavy scan gets lighter."""
    await _use_one(session, user)
    today = await board.today_for(session, user.id)
    settings: Settings = request.app.state.settings
    with in_plain_words():
        attachment, is_new = await service.add_arrived(
            session, settings, storage, user.id, body.name, body.file_name, today
        )
    detail = await _detail(session, user, attachment)
    return AttachmentAddedOut(**detail.model_dump(), was_there=not is_new)


@router.get("/{attachment_id}")
async def read_attachment(
    attachment: Mine, user: CurrentUserDep, session: SessionDep
) -> AttachmentDetailOut:
    return await _detail(session, user, attachment)


@router.put("/{attachment_id}")
async def say_what_it_is(
    body: AttachmentIn, attachment: Mine, user: CurrentUserDep, session: SessionDep
) -> AttachmentDetailOut:
    """Put right what we made of it, or say that it's right."""
    for name, value in body.model_dump().items():
        setattr(attachment, name, value)
    attachment.checked_at = datetime.now(UTC)
    await session.commit()
    return await _detail(session, user, attachment)


@router.post("/{attachment_id}/facts")
async def settle_facts(
    body: FactsIn, attachment: Mine, user: CurrentUserDep, session: SessionDep
) -> AttachmentDetailOut:
    """Put some of what it says on the profile, or say that it doesn't belong there."""
    facts, _ = await _facts_of(session, user, attachment)
    taken = [fact for fact in facts if fact.key in body.take]
    if len(taken) < len(set(body.take)):
        raise ApiError(409, "changed", "Your profile has changed since. Have another look.")
    if taken:
        profile = await session.get_one(Profile, user.id)
        parts = await read_parts(session, user.id)
        await accept(session, user.id, parts, taken, profile.stories)
        await session.refresh(profile)
    if body.drop or body.bring_back:
        left = [key for key in attachment.declined if key not in {*body.drop, *body.bring_back}]
        attachment.declined = [*left, *body.drop][-service.MOST_DECLINED :]
    await session.commit()
    return await _detail(session, user, attachment)


@router.put("/{attachment_id}/bars")
async def cover_places(
    body: CoverIn, attachment: Mine, user: CurrentUserDep, session: SessionDep, storage: Storage
) -> AttachmentDetailOut:
    """Put black bars over what nobody needs to see. Only copies that go out have them, and the
    page below is gone from those."""
    if any(bar.page >= attachment.pages for bar in body.bars):
        raise ApiError(422, "no_such_page", "It doesn't have that many pages.")
    known = service.spots_of(attachment.private)
    bars: list[Spot] = []
    for bar in body.bars:
        drawn = Spot(**bar.model_dump())
        # What we found keeps its name, so that the page can say what's under it.
        found = next((spot for spot in known if pages.is_under(spot, [drawn])), drawn)
        bars.append(replace(drawn, kind=found.kind))
    with in_plain_words():
        await service.cover(storage, attachment, bars)
    await session.commit()
    return await _detail(session, user, attachment)


@router.get(
    "/{attachment_id}/pages/{number}",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}, "description": "The page as a picture"}},
)
async def show_page(
    attachment: Mine,
    storage: Storage,
    number: int,
    small: Annotated[bool, Query()] = False,
    bare: Annotated[bool, Query()] = False,
) -> Response:
    """One page, from 1 on, with its black bars. `bare` leaves those away, to put them elsewhere."""
    if not 1 <= number <= attachment.pages:
        raise ApiError(404, "not_found", "It doesn't have that page.")
    bars: Sequence[Spot] = () if bare else service.spots_of(attachment.covered)
    with in_plain_words():
        data = await service.original_of(storage, attachment)
        shown = await asyncio.to_thread(
            pages.picture, data, number - 1, _SMALL if small else _WIDE, bars
        )
    return Response(shown, media_type="image/jpeg")


@router.get(
    "/{attachment_id}/file",
    response_class=Response,
    responses={200: {"content": {MIME_TYPES["pdf"]: {}}, "description": "The PDF"}},
)
async def download_attachment(
    attachment: Mine, user: CurrentUserDep, session: SessionDep, storage: Storage
) -> Response:
    """The file under its proper name, with its black bars."""
    _, name = await _facts_of(session, user, attachment)
    with in_plain_words():
        data = await service.file_of(storage, attachment)
    return streamed(data, f"{name}.pdf", MIME_TYPES["pdf"])


@router.delete("/{attachment_id}", status_code=204)
async def delete_attachment(attachment: Mine, session: SessionDep, storage: Storage) -> None:
    """Delete it for good. What it has added to the profile stays there."""
    with in_plain_words():
        await service.delete(session, storage, attachment)
    await session.commit()
