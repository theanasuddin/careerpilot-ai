"""Setting the stage for the demo: Mira's profile, the ads that were written for her, and her
board, with every date counted from today.

The scheduler does it every night, and again after a deployment that changed the story.
"""

import json
import logging
import re
import uuid
from collections.abc import Iterable, Iterator
from dataclasses import asdict, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.ads.look import ad_in_text
from landswell.attachments.service import DEMO, DEMO_FOLDER
from landswell.core.steps import Step, Steps
from landswell.cv.changes import Change, as_json, key_of, new_id
from landswell.cv.rules import suggest
from landswell.db.models import (
    AgentRun,
    Application,
    ApplicationCv,
    ApplicationEvent,
    ApplicationText,
    Attachment,
    Interview,
    Job,
    Profile,
    SavedSearch,
    ScoutedJob,
    Task,
    WritingSample,
)
from landswell.demo import DEMO_PERSON, story
from landswell.demo.days import ZONE, moment, soon
from landswell.demo.interview import put_ready
from landswell.demo.story import (
    BOARD,
    HER_TEXTS,
    MADE_UP,
    PAPERS,
    SAVED_LATELY,
    SEARCHES,
    SIGNATURE,
    Ad,
    Progress,
    Talk,
    Wording,
)
from landswell.demo.versions import ON_STAGE
from landswell.jobs.added import as_a_job
from landswell.jobs.reading import read_ads
from landswell.letters.claims import check_line
from landswell.letters.sources import BothSides, read_both_sides
from landswell.matching.service import refresh_matches
from landswell.profile.sample import write_sample
from landswell.scout.candidates import shortlist
from landswell.sources.text import fold, work_mode_from
from landswell.tasks.queue import enqueue
from landswell.typeset.store import save_signature
from landswell.voice.store import add_sample

log = logging.getLogger(__name__)

DEMO_DAY = "demo_day"
# Before the boards, because someone who opens the demo after midnight would see yesterday's.
PRIORITY = 4
# Her round begins before everyone else's, so nobody waits for hers.
HER_HOUR = 5
KEEP_RUNS = timedelta(days=2)


async def queue_demo_day(session: AsyncSession, now: datetime | None = None) -> bool:
    """Queue it unless today's is there already. The caller commits."""
    today = (now or datetime.now(UTC)).astimezone(ZONE).date()
    key = f"{DEMO_DAY}:{today}:{ON_STAGE}"
    if await session.scalar(select(Task.id).where(Task.idempotency_key == key)):
        return False
    return await enqueue(
        session, DEMO_DAY, {"day": today.isoformat()}, idempotency_key=key, priority=PRIORITY
    )


async def set_the_stage(session: AsyncSession, today: date) -> None:
    """Doing it twice gives the same. The caller commits, so visitors see all of it at once."""
    await write_sample(
        session,
        DEMO_PERSON,
        digest_enabled=False,
        alerts_enabled=False,
        digest_hour=HER_HOUR,
        document_design={"signature": True},
        writing={},
    )
    await save_signature(session, DEMO_PERSON, SIGNATURE)
    # Her daily round needs someone who has a use for it.
    seen = update(Profile).where(Profile.user_id == DEMO_PERSON).values(last_seen_at=func.now())
    await session.execute(seen.execution_options(synchronize_session=False))
    await _tidy_up(session)
    for title, text in HER_TEXTS:
        await add_sample(session, DEMO_PERSON, title, text)
    session.add_all(_her_papers(today))
    jobs = await _put_up_ads(session, today)
    applications = {
        ad: await _put_on_board(session, jobs[ad], progress, today)
        for ad, progress in BOARD.items()
    }
    # Those who are further along first: what one employer has asked her helps with the next.
    for ad, progress in reversed(BOARD.items()):
        if progress.rehearsed:
            await put_ready(session, applications[ad], progress.rehearsed, today)
    await _save_real_ones(session, today)
    session.add_all(
        SavedSearch(
            user_id=DEMO_PERSON,
            name=kept.name,
            filters=kept.search.model_dump(exclude_defaults=True),
            looked_at=moment(today, kept.days, kept.at),
        )
        for kept in SEARCHES
    )


async def _tidy_up(session: AsyncSession) -> None:
    """Her board begins anew, and every job may come up again in her daily round."""
    old_run = AgentRun.created_at < datetime.now(UTC) - KEEP_RUNS
    everything = (
        (Application, None),
        (ScoutedJob, None),
        (SavedSearch, None),
        (WritingSample, None),
        (Attachment, None),
        (AgentRun, old_run),
    )
    for table, where in everything:
        gone = delete(table).where(table.user_id == DEMO_PERSON)
        if where is not None:
            gone = gone.where(where)
        await session.execute(gone.execution_options(synchronize_session=False))


