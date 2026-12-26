"""A copy of the demo for everyone who opens it, to try things on for a day.

They can move cards, settle the letter and edit the profile like anyone with an account. The
copy is theirs alone. The scheduler leaves it be, because it has no email address, and what
needs a model or a file is refused (see `not_in_the_demo`).
"""

import hashlib
import secrets
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, cast, delete, func, insert, literal, null, select
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import InstrumentedAttribute

from landswell.db.models import (
    AgentRun,
    AgentStep,
    Application,
    ApplicationCv,
    ApplicationEvent,
    ApplicationText,
    Attachment,
    Base,
    DemoVisitor,
    Document,
    Interview,
    InterviewPrep,
    InterviewQuestion,
    InterviewTry,
    Job,
    Match,
    MatchExplanation,
    MatchProfile,
    Preferences,
    Profile,
    ProfileItem,
    ProfileLanguage,
    ProfileSkill,
    SavedSearch,
    Signature,
    WritingSample,
)
from landswell.db.usage import use_one
from landswell.demo import DEMO_PERSON

LASTS = timedelta(days=1)
# Each copy takes about half a megabyte, most of it scores, and the free database has 500.
ROOM = 80
# When there's no room, copies older than this make way.
AT_LEAST = timedelta(hours=1)
# Supabase's tokens are JWTs, and none of those begins like this.
PREFIX = "demo_"


class NotReady(Exception):
    """The scheduler hasn't set the stage yet."""


class Full(Exception):
    """Too many people opened the demo within the hour."""


@dataclass(frozen=True)
class Visit:
    token: str
    until: datetime


async def welcome(session: AsyncSession) -> Visit:
    """Make a copy for a new visitor. Commits."""
    now = datetime.now(UTC)
    ready = select(Application.id).where(Application.user_id == DEMO_PERSON).limit(1)
    if await session.scalar(ready) is None:
        raise NotReady
    await _make_room(session, now)
    token = await _add_copy(session, uuid.uuid4(), now)
    await session.commit()
    return Visit(token, now + LASTS)


async def leave(session: AsyncSession, visitor: uuid.UUID) -> None:
    """They're done, and somebody else can have the room. Commits."""
    await _delete(session, DemoVisitor.user_id == visitor)
    await session.commit()


@asynccontextmanager
async def own_copy(sessions: async_sessionmaker[AsyncSession]) -> AsyncIterator[uuid.UUID]:
    """A copy for us, to record what the agent does with it. It's gone right after, or with
    the visitors' if the server stops in between."""
    user_id = uuid.uuid4()
    async with sessions() as session:
        await _add_copy(session, user_id, datetime.now(UTC))
        await session.commit()
    try:
        yield user_id
    finally:
        async with sessions() as session:
            await leave(session, user_id)


async def find_visitor(session: AsyncSession, token: str) -> uuid.UUID | None:
    """Whose token it is. None when their day is over."""
    return await session.scalar(
        select(DemoVisitor.user_id).where(
            DemoVisitor.token_hash == _hashed(token),
            DemoVisitor.created_at > datetime.now(UTC) - LASTS,
        )
    )


async def application_for(
    session: AsyncSession, user_id: uuid.UUID, company: str
) -> Application | None:
    """Hers for a job at one of the employers that don't exist, or the one in a visitor's copy."""
    return await session.scalar(
        select(Application)
        .join(Job, Job.id == Application.job_id)
        .where(
            Application.user_id == user_id,
            Job.added_by == DEMO_PERSON,
            Job.company_name == company,
        )
    )


async def is_here(session: AsyncSession, visitor: uuid.UUID) -> bool:
    """Whether they still have a copy."""
    return await session.get(DemoVisitor, visitor) is not None


async def may_change(session: AsyncSession, visitor: uuid.UUID) -> bool:
    """Whether their copy takes one more change. Commits."""
    fine = await use_one(session, visitor, "change_in_demo")
    await session.commit()
    return fine


async def clear_out(session: AsyncSession, now: datetime | None = None) -> int:
    """Delete the copies that have had their day. The caller commits."""
    now = now or datetime.now(UTC)
    return await _delete(session, DemoVisitor.created_at <= now - LASTS)


async def _make_room(session: AsyncSession, now: datetime) -> None:
    await clear_out(session, now)
    there = await session.scalar(select(func.count()).select_from(DemoVisitor)) or 0
    if there < ROOM:
        return
    old = DemoVisitor.created_at <= now - AT_LEAST
    if not await _delete(session, old, at_most=there - ROOM + 1):
        raise Full


