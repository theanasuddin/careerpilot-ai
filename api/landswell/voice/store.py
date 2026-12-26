"""Keeping someone's own texts, and what they chose about how their letters sound."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db import repositories
from landswell.db.models import Preferences, WritingSample
from landswell.documents.redact import redact
from landswell.letters.text import words_in
from landswell.reading.spelling import is_english
from landswell.voice.measure import paragraphs_of
from landswell.voice.writing import MOST_SAMPLES, Writing, WritingChoices

# Four pages. A thesis has a style too, but it isn't the one for a letter.
MOST_CHARS = 20_000
# A few lines from a chat say nothing about someone.
FEWEST_WORDS = 40


class TooManySamples(Exception):
    """There's room for MOST_SAMPLES."""


class TooLittleText(Exception):
    """There are hardly any whole sentences in it."""


class NotInEnglish(Exception):
    """Letters are written in English, and nobody's "I'm" can be counted in Finnish."""


class NoSuchSample(Exception):
    """There's none with this ID, or it's someone else's."""


async def read_samples(session: AsyncSession, user_id: uuid.UUID) -> Sequence[WritingSample]:
    """The oldest first."""
    return (
        await session.scalars(
            select(WritingSample)
            .where(WritingSample.user_id == user_id)
            .order_by(WritingSample.created_at, WritingSample.id)
        )
    ).all()


def writing_from(chosen: dict[str, object], samples: Sequence[WritingSample]) -> Writing:
    return Writing(WritingChoices.model_validate(chosen), tuple(sample.body for sample in samples))


async def read_writing(session: AsyncSession, preferences: Preferences) -> Writing:
    return writing_from(preferences.writing, await read_samples(session, preferences.user_id))


async def save_choices(session: AsyncSession, user_id: uuid.UUID, choices: WritingChoices) -> None:
    """Commits."""
    values = {"writing": choices.model_dump(mode="json", exclude_defaults=True)}
    await repositories.save_quietly(session, Preferences.user_id == user_id, values)


async def add_sample(
    session: AsyncSession, user_id: uuid.UUID, title: str, text: str
) -> WritingSample:
    """Without phone numbers, addresses and links, because a passage of it goes to a model. The
    caller commits."""
    body = "\n".join(redact(text[:MOST_CHARS].splitlines())).strip()
    if sum(map(words_in, paragraphs_of(body))) < FEWEST_WORDS:
        raise TooLittleText
    if not is_english(body):
        raise NotInEnglish
    # Two uploads at the same moment would both find room for one more.
    await session.execute(
        select(Preferences.user_id).where(Preferences.user_id == user_id).with_for_update()
    )
    there = await session.scalar(
        select(func.count()).select_from(WritingSample).where(WritingSample.user_id == user_id)
    )
    if (there or 0) >= MOST_SAMPLES:
        raise TooManySamples
    sample = WritingSample(
        id=uuid.uuid4(), user_id=user_id, title=title, body=body, created_at=datetime.now(UTC)
    )
    session.add(sample)
    await session.flush()
    return sample


async def remove_sample(session: AsyncSession, user_id: uuid.UUID, sample_id: uuid.UUID) -> None:
    """The caller commits."""
    sample = await session.get(WritingSample, sample_id)
    if sample is None or sample.user_id != user_id:
        raise NoSuchSample
    await session.delete(sample)
    await session.flush()