def _her_papers(today: date) -> Iterator[Attachment]:
    """The files came with our code, and so did what the app read in them."""
    read = json.loads((DEMO_FOLDER / "read.json").read_text())
    for paper in PAPERS:
        added = moment(today, paper.days, paper.at)
        yield Attachment(
            user_id=DEMO_PERSON,
            storage_path=f"{DEMO}{paper.name}",
            created_at=added,
            updated_at=added,
            checked_at=added,
            **read[paper.name],
        )


# The ads


async def _put_up_ads(session: AsyncSession, today: date) -> dict[Ad, int]:
    """The ID that each of them has as a job."""
    rows = [_as_row(ad, today) for ad in BOARD]
    upsert = insert(Job).values(rows)
    stored = await session.execute(
        upsert.on_conflict_do_update(
            index_elements=["fingerprint"],
            set_={name: upsert.excluded[name] for name in rows[0] if name != "fingerprint"},
        ).returning(Job.company_name, Job.id)
    )
    ids = {company: job_id for company, job_id in stored}
    jobs = {ad: ids[ad.company] for ad in BOARD}
    # One that isn't in the story any more.
    await session.execute(
        delete(Job)
        .where(Job.added_by == DEMO_PERSON, Job.id.not_in(jobs.values()))
        .execution_options(synchronize_session=False)
    )
    # Only open ads get read and scored, so the ones that are gone close after that.
    await read_ads(session, job_ids=list(jobs.values()))
    await refresh_matches(session, DEMO_PERSON)
    for ad, job_id in jobs.items():
        if ad.gone is not None:
            closed = moment(today, ad.gone, time(7))
            await session.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(closed_at=closed, last_seen_at=closed - timedelta(hours=4))
                .execution_options(synchronize_session=False)
            )
    return jobs


def _as_row(ad: Ad, today: date) -> dict[str, Any]:
    text = f"{ad.text}\n{MADE_UP.format(company=ad.company)}"
    if ad.closes is not None:
        closes = today + timedelta(days=ad.closes)
        text = text.replace("{closes}", f"{closes.day} {closes:%B %Y}")
    listed = moment(today, ad.listed, time(8))
    found = ad_in_text(text, today).ad
    found.title, found.company, found.location = ad.title, ad.company, ad.location
    found.work_mode = found.work_mode or work_mode_from(ad.location)
    return as_a_job(found) | {
        "added_by": DEMO_PERSON,
        "fingerprint": f"demo:{re.sub(r'[^a-z0-9]+', '-', fold(ad.company))}",
        "listed_at": listed,
        "first_seen_at": listed,
        "last_seen_at": func.now(),
        "closed_at": None,
        "reader_version": 0,
    }


# The board


async def _save_real_ones(session: AsyncSession, today: date) -> None:
    """She can't have saved a job before there was an ad for it."""
    left = list((await shortlist(session, DEMO_PERSON)).ids)
    listed = {
        job_id: at
        for job_id, at in await session.execute(
            select(Job.id, Job.listed_at).where(Job.id.in_(left))
        )
    }
    for progress in SAVED_LATELY:
        saved = progress.moves[0]
        at = moment(today, saved.days, saved.at)
        job_id = next((job_id for job_id in left if listed[job_id] < at), None)
        if job_id is not None:
            left.remove(job_id)
            await _put_on_board(session, job_id, progress, today)


