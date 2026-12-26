"""Keeping what to change on a CV for one job, and what the person says to each change.

The web app and the agent both go through here. Looking for changes is a task of its own that
stores every step, so a page that lost its connection reads the same from the database. What
someone accepted or skipped stays when they ask again.
"""

import logging
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import ColumnElement, cast, func, select, update
from sqlalchemy.dialects.postgresql import JSONPATH
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.applications import board
from landswell.core.config import Settings
from landswell.core.live import Live, Tell
from landswell.core.steps import Step
from landswell.cv.changes import (
    TEXTS,
    Change,
    ChangeKind,
    ChangeState,
    TextKind,
    as_json,
    from_json,
    key_of,
    key_of_own,
    new_id,
    place_of,
)
from landswell.cv.document import Cv, compose, is_on_cv, written_on
from landswell.cv.rules import skills_not_shown, those_asked_for
from landswell.cv.skills import best_of
from landswell.cv.tailor import MAX_SECONDS, Tailor
from landswell.db.models import Application, ApplicationCv, Profile
from landswell.db.usage import give_back, use_one
from landswell.letters.sources import BothSides, read_both_sides
from landswell.letters.store import QUIET, EmptyProfile, LimitReached, Problem, StillWriting
from landswell.llm.own import routes_for
from landswell.llm.router import NoModelAvailable
from landswell.profile.store import ProfileParts, read_parts
from landswell.reading.spelling import is_english

log = logging.getLogger(__name__)


class NoSuchChange(Exception):
    """It's gone, because the profile or the suggestions changed."""


@dataclass(frozen=True)
class Look:
    """The CV for one job as it is now."""

    # None when nobody has asked for changes yet.
    row: ApplicationCv | None
    # With every change in its place, and only with those that were accepted.
    marked: Cv
    final: Cv
    # Those that have a place, from the top of the CV to the bottom.
    changes: Sequence[Change]
    # How many skills aren't on either, because the person wants only so many.
    skills_left_out: int
    # What the ad insists on and the profile doesn't show.
    gaps: Sequence[Sequence[str]]
    can_write: bool
    # Whether a model may suggest other words. It writes English, so the CV has to be in it.
    new_wordings: bool

    def count(self, state: ChangeState) -> int:
        return sum(change.state == state for change in self.changes)


@dataclass(frozen=True)
class CvStanding:
    """How far the CV for a job is, for lists of applications."""

    # "open" while there are suggestions that the person hasn't looked at.
    state: Literal["writing", "open", "ready"]
    at: datetime


async def standings(session: AsyncSession, user_id: uuid.UUID) -> dict[uuid.UUID, CvStanding]:
    """How far someone's CVs are, by application. One without changes is only their profile."""

    def how_many(state: ChangeState) -> ColumnElement[int]:
        path = cast(f'$[*] ? (@.state == "{state}")', JSONPATH)
        return func.jsonb_array_length(func.jsonb_path_query_array(ApplicationCv.changes, path))

    result = await session.execute(
        select(
            ApplicationCv.application_id,
            ApplicationCv.status,
            how_many("open"),
            how_many("accepted"),
            ApplicationCv.updated_at,
        )
        .join(Application, Application.id == ApplicationCv.application_id)
        .where(Application.user_id == user_id)
    )
    rows = result.all()
    to_look_at = await _to_look_at(session, user_id, [row[0] for row in rows if row[2]])
    found: dict[uuid.UUID, CvStanding] = {}
    for application_id, status, _, accepted, at in rows:
        if status == "writing" and at > datetime.now(UTC) - QUIET:
            found[application_id] = CvStanding("writing", at)
        elif application_id in to_look_at:
            found[application_id] = CvStanding("open", at)
        elif accepted:
            found[application_id] = CvStanding("ready", at)
    return found


async def _to_look_at(
    session: AsyncSession, user_id: uuid.UUID, among: Sequence[uuid.UUID]
) -> set[uuid.UUID]:
    """The applications whose CV still has something to look at, as the page with it says."""
    if not among:
        return set()
    profile = await session.get_one(Profile, user_id)
    parts = await read_parts(session, user_id)
    rows = await session.scalars(
        select(ApplicationCv).where(ApplicationCv.application_id.in_(among))
    )
    return {
        row.application_id
        for row in rows
        if any(change.state == "open" for change in _in_place(profile, parts, _changes_of(row)))
    }


def _in_place(profile: Profile, parts: ProfileParts, changes: Sequence[Change]) -> list[Change]:
    """Without the open ones that lost their place, because the profile has changed. They would
    wait forever."""
    placed = set(compose(profile, parts, changes, marked=True).changes)
    return [change for change in changes if change.state != "open" or change.id in placed]


async def look(session: AsyncSession, application: Application) -> Look:
    """Commits."""
    row = await _find(session, application)
    await session.commit()
    return look_at(row, await read_both_sides(session, application))


