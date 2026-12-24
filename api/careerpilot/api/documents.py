"""Uploading a CV, having it read, checking the result and making it the profile."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, get_args

from fastapi import APIRouter, File, Request, UploadFile
from sqlalchemy import select

from careerpilot.api.profile import full_profile
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    DocumentDetailOut,
    DocumentListOut,
    DocumentOut,
    DownloadOut,
    ErrorOut,
    FullProfileOut,
    ProfileItemIn,
    ReadIn,
    ReviewedCvIn,
)
from careerpilot.core.auth import CurrentUserDep, not_in_the_demo
from careerpilot.core.config import Settings
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.cv.changes import key_of, key_of_own
from careerpilot.cv.document import is_on_cv
from careerpilot.db import repositories
from careerpilot.db.models import Document, Profile, ProfileItem
from careerpilot.db.usage import DAILY_LIMITS, left_today, use_one
from careerpilot.documents import service
from careerpilot.documents.draft import Draft
from careerpilot.documents.extract import MIME_TYPES, UnreadableFile
from careerpilot.documents.storage import CvStorage, StorageError
from careerpilot.profile import store
from careerpilot.profile.shapes import ItemKind, OwnSection

log = logging.getLogger(__name__)

router = APIRouter(
    prefix="/documents",
    tags=["documents"],
    responses={
        **ERROR_RESPONSES,
        404: {"model": ErrorOut, "description": "No such document"},
        502: {"model": ErrorOut, "description": "The file storage didn't answer"},
    },
)

_KINDS = {mime_type: kind for kind, mime_type in MIME_TYPES.items()}


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _out(document: Document) -> dict[str, object]:
    return {
        "id": document.id,
        "file_name": document.file_name,
        "kind": _KINDS[document.mime_type],
        "size_bytes": document.size_bytes,
        "pages": document.pages,
        "status": document.status,
        "read_by": document.read_by,
        "read_at": document.read_at,
        "next_try_at": document.next_try_at,
        "applied_at": document.applied_at,
        "created_at": document.created_at,
    }


def _detail(document: Document) -> DocumentDetailOut:
    return DocumentDetailOut.model_validate(
        {
            **_out(document),
            "lines": document.plain_text.split("\n"),
            "draft": Draft.model_validate(document.draft) if document.draft else None,
        }
    )


async def _own(session: SessionDep, user_id: uuid.UUID, document_id: uuid.UUID) -> Document:
    document = await session.scalar(
        select(Document)
        .where(Document.id == document_id, Document.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if document is None:
        raise ApiError(404, "not_found", "We couldn't find that CV. It may have been deleted.")
    return document


@router.get("")
async def list_documents(user: CurrentUserDep, session: SessionDep) -> DocumentListOut:
    rows = await session.scalars(
        select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc())
    )
    return DocumentListOut(
        items=[DocumentOut.model_validate(_out(document)) for document in rows],
        reads_left_today=await left_today(session, user.id, "read_cv"),
    )


@router.post(
    "",
    responses={409: {"model": ErrorOut, "description": "Too many CVs stored"}},
    dependencies=[
        not_in_the_demo(
            "The demo doesn't take files. With an account, your CV is read in a few seconds and "
            "becomes your profile."
        )
    ],
)
async def upload_document(
    request: Request, file: Annotated[UploadFile, File()], user: CurrentUserDep, session: SessionDep
) -> DocumentDetailOut:
    """Store a PDF or Word file and take out its text. Reading it is a separate step."""
    data = await file.read(service.MAX_FILE_BYTES + 1)
    if len(data) > service.MAX_FILE_BYTES:
        raise ApiError(422, "file_too_large", "This file is over 4 MB. Try a smaller export.")
    if not data:
        raise ApiError(422, "file_empty", "This file is empty.")
    await repositories.get_or_create_profile(session, user.id, user.email)
    storage = CvStorage(_settings(request), user.access_token)
    try:
        document = await service.add_document(session, storage, user.id, file.filename or "", data)
    except UnreadableFile as exc:
        raise ApiError(422, "file_unreadable", str(exc)) from exc
    except service.TooManyDocuments as exc:
        raise ApiError(
            409,
            "too_many_documents",
            f"You have {service.MAX_DOCUMENTS} CVs here already. Delete one to add another.",
        ) from exc
    except StorageError as exc:
        log.error("Could not store a CV: %s", exc)
        raise ApiError(
            502, "storage_unavailable", "We couldn't store your file. Try again in a minute."
        ) from exc
    return _detail(document)


@router.get("/{document_id}")
async def read_document(
    document_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> DocumentDetailOut:
    return _detail(await _own(session, user.id, document_id))


_MADE_UP = not_in_the_demo("Mira's CV was made up for the demo, so there's no file behind it.")


@router.post(
    "/{document_id}/read",
    responses={429: {"model": ErrorOut, "description": "Today's reads are used up"}},
    dependencies=[_MADE_UP],
)
async def start_reading(
    request: Request,
    document_id: uuid.UUID,
    body: ReadIn,
    user: CurrentUserDep,
    session: SessionDep,
) -> DocumentDetailOut:
    """Turn the CV into a draft profile. Usually takes a few seconds.

    When every model is busy the document comes back as "waiting", and is read later.
    """
    await _own(session, user.id, document_id)
    rules_only = body.method == "rules"
    if not rules_only and not await use_one(session, user.id, "read_cv"):
        raise ApiError(
            429,
            "daily_limit",
            f"You've had {DAILY_LIMITS['read_cv']} CVs read today. Try again tomorrow.",
        )
    if await service.claim(session, document_id, user.id):
        await service.read_document(
            session, _settings(request), document_id, user.id, rules_only=rules_only
        )
    return _detail(await _own(session, user.id, document_id))


@router.post("/{document_id}/apply")
async def apply_document(
    document_id: uuid.UUID, body: ReviewedCvIn, user: CurrentUserDep, session: SessionDep
) -> FullProfileOut:
    """Make the reviewed draft the profile. This replaces everything on it but what they keep off
    their CV, because a new CV can't tell about that."""
    document = await _own(session, user.id, document_id)
    profile = await repositories.update_profile(session, user.id, user.email, body.profile.values())
    items, sections = _kept_off(profile, await store.read_parts(session, user.id), body)
    for kind in get_args(ItemKind):
        new = [
            ProfileItemIn.model_validate(item.model_dump(exclude={"kind"}))
            for item in body.items
            if item.kind == kind
        ]
        kept = [
            ProfileItemIn.model_validate(item, from_attributes=True)
            for item in items
            if item.kind == kind
        ]
        await store.replace_items(session, user.id, kind, [*new, *kept])
    await store.replace_skills(session, user.id, body.skills)
    await store.replace_languages(session, user.id, body.languages)
    if body.own_sections is not None:
        await store.replace_own_sections(session, user.id, [*body.own_sections, *sections])
    document.applied_at = datetime.now(UTC)
    await session.commit()
    return await full_profile(session, user)


