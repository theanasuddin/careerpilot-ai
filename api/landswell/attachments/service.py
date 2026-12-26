"""The life of a certificate: taken in, recognised, put right by its owner, covered where it has to
be, and gone when they delete it."""

import asyncio
import hashlib
import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.attachments import pages
from landswell.attachments.pages import Look, Spot
from landswell.attachments.reader import is_clear, read_with_model
from landswell.attachments.recognise import Recognised, recognise
from landswell.core.config import Settings
from landswell.db.models import Attachment, Profile
from landswell.documents.extract import MIME_TYPES, UnreadableFile
from landswell.documents.identity import has_identity_code
from landswell.documents.redact import find_links, redact
from landswell.documents.storage import CvStorage
from landswell.profile.store import read_parts

# What our server takes at once, what may go from the browser straight into someone's folder, and
# what's left of it there. A portfolio with real text in it can't get any lighter.
MAX_FILE_BYTES = 4_000_000
MAX_LARGE_BYTES = 20_000_000
MAX_KEPT_BYTES = 10_000_000
MAX_PHOTOS = 12
MAX_ATTACHMENTS = 40
# The free storage has 1 GB for everyone.
MAX_BYTES = 40_000_000
# What they don't want on their profile, for each document
MOST_DECLINED = 60
# A scan above this gets fewer dots. Forms and mailboxes don't like heavy files either.
HEAVY = 1_800_000
# What the browser calls a large file that it leaves in the folder until we've read it.
ARRIVED = re.compile(r"in-[0-9a-f-]{36}\.pdf")
# The made-up documents of the demo come with our code.
DEMO = "demo:"
DEMO_FOLDER = Path(__file__).parents[1] / "demo" / "papers"

_PDF = MIME_TYPES["pdf"]
# Where anyone can check a certificate
_PROOF = re.compile(
    r"coursera\.org/(?:verify|share)|credly\.com|udemy\.com/certificate|ude\.my|edx\.org|"
    r"credential|certificat|verif|badge|diploma",
    re.IGNORECASE,
)


class TooMany(Exception):
    """They have as many as we keep, or as much. The message is for people."""


@dataclass(frozen=True)
class Taken:
    """A file as we'd keep it, and what's in it."""

    data: bytes
    look: Look

    @property
    def text(self) -> str:
        """Its words, without anyone's phone number, address or identity code."""
        return "\n".join(redact(self.look.text.split("\n"))).strip()


async def add_arrived(
    session: AsyncSession,
    settings: Settings,
    storage: CvStorage,
    user_id: uuid.UUID,
    arrived: str,
    file_name: str,
    today: date,
) -> tuple[Attachment, bool]:
    """A large file that the browser has put into their folder. We keep a copy that may be lighter,
    and the one that came is gone after this, whatever happens. Commits."""
    path = f"{user_id}/{arrived}"
    try:
        data = await storage.download(path)
        if len(data) > MAX_LARGE_BYTES:
            raise UnreadableFile(f"This has more than {MAX_LARGE_BYTES // 1_000_000} MB.")
        return await add(session, settings, storage, user_id, file_name, [data], today)
    finally:
        await storage.delete(path)


async def add(
    session: AsyncSession,
    settings: Settings,
    storage: CvStorage,
    user_id: uuid.UUID,
    file_name: str,
    parts: Sequence[bytes],
    today: date,
) -> tuple[Attachment, bool]:
    """A PDF, or photos of the pages in their order. Also says whether it's new: the same file
    again gives the one that's there. Raises UnreadableFile, StorageError and TooMany. Commits."""
    digest = hashlib.sha256(b"".join(parts)).hexdigest()
    existing = select(Attachment).where(Attachment.user_id == user_id, Attachment.sha256 == digest)
    if attachment := await session.scalar(existing):
        return attachment, False
    count, bytes_kept = await kept(session, user_id)
    if count >= MAX_ATTACHMENTS:
        raise TooMany(f"You have {MAX_ATTACHMENTS} documents here. Delete one to add another.")
    profile = await session.get_one(Profile, user_id)
    items = (await read_parts(session, user_id)).items
    await session.commit()

    taken = await asyncio.to_thread(take_in, parts)
    if bytes_kept + len(taken.data) > MAX_BYTES:
        raise TooMany(
            f"There's room for {MAX_BYTES // 1_000_000} MB, and this would be more. Delete "
            "something you no longer need."
        )
    text, person = taken.text, profile.full_name or ""
    found, read_by = recognise(text, file_name, items, today, person), None
    # What we make of a picture can miss a code, so no model sees that either.
    may_ask = not taken.look.is_scan and not has_identity_code(taken.look.text)
    if text and may_ask and not is_clear(found):
        found, read_by = await read_with_model(
            session, settings, text, found, person=person, user_id=user_id
        )
    # A name of its own, so that the same file can also be one of their CVs.
    path = f"{user_id}/a-{digest}.pdf"
    await storage.upload(path, taken.data, _PDF)
    # Two uploads of the same file at once: the second insert does nothing.
    await session.execute(
        insert(Attachment)
        .values(
            user_id=user_id,
            sha256=digest,
            storage_path=path,
            read_by=read_by,
            **what_we_note(taken, found, file_name),
        )
        .on_conflict_do_nothing()
    )
    await session.commit()
    return (await session.execute(existing)).scalar_one(), True