def look_at(row: ApplicationCv | None, sides: BothSides) -> Look:
    changes = _changes_of(row)

    def cv(*, marked: bool) -> Cv:
        found = compose(
            sides.profile, sides.parts, changes, marked=marked,
            language=sides.language, called=sides.called,
        )  # fmt: skip
        return replace(found, asked=those_asked_for(sides.found, found.skills))

    marked = cv(marked=True)
    on_paper = best_of(marked, sides.most_skills)
    by_id = {change.id: change for change in changes}
    return Look(
        row=row,
        marked=replace(marked, skills=on_paper),
        final=cv(marked=False),
        changes=[by_id[each] for each in marked.changes],
        skills_left_out=len(marked.skills) - len(on_paper),
        gaps=skills_not_shown(sides.found, sides.person),
        can_write=bool(sides.parts.items),
        new_wordings=is_english(written_on(sides.profile, sides.parts)),
    )


async def _flush(session: AsyncSession, row: ApplicationCv) -> None:
    """Write it down, and read the time that the database sets."""
    await session.flush()
    await session.refresh(row, ["updated_at"])


def _changes_of(row: ApplicationCv | None) -> list[Change]:
    return [from_json(stored) for stored in row.changes] if row else []


async def _find(
    session: AsyncSession, application: Application, *, to_change: bool = False
) -> ApplicationCv | None:
    query = select(ApplicationCv).where(ApplicationCv.application_id == application.id)
    if to_change:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await session.scalar(query)
    if row and row.status == "writing" and row.updated_at < datetime.now(UTC) - QUIET:
        # The server that was at work on it has stopped.
        await _give_up(session, application.user_id, row, "broke_off")
        await _flush(session, row)
    if row and to_change and row.status == "writing":
        raise StillWriting
    return row


# Looking for changes


async def begin(session: AsyncSession, application: Application) -> None:
    """Get ready to look for changes. Those that are there stay until there are new ones.
    `application` has to be locked. Commits."""
    if not (await read_both_sides(session, application)).parts.items:
        raise EmptyProfile
    row = await _find(session, application, to_change=True) or _new(session, application)
    if not await use_one(session, application.user_id, "suggest_cv"):
        raise LimitReached("suggest_cv")
    row.status, row.steps = "writing", []
    row.problem = row.retry_at = None
    await session.flush()
    await board.see_if_started(session, application)
    await session.commit()


def _new(session: AsyncSession, application: Application) -> ApplicationCv:
    row = ApplicationCv(application_id=application.id, status="ready", changes=[], steps=[])
    session.add(row)
    return row


def write(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    application_id: uuid.UUID,
    *,
    seconds: float = MAX_SECONDS,
) -> Live:
    """Has a model look for changes, in about so many seconds at most."""
    return Live(
        application_id, lambda tell: _write(sessions, settings, application_id, tell, seconds)
    )


async def _write(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    application_id: uuid.UUID,
    tell: Tell,
    seconds: float,
) -> None:
    async with sessions() as session:
        row = await session.get(ApplicationCv, application_id)
        if row is None:
            return
        before = _changes_of(row)
        application = await session.get_one(Application, application_id)
        user_id = application.user_id

        async def store(steps: Sequence[Step], changes: Sequence[Change]) -> None:
            async with sessions() as other:
                await other.execute(
                    update(ApplicationCv)
                    .where(ApplicationCv.application_id == application_id)
                    .values(
                        steps=[asdict(step) for step in steps],
                        changes=[as_json(each) for each in merged(before, changes, done=False)],
                    )
                )
                await other.commit()
            tell()

        problem: Problem | None = None
        retry_at: datetime | None = None
        found: list[Change] = []
        made_by: str | None = None
        try:
            sides = await read_both_sides(session, application)
            settled = [change for change in before if change.state != "open"]
            tailor = Tailor(
                session, settings, sides, settled=settled, user_id=user_id, tell=store,
                routes=await routes_for(session, settings, user_id, "cv"), seconds=seconds,
            )  # fmt: skip
            try:
                await tailor.look()
            finally:
                found, made_by = tailor.changes, tailor.made_by
        except NoModelAvailable as exc:
            problem = "models_busy" if exc.configured else "models_missing"
            retry_at = exc.retry_at
        except Exception:
            log.exception("Looking at the CV for %s broke off", application_id)
            problem = "broke_off"
    async with sessions() as session:
        # They may have deleted it in the meantime.
        row = await session.get(ApplicationCv, application_id, with_for_update=True)
        if row is None or row.status != "writing":
            return
        row.changes = [as_json(each) for each in merged(before, found, done=problem is None)]
        if problem:
            await _give_up(session, user_id, row, problem, retry_at)
        else:
            row.status, row.made_by = "ready", made_by
        await session.commit()


async def _give_up(
    session: AsyncSession,
    user_id: uuid.UUID,
    row: ApplicationCv,
    problem: Problem,
    retry_at: datetime | None = None,
) -> None:
    """Nothing came from a model. What the rules found is there all the same."""
    row.status, row.problem, row.retry_at = "ready", problem, retry_at
    await give_back(session, user_id, "suggest_cv")


