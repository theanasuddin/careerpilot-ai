"""Keeping letters: writing them, what the person decides about a sentence, and approval.

The web app and the agent both go through here. A letter is written in a task of its own that
stores every step, so a page that lost its connection reads the same letter from the database.
"""

import logging
import re
import uuid
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.applications import board
from careerpilot.core.config import Settings
from careerpilot.core.live import Live, Tell
from careerpilot.db.models import (
    Application,
    ApplicationText,
    Job,
    JobRequirements,
    Preferences,
    Profile,
)
from careerpilot.db.usage import Action, give_back, use_one
from careerpilot.letters.claims import Grounds
from careerpilot.letters.review import RestsOn, Review, review
from careerpilot.letters.sources import grounds_of
from careerpilot.letters.text import lines_of
from careerpilot.letters.write import Step, Writer, Written
from careerpilot.llm.grounding import Line
from careerpilot.llm.router import NoModelAvailable
from careerpilot.matching.person import describe_person
from careerpilot.profile.store import read_parts

log = logging.getLogger(__name__)

# A letter at work stores something more often than this. One that has been quiet for longer
# ended with the server it was written on.
QUIET = timedelta(minutes=3)

Decision = Literal["vouch", "keep", "reopen", "remove"]
# What belongs to one version of a text.
_VERSION = ("body", "vouched", "kept", "rests_on", "steps", "made_by", "own_words", "short")


class NoSuchText(Exception):
    """There's none with this ID, or it's someone else's."""


class NoSuchSentence(Exception):
    """The text has changed since the page showed it."""


class StillWriting(Exception):
    """A model is at work on it."""


class LimitReached(Exception):
    """That was the last one for today."""


class EmptyProfile(Exception):
    """There's nothing to write about yet."""


class InDoubt(Exception):
    """A sentence in it says something that nothing backs up."""


class NothingBefore(Exception):
    """There's no earlier version to go back to."""


# Reading


async def find(
    session: AsyncSession, user_id: uuid.UUID, text_id: uuid.UUID, *, to_change: bool = False
) -> tuple[ApplicationText, Application]:
    query = (
        select(ApplicationText, Application)
        .join(Application, Application.id == ApplicationText.application_id)
        .where(ApplicationText.id == text_id, Application.user_id == user_id)
    )
    if to_change:
        query = query.with_for_update(of=ApplicationText)
    row = (await session.execute(query)).one_or_none()
    if row is None:
        raise NoSuchText
    if to_change and row[0].status == "writing":
        raise StillWriting
    return row[0], row[1]


async def texts_of(session: AsyncSession, application: Application) -> Sequence[ApplicationText]:
    """The letter and the answers, the oldest first. Commits."""
    await _end_quiet_ones(session, application)
    await session.commit()
    return (
        await session.scalars(
            select(ApplicationText)
            .where(ApplicationText.application_id == application.id)
            .order_by(ApplicationText.created_at, ApplicationText.id)
        )
    ).all()


async def read_grounds(session: AsyncSession, application: Application) -> Grounds:
    """The ad and the profile as they are now, without what the person said about this job."""
    job = await session.get_one(Job, application.job_id)
    found = await session.get(JobRequirements, application.job_id)
    profile = await session.get_one(Profile, application.user_id)
    preferences = await session.get_one(Preferences, application.user_id)
    parts = await read_parts(session, application.user_id)
    person = describe_person(profile, parts, preferences)
    return grounds_of(job, found or JobRequirements(must=[], nice=[]), person, profile, parts)


def look_over(text: ApplicationText, grounds: Grounds) -> Review:
    """Both checks, with what the person has decided so far."""
    named = {
        sentence: RestsOn(*(tuple(Line(**line) for line in lines[side]) for side in _SIDES))
        for sentence, lines in text.rests_on.items()
    }
    return review(
        text.body,
        grounds.with_own_words(text.own_words),
        named=named,
        vouched=text.vouched,
        kept=text.kept,
    )


_SIDES = ("ad", "profile")


# Writing


async def begin_letter(
    session: AsyncSession,
    application: Application,
    *,
    own_words: str | None = None,
    short: bool = False,
) -> uuid.UUID:
    """Get a letter ready to be written. One that's there stays until the new one is done.
    `application` has to be locked. Commits."""
    if not (await read_grounds(session, application)).entries:
        raise EmptyProfile
    await _end_quiet_ones(session, application)
    letter = await _letter(session, application)
    if letter and letter.status == "writing":
        raise StillWriting
    if not await use_one(session, application.user_id, "write_letter"):
        raise LimitReached
    if letter is None:
        letter = ApplicationText(id=uuid.uuid4(), application_id=application.id, kind="letter")
        session.add(letter)
    else:
        letter.previous = _version(letter) if letter.body else letter.previous
    letter.own_words, letter.short = own_words, short
    letter.status, letter.steps, letter.problem, letter.retry_at = "writing", [], None, None
    letter.approved_at = None
    letter.updated_at = func.now()
    text_id = letter.id
    await session.flush()
    await board.see_if_started(session, application)
    await session.commit()
    return text_id


def write(
    sessions: async_sessionmaker[AsyncSession], settings: Settings, text_id: uuid.UUID
) -> Live:
    return Live(text_id, lambda tell: _write(sessions, settings, text_id, tell))