async def _delete(
    session: AsyncSession, which: ColumnElement[bool], at_most: int | None = None
) -> int:
    """Delete copies, the oldest first. When several people arrive at once, each of them makes
    room with another copy, because those that somebody is deleting already are skipped."""
    found = await session.scalars(
        select(DemoVisitor.user_id)
        .where(which)
        .order_by(DemoVisitor.created_at)
        .limit(at_most)
        .with_for_update(skip_locked=True)
    )
    visitors = found.all()
    await session.execute(
        delete(Profile)
        .where(Profile.user_id.in_(visitors))
        .execution_options(synchronize_session=False)
    )
    return len(visitors)


def _hashed(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# The copy


async def _add_copy(session: AsyncSession, visitor: uuid.UUID, now: datetime) -> str:
    """Returns the token for it."""
    token = PREFIX + secrets.token_urlsafe(32)
    await _copy_everything(session, visitor)
    session.add(DemoVisitor(user_id=visitor, token_hash=_hashed(token), created_at=now))
    return token


async def _copy_everything(session: AsyncSession, visitor: uuid.UUID) -> None:
    def theirs(column: InstrumentedAttribute[uuid.UUID]) -> ColumnElement[uuid.UUID]:
        """The ID that a row of the made-up person has in this copy."""
        return cast(func.md5(func.concat(str(visitor), column)), UUID(as_uuid=True))

    mine = literal(visitor, UUID(as_uuid=True))
    await _copy(session, Profile, user_id=mine)
    await _copy(session, Preferences, user_id=mine, email_token=func.gen_random_uuid())
    for table in (ProfileItem, ProfileSkill, ProfileLanguage, SavedSearch, Signature):
        await _copy(session, table, user_id=mine)
    for table in (Document, WritingSample, Attachment):
        await _copy(session, table, user_id=mine, id=theirs(table.id))
    for table in (MatchProfile, Match, MatchExplanation):
        await _copy(session, table, user_id=mine)

    # What the last daily round picked is on Today. Everything else that the agent does in the
    # demo is played back when someone asks for it.
    last_round = (
        select(AgentRun.id)
        .where(AgentRun.user_id == DEMO_PERSON, AgentRun.scheduled)
        .order_by(AgentRun.created_at.desc())
        .limit(1)
        .scalar_subquery()
    )
    await _copy(
        session, AgentRun, AgentRun.id == last_round,
        user_id=mine, id=theirs(AgentRun.id), chat_id=theirs(AgentRun.chat_id),
    )  # fmt: skip
    await _copy(session, AgentStep, AgentStep.run_id == last_round, run_id=theirs(AgentStep.run_id))

    await _copy(session, Application, user_id=mine, id=theirs(Application.id), run_id=null())
    ids = select(Application.id).where(Application.user_id == DEMO_PERSON)
    for table in (ApplicationEvent, ApplicationCv, InterviewPrep):
        of = theirs(table.application_id)
        await _copy(session, table, table.application_id.in_(ids), application_id=of)
    for table in (ApplicationText, Interview, InterviewQuestion):
        of = theirs(table.application_id)
        await _copy(
            session, table, table.application_id.in_(ids), application_id=of, id=theirs(table.id)
        )
    asked = select(InterviewQuestion.id).where(InterviewQuestion.application_id.in_(ids))
    await _copy(
        session, InterviewTry, InterviewTry.question_id.in_(asked),
        id=theirs(InterviewTry.id), question_id=theirs(InterviewTry.question_id),
    )  # fmt: skip


async def _copy(
    session: AsyncSession,
    table: type[Base],
    where: ColumnElement[bool] | None = None,
    **instead: Any,
) -> None:
    """Copy the made-up person's rows, or those `where` says, with something else `instead` in
    some of the columns. The database numbers its rows itself."""
    columns = [
        column
        for column in table.__table__.columns
        if column.identity is None and column.computed is None
    ]
    if where is None:
        where = table.__table__.c.user_id == DEMO_PERSON
    rows = select(*(instead.get(column.name, column) for column in columns)).where(where)
    in_order = [column for column in table.__table__.primary_key]
    await session.execute(
        insert(table).from_select([column.name for column in columns], rows.order_by(*in_order))
    )