def _kept_off(
    profile: Profile, parts: store.ProfileParts, body: ReviewedCvIn
) -> tuple[list[ProfileItem], list[OwnSection]]:
    """What isn't on their CV and isn't on the new one either."""
    named = {key_of(item) for item in body.items}
    headed = {key_of_own(own.heading) for own in body.own_sections or ()}
    sections = [OwnSection.model_validate(own) for own in profile.own_sections]
    return (
        [item for item in parts.items if not is_on_cv(item) and key_of(item) not in named],
        [own for own in sections if not own.on_cv and key_of_own(own.heading) not in headed],
    )


@router.get("/{document_id}/file", dependencies=[_MADE_UP])
async def download_document(
    request: Request, document_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> DownloadOut:
    """An address for the original file. It works for one minute."""
    document = await _own(session, user.id, document_id)
    storage = CvStorage(_settings(request), user.access_token)
    try:
        url = await storage.download_url(document.storage_path, document.file_name)
    except StorageError as exc:
        log.error("Could not make a download link: %s", exc)
        raise ApiError(
            502, "storage_unavailable", "We couldn't get your file. Try again in a minute."
        ) from exc
    return DownloadOut(url=url)


@router.delete("/{document_id}", status_code=204, dependencies=[_MADE_UP])
async def delete_document(
    request: Request, document_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> None:
    """Delete the file and everything read from it. The profile stays as it is."""
    document = await _own(session, user.id, document_id)
    storage = CvStorage(_settings(request), user.access_token)
    try:
        await storage.delete(document.storage_path)
    except StorageError as exc:
        log.error("Could not delete a CV: %s", exc)
        raise ApiError(
            502, "storage_unavailable", "We couldn't delete your file. Try again in a minute."
        ) from exc
    await session.delete(document)
    await session.commit()