async def _write(
    sessions: async_sessionmaker[AsyncSession], settings: Settings, text_id: uuid.UUID, tell: Tell
) -> None:
    async def store(steps: Sequence[Step]) -> None:
        async with sessions() as session:
            await session.execute(
                update(ApplicationText)
                .where(ApplicationText.id == text_id)
                .values(steps=[asdict(step) for step in steps])
            )
            await session.commit()
        tell()

    action: Action = "write_letter"
    written: Written | None = None
    problem, retry_at = "broke_off", None
    async with sessions() as session:
        text = await session.get_one(ApplicationText, text_id)
        application = await session.get_one(Application, text.application_id)
        user_id = application.user_id
        try:
            profile = await session.get_one(Profile, user_id)
            grounds = (await read_grounds(session, application)).with_own_words(text.own_words)
            writer = Writer(session, settings, grounds, user_id=user_id, tell=store)
            written = await writer.letter(profile.full_name, short=text.short)
        except NoModelAvailable as exc:
            problem = "models_busy" if exc.configured else "models_missing"
            retry_at = exc.retry_at
        except Exception:
            log.exception("Writing %s broke off", text_id)
    async with sessions() as session:
        # Read again: they may have deleted it, or everything they had with us.
        text = await session.get(ApplicationText, text_id, with_for_update=True)
        if text is None:
            return
        if written:
            text.body, text.made_by = written.body, written.made_by
            text.rests_on = {
                sentence: {side: [asdict(line) for line in getattr(basis, side)] for side in _SIDES}
                for sentence, basis in written.named.items()
            }
            text.vouched, text.kept = [], []
            text.status = "draft"
        else:
            await give_back(session, user_id, action)
            _put_back(text)
            text.status = "draft" if text.body else "failed"
            text.problem, text.retry_at = problem, retry_at
        await session.commit()


def _put_back(text: ApplicationText) -> None:
    """The version from before, when nothing came of a new one."""
    if text.previous and text.previous["body"] == text.body:
        for name in _VERSION:
            setattr(text, name, text.previous[name])
        text.previous = None


async def _letter(session: AsyncSession, application: Application) -> ApplicationText | None:
    return await session.scalar(
        select(ApplicationText).where(
            ApplicationText.application_id == application.id, ApplicationText.kind == "letter"
        )
    )


async def _end_quiet_ones(session: AsyncSession, application: Application) -> None:
    """Call a text that nobody works on any more what it is."""
    await session.execute(
        update(ApplicationText)
        .where(
            ApplicationText.application_id == application.id,
            ApplicationText.status == "writing",
            ApplicationText.updated_at < datetime.now(UTC) - QUIET,
        )
        .values(
            status=case((ApplicationText.body == "", "failed"), else_="draft"), problem="broke_off"
        )
        .execution_options(synchronize_session="fetch")
    )


def _version(text: ApplicationText) -> dict[str, Any]:
    return {name: getattr(text, name) for name in _VERSION}


# What the person does with it. Each of these leaves the commit to the caller.


async def save_own(session: AsyncSession, application: Application, body: str) -> ApplicationText:
    """A letter the person wrote themselves, to have it checked."""
    letter = await _letter(session, application)
    if letter and letter.status == "writing":
        raise StillWriting
    if letter is None:
        letter = ApplicationText(
            id=uuid.uuid4(), application_id=application.id, kind="letter", status="draft",
            vouched=[], kept=[], rests_on={}, steps=[],
        )  # fmt: skip
        session.add(letter)
    elif letter.body:
        letter.previous = _version(letter)
    letter.steps, letter.made_by, letter.problem, letter.retry_at = [], None, None, None
    change(letter, body)
    await session.flush()
    await board.see_if_started(session, application)
    return letter


def change(text: ApplicationText, body: str) -> None:
    """Save an edit. Decisions about sentences that are still there stay."""
    body = _tidy(body)
    if body == text.body:
        return
    text.body = body
    there = {sentence for line in lines_of(body) for sentence in line.sentences}
    text.vouched = [sentence for sentence in text.vouched if sentence in there]
    text.kept = [sentence for sentence in text.kept if sentence in there]
    text.rests_on = {key: value for key, value in text.rests_on.items() if key in there}
    text.status, text.approved_at = "draft", None


def decide(text: ApplicationText, sentence: str, decision: Decision) -> None:
    """Stand behind a sentence, keep it as it is, think again, or take it out."""
    if not any(sentence in line.sentences for line in lines_of(text.body)):
        raise NoSuchSentence
    if decision == "remove":
        change(text, _without(text.body, sentence))
        return
    others = {
        "vouched": [each for each in text.vouched if each != sentence],
        "kept": [each for each in text.kept if each != sentence],
    }
    text.vouched = [*others["vouched"], sentence] if decision == "vouch" else others["vouched"]
    text.kept = [*others["kept"], sentence] if decision == "keep" else others["kept"]


async def approve(
    session: AsyncSession, application: Application, text: ApplicationText, grounds: Grounds
) -> None:
    """The person has read it and would send it like this."""
    if look_over(text, grounds).in_doubt or not text.body:
        raise InDoubt
    if text.status != "approved":
        text.status, text.approved_at = "approved", func.now()
        await board.write_down(session, application, text.kind, text.question)


def go_back(text: ApplicationText) -> None:
    """Swap it with the version before, so that they can change their mind."""
    if not text.previous:
        raise NothingBefore
    before, text.previous = text.previous, _version(text)
    for name in _VERSION:
        setattr(text, name, before[name])
    text.status, text.approved_at, text.problem, text.retry_at = "draft", None, None, None


async def delete(session: AsyncSession, application: Application, text: ApplicationText) -> None:
    await session.delete(text)
    await session.flush()
    await board.see_if_started(session, application)


def _tidy(body: str) -> str:
    """At most one empty line in a row, and no spaces at the ends of lines."""
    lines = "\n".join(re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in body.splitlines())
    return re.sub(r"\n{3,}", "\n\n", lines).strip()


def _without(body: str, sentence: str) -> str:
    before, _, after = body.partition(sentence)
    # The space after it goes too, or the one before when it was the last in its line.
    return before + after[1:] if after.startswith(" ") else before.rstrip(" ") + after