def what_we_note(taken: Taken, found: Recognised, file_name: str) -> dict[str, Any]:
    """The columns that a file by itself settles."""
    return {
        "kind": found.kind,
        "title": found.title,
        "issuer": found.issuer,
        "issued_on": found.issued_on,
        "language": found.language,
        "link": _where_to_check(taken.look.text.split("\n")),
        "file_name": tidy_name(file_name),
        "size_bytes": len(taken.data),
        "pages": taken.look.pages,
        "signed": taken.look.signed,
        "is_scan": taken.look.is_scan,
        "plain_text": taken.text,
        "private": [asdict(spot) for spot in taken.look.private],
    }


def take_in(parts: Sequence[bytes]) -> Taken:
    """Raises UnreadableFile."""
    if all(part.startswith((b"\xff\xd8\xff", b"\x89PNG", b"RIFF")) for part in parts):
        data = pages.from_photos(parts)
        look = pages.look_through(data)
        return Taken(pages.upright(data, look.turns) if any(look.turns) else data, look)
    data = parts[0]
    if b"%PDF-" not in data[:1024]:
        if data.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):
            raise UnreadableFile(
                "This is a Word file or something like it. Save it as a PDF, so that it looks the "
                "same for everyone who opens it."
            )
        raise UnreadableFile("We take PDFs and photos. Save this as one of them.")
    look = pages.look_through(data)
    if any(look.turns):
        data = pages.upright(data, look.turns)
    # A signed file has to stay as it is, and so does one with real text in it.
    if len(data) > HEAVY and look.only_pictures and not look.signed:
        data = pages.lighter(data)
    if len(data) > MAX_KEPT_BYTES:
        raise UnreadableFile(
            f"This has {len(data) / 1_000_000:.0f} MB, and we keep files of up to "
            f"{MAX_KEPT_BYTES // 1_000_000} MB. Take the pages that matter and save them as a PDF "
            "of their own."
        )
    return Taken(data, look)


def tidy_name(name: str) -> str:
    base = re.split(r"[\\/]", name)[-1]
    base = " ".join(re.sub(r"[\x00-\x1f\x7f]", "", base).split())
    return base.strip(". ")[:150] or "Document"


def _where_to_check(lines: list[str]) -> str | None:
    """ "Verify at coursera.org/verify/8ZQ7KX" """
    found = [address for _, address in find_links(lines) if _PROOF.search(address)]
    if not found:
        return None
    address = found[0].rstrip("/.,;")
    return address if address.startswith("http") else f"https://{address}"


async def kept(session: AsyncSession, user_id: uuid.UUID) -> tuple[int, int]:
    """How many there are, and how many bytes they take."""
    row = await session.execute(
        select(func.count(), func.coalesce(func.sum(Attachment.size_bytes), 0)).where(
            Attachment.user_id == user_id
        )
    )
    count, size = row.one()
    return int(count), int(size)


async def all_of(session: AsyncSession, user_id: uuid.UUID) -> list[Attachment]:
    """The newest first, by the day on them or else the day they came."""
    rows = await session.scalars(
        select(Attachment)
        .where(Attachment.user_id == user_id)
        .order_by(Attachment.issued_on.desc().nulls_last(), Attachment.created_at.desc())
    )
    return list(rows)


def spots_of(stored: Iterable[dict[str, object]]) -> list[Spot]:
    return [Spot(**each) for each in stored]  # type: ignore[arg-type]


async def cover(storage: CvStorage, attachment: Attachment, spots: Sequence[Spot]) -> None:
    """From now on it goes out with bars over these places. Without any, it's the file itself
    again. Raises StorageError and UnreadableFile. The caller commits."""
    attachment.covered = [asdict(spot) for spot in spots]
    attachment.covered_bytes = len(await file_of(storage, attachment)) if spots else None


async def delete(session: AsyncSession, storage: CvStorage, attachment: Attachment) -> None:
    """Raises StorageError. The caller commits."""
    if not attachment.storage_path.startswith(DEMO):
        await storage.delete(attachment.storage_path)
    await session.delete(attachment)


async def original_of(storage: CvStorage, attachment: Attachment) -> bytes:
    """Raises StorageError."""
    if attachment.storage_path.startswith(DEMO):
        name = attachment.storage_path.removeprefix(DEMO)
        return await asyncio.to_thread((DEMO_FOLDER / name).read_bytes)
    return await storage.download(attachment.storage_path)


async def file_of(storage: CvStorage, attachment: Attachment) -> bytes:
    """What goes out, with its bars. Raises StorageError."""
    data = await original_of(storage, attachment)
    if spots := spots_of(attachment.covered):
        return await asyncio.to_thread(pages.covered, data, spots)
    return data
