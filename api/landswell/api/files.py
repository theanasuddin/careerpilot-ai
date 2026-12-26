"""CVs and letters as files to take along: a PDF, a Word file, or the LaTeX behind the PDF."""

import logging
import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Literal
from urllib.parse import quote

from fastapi import Response
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.api.problems import Responses
from landswell.core.errors import ApiError
from landswell.db.usage import DAILY_LIMITS, use_one
from landswell.documents.extract import MIME_TYPES
from landswell.typeset.design import Design, Squeeze
from landswell.typeset.engine import LatexFailed
from landswell.typeset.fit import Fitted, fit
from landswell.typeset.paper import CvPaper, DayPaper, Paper, Printable, file_name
from landswell.typeset.store import read_choices

log = logging.getLogger(__name__)

FileFormat = Literal["pdf", "word", "latex"]
# Word's typefaces are up to a tenth wider and higher than LaTeX's. What leaves this much of its
# pages free in LaTeX takes no more of them in Word.
_ROOM_IN_WORD = 0.92
_KINDS: dict[FileFormat, tuple[str, str]] = {
    "pdf": (MIME_TYPES["pdf"], "pdf"),
    "word": (MIME_TYPES["docx"], "docx"),
    "latex": ("application/x-tex", "tex"),
}
A_FILE: Responses = {
    200: {
        "content": {kind: {} for kind, _ in _KINDS.values()},
        "description": "A PDF, a Word file, or a LaTeX file",
    }
}


async def file_of(
    session: AsyncSession, user_id: uuid.UUID, paper: Paper, format: FileFormat
) -> Response:
    """It looks the way they chose. Commits."""
    design = (await read_choices(session, user_id)).design(paper.written)
    if format == "word":
        # It takes a moment to load, and few requests need it.
        from landswell.typeset.word import as_word

        data = as_word(paper, design, await _how_close(session, user_id, paper, design))
    else:
        fitted = await set_in_type(session, user_id, paper, design)
        data = fitted.printed.pdf if format == "pdf" else fitted.tex.encode()
    return _download(data, file_name(paper, design.file_names), format)


async def typeset_files(
    session: AsyncSession, user_id: uuid.UUID, papers: Sequence[Paper]
) -> list[bytes]:
    """A PDF of each, the way they chose. Commits."""
    choices = await read_choices(session, user_id)
    return [
        (await set_in_type(session, user_id, paper, choices.design(paper.written))).printed.pdf
        for paper in papers
    ]


async def day_as_pdf(session: AsyncSession, user_id: uuid.UUID, paper: DayPaper) -> Response:
    """In the design of their CV. Commits."""
    design = (await read_choices(session, user_id)).design(paper.written)
    fitted = await set_in_type(session, user_id, paper, design)
    return _download(fitted.printed.pdf, file_name(paper, design.file_names), "pdf")


# An answer in one piece may have 4.5 MB on Vercel. One that comes in pieces has no such limit.
_PIECE = 64 * 1024


def streamed(data: bytes, name: str, kind: str) -> StreamingResponse:
    """A file of any size. `name` has its ending."""
    return StreamingResponse(
        (data[start : start + _PIECE] for start in range(0, len(data), _PIECE)),
        media_type=kind,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "Content-Length": str(len(data)),
        },
    )


def _download(data: bytes, name: str, format: FileFormat) -> Response:
    kind, ending = _KINDS[format]
    return Response(
        data,
        media_type=kind,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}.{ending}"},
    )


async def _how_close(
    session: AsyncSession, user_id: uuid.UUID, paper: Paper, design: Design
) -> Squeeze | None:
    """Only Word knows how many pages its file takes. So when there's a number to keep to, the file
    is set as close as the PDF has to be, or a little closer. It works without that, too."""
    if not design.pages and isinstance(paper, CvPaper):
        return None
    try:
        return (await set_in_type(session, user_id, paper, design, _ROOM_IN_WORD)).squeeze
    except ApiError:
        return None


async def set_in_type(
    session: AsyncSession, user_id: uuid.UUID, paper: Printable, design: Design, room: float = 1
) -> Fitted:
    async with typesetting(session, user_id):
        return await fit(paper, design, room)


@asynccontextmanager
async def typesetting(session: AsyncSession, user_id: uuid.UUID) -> AsyncIterator[None]:
    """For whatever runs LaTeX. It's one of the day's. Commits, so that no connection to the
    database waits for it."""
    fine = await use_one(session, user_id, "set_document")
    await session.commit()
    if not fine:
        limit = DAILY_LIMITS["set_document"]
        said = f"That was preview or PDF number {limit} today. Word files still work."
        raise ApiError(429, "daily_limit", said)
    try:
        yield
    except LatexFailed as exc:
        log.exception("LaTeX failed")
        said = "We couldn't make a PDF of this, and we've been told why. The Word file still works."
        raise ApiError(500, "not_set", said) from exc
