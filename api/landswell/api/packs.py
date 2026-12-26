"""What to send for one job: the letter, the CV and the right attachments, and all of it to
download at once."""

import uuid
from collections.abc import Sequence
from dataclasses import replace
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from landswell.api.attachments import Storage, in_plain_words, what_it_shows
from landswell.api.cvs import Mine, MineToChange
from landswell.api.files import streamed, typeset_files
from landswell.api.problems import LIMIT, NONE, NOT_NOW
from landswell.api.schemas import (
    ERROR_RESPONSES,
    AskOut,
    ErrorOut,
    MissingOut,
    PackIn,
    PackOut,
    PackPartOut,
)
from landswell.attachments import pack, service
from landswell.attachments.pack import Pack, Part
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.documents.extract import MIME_TYPES
from landswell.typeset.pages import in_one

router = APIRouter(
    prefix="/applications/{application_id}/pack", tags=["packs"], responses=NONE | ERROR_RESPONSES
)


def _out(found: Pack) -> PackOut:
    asked = found.asked
    missing = {each.what for each in found.missing}
    return PackOut(
        asked=[
            AskOut(
                what=ask.what,
                line=ask.line,
                optional=ask.optional,
                is_there=ask.what not in missing,
            )
            for ask in asked.documents
        ],
        no_letter=asked.no_letter,
        one_file=asked.one_file,
        written=asked.written,
        written_line=asked.written_line,
        parts=[
            PackPartOut(
                key=part.key,
                label=part.label,
                name=part.name,
                chosen=part.chosen,
                suggested=part.suggested,
                why=part.why,
                ready=part.ready,
                pages=part.paper.pages if part.paper else None,
                size_bytes=(part.paper.covered_bytes or part.paper.size_bytes)
                if part.paper
                else None,
                shows=what_it_shows(part.paper) if part.paper else [],
            )
            for part in found.parts
        ],
        missing=[MissingOut.model_validate(each, from_attributes=True) for each in found.missing],
        notes=list(found.notes),
        is_theirs=found.is_theirs,
        name=found.name,
    )


@router.get("")
async def read_pack(application: Mine, session: SessionDep) -> PackOut:
    """What the ad asks for, what we'd send, and what they've picked."""
    return _out(await pack.pack_for(session, application))


@router.put("")
async def choose_parts(body: PackIn, application: MineToChange, session: SessionDep) -> PackOut:
    await pack.choose(
        session, application, letter=body.letter, cv=body.cv, attachments=body.attachments
    )
    await session.commit()
    return _out(await pack.pack_for(session, application))


@router.delete("")
async def go_by_our_suggestion(application: MineToChange, session: SessionDep) -> PackOut:
    application.pack = None
    await session.commit()
    return _out(await pack.pack_for(session, application))


_FILE = {
    200: {
        "content": {MIME_TYPES["pdf"]: {}, "application/zip": {}},
        "description": "All of it in one PDF, or each file by itself in a ZIP file",
    },
    502: {"model": ErrorOut, "description": "The file storage didn't answer"},
}


@router.get("/{format}", response_class=Response, responses={**NOT_NOW, **LIMIT, **_FILE})
async def download_pack(
    format: Literal["pdf", "zip"],
    application: Mine,
    session: SessionDep,
    storage: Storage,
    only: Annotated[str | None, Query(max_length=60)] = None,
) -> Response:
    """The chosen files, in their order and under their names. With the key of a part in `only`,
    that one by itself, whether it's chosen or not."""
    found = await pack.pack_for(session, application)
    going = (
        [part for part in found.parts if part.key == only and part.ready]
        if only
        else found.goes_out
    )
    if not going:
        said = "There's no such file yet." if only else "Pick something first. It's still empty."
        raise ApiError(409, "nothing_to_send", said)
    together = format == "pdf" and len(going) > 1
    if found.letter and together:
        # The file calls itself an application then.
        found = replace(found, letter=replace(found.letter, with_cv=True))
    files = await files_of(session, storage, application.user_id, found, going)
    if format == "zip":
        return streamed(pack.as_zip(files), f"{found.name}.zip", "application/zip")
    if not together:
        [(name, data)] = files
        return streamed(data, name, MIME_TYPES["pdf"])
    data = await in_one(*(data for _, data in files))
    return streamed(data, f"{found.name}.pdf", MIME_TYPES["pdf"])


async def files_of(
    session: SessionDep, storage: Storage, user_id: uuid.UUID, found: Pack, going: Sequence[Part]
) -> list[tuple[str, bytes]]:
    """With their names. Commits."""
    papers = {pack.LETTER: found.letter, pack.CV: found.cv}
    typed = [papers[part.key] for part in going if part.key in papers]
    printed = iter(await typeset_files(session, user_id, [paper for paper in typed if paper]))
    files: list[tuple[str, bytes]] = []
    with in_plain_words():
        for part in going:
            data = await service.file_of(storage, part.paper) if part.paper else next(printed)
            files.append((part.name, data))
    return files