def merged(before: Iterable[Change], found: Iterable[Change], *, done: bool) -> list[Change]:
    """What was found, next to what the person has settled. Until it's `done`, texts from the
    last time that are still open stay too: a busy model shouldn't take them away."""
    stay = [
        change for change in before if change.state != "open" or (change.kind in TEXTS and not done)
    ]
    taken = {place_of(change) for change in stay if change.state != "open"}
    new = [change for change in found if place_of(change) not in taken]
    return list({place_of(change): change for change in [*stay, *new]}.values())


# What the person says. Each of these gives the CV as it is after it, and commits. The
# application has to be locked.


async def decide(
    session: AsyncSession, application: Application, change_id: str, state: ChangeState
) -> Look:
    """Accept a change, skip it, or think again. One that they made themselves is gone when
    they skip it."""
    row = await _find(session, application, to_change=True)
    changes = _changes_of(row)
    change = next((each for each in changes if each.id == change_id), None)
    if row is None or change is None:
        raise NoSuchChange
    new = None if change.by_hand and state == "skipped" else replace(change, state=state)
    sides = await read_both_sides(session, application)
    return await _save(session, application, row, sides, _instead(changes, change, new))


async def accept_all(session: AsyncSession, application: Application) -> Look:
    """Every open change but those that only the person can confirm."""
    sides = await read_both_sides(session, application)
    if (row := await _find(session, application, to_change=True)) is None:
        return look_at(None, sides)
    changes = [
        replace(change, state="accepted")
        if change.state == "open" and not change.doubts
        else change
        for change in _changes_of(row)
    ]
    return await _save(session, application, row, sides, changes)


async def write_by_hand(
    session: AsyncSession, application: Application, kind: TextKind, line: str, text: str
) -> Look:
    """A headline, a summary or a line in their own words. `line` is what a line says on the
    profile. This CV does without the line when `text` is empty."""
    sides = await read_both_sides(session, application)
    entry: str | None = None
    if kind == "line":
        before = line
        items = [item for item in sides.parts.items if line in item.highlights]
        if not items:
            raise NoSuchChange
        entry = key_of(items[0])
    else:
        now = sides.profile.headline if kind == "headline" else sides.profile.summary
        before = (now or "").strip()
    row = await _find(session, application, to_change=True) or _new(session, application)
    changes = _changes_of(row)
    mine = Change(
        new_id(),
        kind,
        before=(before,) if before else (),
        after=(text,) if text else (),
        entry=entry,
        state="accepted",
        by_hand=True,
    )
    old = next((each for each in changes if place_of(each) == place_of(mine)), None)
    if old:
        # What the ad asks for there is still worth seeing.
        mine = replace(mine, id=old.id, ad=old.ad)
    new = mine if text != before else None
    return await _save(session, application, row, sides, _instead(changes, old, new))


async def leave_out(
    session: AsyncSession, application: Application, entry: str, *, out: bool
) -> Look:
    """Do without a job, a project or a section of their own on this CV, or put it on it."""
    sides = await read_both_sides(session, application)
    found = {key_of(item): (item.title, is_on_cv(item)) for item in sides.parts.items}
    for own in sides.profile.own_sections:
        found[key_of_own(own["heading"])] = own["heading"], own.get("on_cv", True)
    if entry not in found:
        raise NoSuchChange
    name, on_cv = found[entry]
    row = await _find(session, application, to_change=True) or _new(session, application)
    changes = _changes_of(row)
    kind: ChangeKind = "left_out" if on_cv else "put_on"
    mine = Change(new_id(), kind, (name,), (), entry=entry, by_hand=True)
    old = next((each for each in changes if place_of(each) == place_of(mine)), None)
    if out == on_cv:
        new = replace(old or mine, state="accepted")
    else:
        # It's the way it is on their other CVs again.
        new = replace(old, state="skipped") if old and not old.by_hand else None
    return await _save(session, application, row, sides, _instead(changes, old, new))


def _instead(changes: Sequence[Change], old: Change | None, new: Change | None) -> list[Change]:
    """The changes with one put in the place of another, added, or taken away."""
    kept = [new if change is old else change for change in changes]
    return [change for change in [*kept, None if old else new] if change]


async def _save(
    session: AsyncSession,
    application: Application,
    row: ApplicationCv,
    sides: BothSides,
    changes: Sequence[Change],
) -> Look:
    was_open = any(change.state == "open" for change in _changes_of(row))
    row.changes = [as_json(change) for change in _in_place(sides.profile, sides.parts, changes)]
    now = look_at(row, sides)
    await _flush(session, row)
    if was_open and not now.count("open") and now.count("accepted"):
        await board.write_down(session, application, "cv")
    await board.see_if_started(session, application)
    await session.commit()
    return now


async def start_over(session: AsyncSession, application: Application) -> Look:
    """Forget every change. The CV is the profile again."""
    if row := await _find(session, application, to_change=True):
        await session.delete(row)
        await session.flush()
        await board.see_if_started(session, application)
    await session.commit()
    return look_at(None, await read_both_sides(session, application))
