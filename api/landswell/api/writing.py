"""How someone writes: their own texts, what the rules find in them, and the tone they want."""

import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, File, UploadFile

from landswell.api.problems import NONE, NOT_NOW, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    MannerOut,
    PassageOut,
    SampleIn,
    SampleOut,
    ToneOut,
    WritingOut,
)
from landswell.core.auth import CurrentUserDep
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.db import repositories
from landswell.db.models import Preferences
from landswell.documents.extract import UnreadableFile
from landswell.letters.text import words_in
from landswell.voice import store
from landswell.voice.files import text_in, title_of_file, title_of_text
from landswell.voice.measure import still_missing
from landswell.voice.tones import TONES
from landswell.voice.voice import closest
from landswell.voice.writing import MOST_SAMPLES, WritingChoices

router = APIRouter(prefix="/writing", tags=["writing"], responses=ERROR_RESPONSES)

# Vercel lets no more than 4.5 MB through.
MOST_BYTES = 4_000_000


async def _now(session: SessionDep, user: CurrentUserDep) -> WritingOut:
    preferences = await session.get_one(Preferences, user.id, populate_existing=True)
    samples = await store.read_samples(session, user.id)
    writing = store.writing_from(preferences.writing, samples)
    return WritingOut(
        tones=[ToneOut.model_validate(tone) for tone in TONES.values()],
        choices=writing.choices,
        usual=writing.usual,
        samples=[
            SampleOut(
                id=sample.id,
                title=sample.title,
                text=sample.body,
                words=words_in(sample.body),
                created_at=sample.created_at,
            )
            for sample in samples
        ],
        samples_at_most=MOST_SAMPLES,
        words_missing=still_missing(writing.samples),
        found=MannerOut.model_validate(writing.found) if writing.found else None,
        closest=closest(writing.manner) if writing.manner else None,
        passages=[
            PassageOut(text=passage, used=passage in writing.passages)
            for passage in writing.all_passages
        ],
    )


@router.get("")
async def read_writing(user: CurrentUserDep, session: SessionDep) -> WritingOut:
    await repositories.get_or_create_profile(session, user.id, user.email)
    return await _now(session, user)


@router.put("")
async def save_writing(
    body: WritingChoices, user: CurrentUserDep, session: SessionDep
) -> WritingOut:
    """What they chose. Letters that are there stay the way they are."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await store.save_choices(session, user.id, body)
    return await _now(session, user)


async def _add(session: SessionDep, user: CurrentUserDep, title: str, text: str) -> WritingOut:
    with in_plain_words():
        await store.add_sample(session, user.id, title, text)
    await session.commit()
    return await _now(session, user)


@router.post("/samples", responses=NOT_NOW)
async def add_sample(body: SampleIn, user: CurrentUserDep, session: SessionDep) -> WritingOut:
    """A text of their own. We take out contact details and keep the rest."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    return await _add(session, user, body.title or title_of_text(body.text), body.text)


@router.post("/samples/file", responses=NOT_NOW)
async def add_sample_file(
    file: Annotated[UploadFile, File()], user: CurrentUserDep, session: SessionDep
) -> WritingOut:
    """The same from a PDF, Word or text file. Only its text is kept."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    data = await file.read(MOST_BYTES + 1)
    if len(data) > MOST_BYTES:
        raise ApiError(422, "file_too_large", "This file is over 4 MB. Paste the text instead.")
    try:
        text = await asyncio.to_thread(text_in, data)
    except UnreadableFile as exc:
        raise ApiError(422, "unreadable_file", str(exc)) from exc
    title = title_of_file(file.filename or "") or title_of_text(text)
    return await _add(session, user, title, text)


@router.delete("/samples/{sample_id}", responses=NONE)
async def remove_sample(
    sample_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> WritingOut:
    with in_plain_words():
        await store.remove_sample(session, user.id, sample_id)
    await session.commit()
    return await _now(session, user)