async def _put_on_board(
    session: AsyncSession, job_id: int, each: Progress, today: date
) -> Application:
    def ago(when: story.Moved | story.Note | story.Written | story.Try) -> datetime:
        return moment(today, when.days, when.at)

    first, last = each.moves[0], each.moves[-1]
    applied = next((ago(move) for move in each.moves if move.stage == "applied"), None)
    tries = [answer for rehearsed in each.rehearsed for answer in rehearsed.tries]
    times = [ago(when) for when in (*each.moves, *each.notes, *each.texts, *tries)]
    step, in_days = each.next_step or (None, 0)
    application = Application(
        id=uuid.uuid4(),
        user_id=DEMO_PERSON,
        job_id=job_id,
        stage=last.stage,
        outcome=last.outcome,
        reason=each.reason,
        applied_on=applied.date() if applied else None,
        next_step=step,
        next_on=soon(today, in_days) if step else None,
        started=len(times) > 1 or each.next_step is not None,
        moved_at=ago(last),
        created_at=ago(first),
        updated_at=max(times),
    )
    session.add(application)
    await session.flush()

    def happened(kind: str, at: datetime, **values: Any) -> ApplicationEvent:
        return ApplicationEvent(application_id=application.id, kind=kind, at=at, **values)

    events = [
        happened("stage", ago(move), stage=move.stage, outcome=move.outcome, by_agent=move.by_agent)
        for move in each.moves
    ]
    events += [happened("note", ago(note), text=note.text) for note in each.notes]
    session.add_all(_as_interview(application, talk, today) for talk in each.talks)
    for text in each.texts:
        at = ago(text)
        kind = "answer" if text.question else "letter"
        session.add(
            ApplicationText(
                application_id=application.id,
                kind=kind,
                question=text.question,
                max_chars=text.max_chars,
                status="approved" if text.approved else "draft",
                body=text.text,
                approved_at=at if text.approved else None,
                created_at=at,
                updated_at=at,
            )
        )
        if text.approved:
            events.append(happened(kind, at, text=text.question))
    if each.cv_on:
        at = moment(today, *each.cv_on)
        changes, steps = await _look_at_cv(session, application, each)
        session.add(
            ApplicationCv(
                application_id=application.id,
                changes=[as_json(change) for change in changes],
                steps=[asdict(step) for step in steps],
                created_at=at,
                updated_at=at,
            )
        )
        if each.cv_done:
            events.append(happened("cv", at))
    events.sort(key=lambda event: event.at)
    session.add_all(events)
    await session.flush()
    return application


def _as_interview(application: Application, talk: Talk, today: date) -> Interview:
    ahead = talk.days > 0
    day = soon(today, talk.days) if ahead else moment(today, -talk.days, talk.at).date()
    return Interview(
        application_id=application.id,
        name=talk.name,
        kind=talk.kind,
        held_on=day,
        starts_at=talk.at,
        minutes=talk.minutes,
        place=talk.place,
        people=list(talk.people),
        notes=talk.notes,
    )


async def _look_at_cv(
    session: AsyncSession, application: Application, each: Progress
) -> tuple[list[Change], list[Step]]:
    """The changes, and what our own code did to get at them."""
    steps = Steps()
    await steps.begin("read", "Reading the ad and your CV")
    sides = await read_both_sides(session, application)
    lines = sum(len(item.highlights) for item in sides.parts.items)
    await steps.done(
        "Read the ad and your CV",
        f"{len(sides.grounds.ad)} lines of the ad and {lines} of your CV.",
    )
    await steps.begin("check", "Checking new wordings against your profile")
    changes = cv_changes(each.wordings, sides, accepted=each.cv_done)
    unsure = sum(bool(change.doubts) for change in changes)
    count = len(each.wordings)
    await steps.done(
        f"Checked {count} new wording{'' if count == 1 else 's'} against your profile",
        f"{unsure} says more than it does, so that one asks you."
        if unsure == 1
        else f"{unsure} say more than it does, so those ask you."
        if unsure
        else "It backs all of them.",
    )
    return changes, steps.so_far


def cv_changes(
    wordings: Iterable[Wording], sides: BothSides, *, accepted: bool = False
) -> list[Change]:
    """What to change on her CV for one job: the story's wordings, and what our own rules say
    about the order of things."""
    changes = [_as_change(wording, sides) for wording in wordings]
    changes += suggest(sides.found, sides.person, sides.profile, sides.parts)
    if accepted:
        changes = [replace(change, state="accepted") for change in changes]
    return changes


def _as_change(wording: Wording, sides: BothSides) -> Change:
    grounds, items = sides.grounds, sides.parts.items
    before = (sides.profile.headline if wording.kind == "headline" else sides.profile.summary) or ""
    entry, doubts = None, ()
    if wording.line is not None:
        index, before = next(
            (index, line)
            for index, item in enumerate(items)
            for line in item.highlights
            if line.startswith(wording.line)
        )
        entry = key_of(items[index])
        doubts = check_line(wording.text, grounds.entries[index], grounds).unsure
    return Change(
        new_id(),
        wording.kind,
        before=(before,),
        after=(wording.text,),
        entry=entry,
        why=wording.why,
        ad=tuple(
            line for words in wording.answers for line in grounds.whole_ad if words in line.text
        ),
        doubts=doubts,
    )
