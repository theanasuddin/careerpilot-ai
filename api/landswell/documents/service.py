"""The life of an uploaded CV: stored, read by a model, checked by its owner."""

import asyncio
import hashlib
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import Document
from landswell.documents.draft import Draft, draft_from_rules
from landswell.documents.extract import MIME_TYPES, Link, extract
from landswell.documents.headings import cv_language
from landswell.documents.own_sections import find_own_sections, without_own_sections
from landswell.documents.reader import read_with_model
from landswell.documents.storage import CvStorage
from landswell.llm.router import NoModelAvailable
from landswell.tasks.queue import enqueue

log = logging.getLogger(__name__)

READ_CV = "read_cv"
RULES = "rules"
MAX_FILE_BYTES = 4_000_000
MAX_DOCUMENTS = 10

# A read that's still "running" after this died with its function.
READ_TIMEOUT = timedelta(minutes=5)
# While the models are busy: how soon and how often to ask again before settling for rules.
SOONEST_RETRY = timedelta(minutes=2)
MAX_TRIES = 6
# Ahead of the job boards in the queue. Somebody is waiting for this.
PRIORITY = 10


class TooManyDocuments(Exception):
    pass


async def add_document(
    session: AsyncSession, storage: CvStorage, user_id: uuid.UUID, file_name: str, data: bytes
) -> Document:
    """Extract the text and store the file. Raises UnreadableFile, StorageError or
    TooManyDocuments. The same file again gives the document that's already there."""
    digest = hashlib.sha256(data).hexdigest()
    existing = select(Document).where(Document.user_id == user_id, Document.sha256 == digest)
    if document := await session.scalar(existing):
        return document
    count = await session.scalar(
        select(func.count()).select_from(Document).where(Document.user_id == user_id)
    )
    if (count or 0) >= MAX_DOCUMENTS:
        raise TooManyDocuments
    await session.commit()

    extracted = await asyncio.to_thread(extract, data)
    path = f"{user_id}/{digest}.{extracted.kind}"
    await storage.upload(path, data, extracted.mime_type)
    # Two uploads of the same file at once: the second insert does nothing.
    await session.execute(
        insert(Document)
        .values(
            user_id=user_id,
            file_name=tidy_file_name(file_name, extracted.kind),
            mime_type=extracted.mime_type,
            size_bytes=len(data),
            sha256=digest,
            storage_path=path,
            pages=extracted.pages,
            plain_text=extracted.text,
            links=[{"text": link.text, "url": link.url} for link in extracted.links[:100]],
        )
        .on_conflict_do_nothing()
    )
    await session.commit()
    return (await session.execute(existing)).scalar_one()


def tidy_file_name(name: str, kind: str) -> str:
    base = re.split(r"[\\/]", name)[-1]
    base = " ".join(re.sub(r"[\x00-\x1f\x7f]", "", base).split())
    stem = re.sub(r"\.(?:pdf|docx)$", "", base, flags=re.IGNORECASE).strip(". ")[:150]
    return f"{stem or 'CV'}.{kind}"


async def claim(session: AsyncSession, document_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    """Mark a document as being read, unless someone else is reading it right now."""
    now = datetime.now(UTC)
    claimed = await session.scalar(
        update(Document)
        .where(
            Document.id == document_id,
            Document.user_id == user_id,
            or_(Document.status != "reading", Document.reading_since < now - READ_TIMEOUT),
        )
        .values(status="reading", reading_since=now, next_try_at=None, error=None, updated_at=now)
        .returning(Document.id)
        .execution_options(synchronize_session=False)
    )
    await session.commit()
    return claimed is not None


async def read_document(
    session: AsyncSession,
    settings: Settings,
    document_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    rules_only: bool = False,
    tries: int = 0,
) -> None:
    """Read a claimed document and store the draft.

    When every model is busy the document waits, and a task tries again later. After
    MAX_TRIES it gets what our rules can read, so nobody waits for ever.
    """
    if not rules_only:
        # If this function dies halfway, the scheduler finishes the job.
        await _try_later(session, document_id, user_id, datetime.now(UTC) + READ_TIMEOUT, tries)
    document = await _load(session, document_id, user_id)
    await session.commit()
    if document is None:
        return
    wrapped = document.mime_type == MIME_TYPES["pdf"]
    lines = document.plain_text.split("\n")
    own_sections = find_own_sections(lines, wrapped=wrapped)
    lines = without_own_sections(lines, own_sections)
    links = [Link(link["text"], link["url"]) for link in document.links]
    language = cv_language(document.plain_text)

    draft: Draft | None = None
    read_by = RULES
    if not rules_only:
        try:
            draft, read_by = await read_with_model(
                session,
                settings,
                lines,
                links,
                language=language,
                wrapped=wrapped,
                user_id=user_id,
            )
        except NoModelAvailable as exc:
            if exc.configured and tries < MAX_TRIES:
                soonest = datetime.now(UTC) + SOONEST_RETRY
                again = max(exc.retry_at or soonest, soonest)
                await _set(session, document_id, status="waiting", next_try_at=again)
                await _try_later(session, document_id, user_id, again, tries + 1)
                return
    if draft is None:
        draft = draft_from_rules(lines, links, language)
    draft.own_sections = own_sections
    await _set(
        session,
        document_id,
        status="ready",
        draft=draft.model_dump(mode="json"),
        read_by=read_by,
        read_at=datetime.now(UTC),
        next_try_at=None,
    )


async def read_in_background(
    session: AsyncSession, settings: Settings, payload: dict[str, object]
) -> None:
    """The scheduler's side: finish a read that was cut short or had to wait."""
    document_id = uuid.UUID(str(payload["document_id"]))
    user_id = uuid.UUID(str(payload["user_id"]))
    document = await _load(session, document_id, user_id)
    if document is None or document.status not in ("reading", "waiting"):
        return
    if document.next_try_at and document.next_try_at > datetime.now(UTC) + timedelta(minutes=1):
        return  # A newer task will do it.
    if await claim(session, document_id, user_id):
        tries = payload.get("tries")
        await read_document(
            session, settings, document_id, user_id, tries=tries if isinstance(tries, int) else 0
        )


async def _load(
    session: AsyncSession, document_id: uuid.UUID, user_id: uuid.UUID
) -> Document | None:
    return await session.scalar(
        select(Document)
        .where(Document.id == document_id, Document.user_id == user_id)
        .execution_options(populate_existing=True)
    )


async def _set(session: AsyncSession, document_id: uuid.UUID, **values: object) -> None:
    await session.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(**values, updated_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )
    await session.commit()


async def _try_later(
    session: AsyncSession, document_id: uuid.UUID, user_id: uuid.UUID, when: datetime, tries: int
) -> None:
    await enqueue(
        session,
        READ_CV,
        {"document_id": str(document_id), "user_id": str(user_id), "tries": tries},
        idempotency_key=f"{READ_CV}:{document_id}:{int(when.timestamp())}",
        run_after=when,
        priority=PRIORITY,
    )
    await session.commit()
