"""A letter that visitors of the demo can watch being written.

A model writes it for one of Mira's jobs the way it writes everyone's, and it's kept when the
checks have nothing to say about it. Visitors see the recording, so nobody waits for a model or
uses up what others need. The real thing is over in three seconds, which is too quick to follow,
so it's played back slower.
"""

import asyncio
import time
import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.core.config import Settings
from careerpilot.core.steps import Step, TellSteps
from careerpilot.db.models import Application, ApplicationText, DemoRun, Job, Profile
from careerpilot.demo import DEMO_PERSON
from careerpilot.demo.reel import NotKept
from careerpilot.demo.stage import LETTER_VERSION
from careerpilot.demo.story import HARBOURS
from careerpilot.demo.visitors import own_copy
from careerpilot.letters.claims import Grounds
from careerpilot.letters.review import RestsOn, Sentence, review
from careerpilot.letters.store import as_json, from_json, read_grounds
from careerpilot.letters.write import Writer, Written
from careerpilot.llm.router import ROUTES

# A job she has saved, with a letter that isn't ready.
FOR = HARBOURS.company
GOAL = f"The letter to {FOR}"
# The ad and her profile stay the same, so it only gets old when the instructions do. This is for
# what they don't say, such as another version of the model.
GETS_OLD = timedelta(days=30)
WORDS = range(120, 231)
# Whoever watches should see a model at work, and not one that waits for its turn.
WAITED = 15_000
# How long a step works at least and at most, and how long there is to read what it found.
WORKS, WORKS_AT_MOST, READS = 0.8, 2.5, 1.5


class Frame(TypedDict):
    # How many milliseconds after the one before.
    after: int
    # All the steps as they were then.
    steps: list[dict[str, Any]]


async def _application(session: AsyncSession, user_id: uuid.UUID) -> Application | None:
    """Hers for that job, or the one in a visitor's copy."""
    return await session.scalar(
        select(Application)
        .join(Job, Job.id == Application.job_id)
        .where(Application.user_id == user_id, Job.added_by == DEMO_PERSON, Job.company_name == FOR)
    )


# Recording


async def is_due(session: AsyncSession, now: datetime | None = None) -> bool:
    """Whether there's no recording, or one that we wouldn't get like this today."""
    kept = await session.get(DemoRun, GOAL)
    old = (now or datetime.now(UTC)) - GETS_OLD
    if kept is None or kept.story != LETTER_VERSION or kept.made_at < old:
        return True
    if (application := await _application(session, DEMO_PERSON)) is None:
        return False
    # The checks may have learned something since.
    grounds = await read_grounds(session, application)
    return _not_for_show(_written(kept), grounds) is not None


async def record_letter(sessions: async_sessionmaker[AsyncSession], settings: Settings) -> None:
    """Have it written, and keep how that went. Raises NotKept when it can't be shown, and
    NoModelAvailable. Then the one before stays."""
    frames: list[Frame] = []
    last = time.monotonic()

    async def listen(steps: Sequence[Step]) -> None:
        nonlocal last
        now = time.monotonic()
        # Copies, because the steps go on changing.
        shown = [asdict(step) for step in steps]
        frames.append({"after": round((now - last) * 1000), "steps": shown})
        last = now

    async with own_copy(sessions) as user_id, sessions() as session:
        application = await _application(session, user_id)
        if application is None:
            raise NotKept(f"She has nothing on her board for {FOR}.")
        grounds = await read_grounds(session, application)
        profile = await session.get_one(Profile, user_id)
        written = await Writer(session, settings, grounds, tell=listen).letter(profile.full_name)
    if wrong := _not_for_show(written, grounds):
        raise NotKept(wrong)
    values = {
        "frames": frames,
        "story": LETTER_VERSION,
        "answer": {
            "text": written.body,
            "rests_on": {sentence: as_json(basis) for sentence, basis in written.named.items()},
            "jobs": [],
        },
        "models": [written.made_by],
        "milliseconds": sum(step.milliseconds for step in written.steps),
    }
    async with sessions() as session:
        await session.execute(
            insert(DemoRun)
            .values(goal=GOAL, **values)
            .on_conflict_do_update(index_elements=["goal"], set_=values | {"made_at": func.now()})
        )
        await session.commit()


def _not_for_show(written: Written, grounds: Grounds) -> str | None:
    """It's one of our best, and there's nothing left in it to settle."""
    found = review(written.body, grounds, named=written.named)
    if marked := [marks for sentence in found.sentences if (marks := _marks_on(sentence))]:
        return " ".join(marked)
    if found.words not in WORDS:
        return f"The letter has {found.words} words."
    if written.made_by != ROUTES["write_text"][0].label:
        return f"The letter is by {written.made_by}."
    for step in written.steps:
        if step.status != "done" or step.milliseconds > WAITED:
            return f"\u201c{step.title}\u201d took {step.milliseconds} ms and is {step.status}."
    return None


def _marks_on(sentence: Sentence) -> str | None:
    """For whoever wonders why there's no new letter."""
    habits, typos = map(str, sentence.habits), (typo.what for typo in sentence.typos)
    marks = [*sentence.doubts, *habits, *typos]
    return f"\u201c{sentence.text}\u201d {' '.join(marks)}" if marks else None


def _written(kept: DemoRun) -> Written:
    basis: Mapping[str, Any] = kept.answer["rests_on"]
    named: dict[str, RestsOn] = {sentence: from_json(lines) for sentence, lines in basis.items()}
    steps = [Step(**step) for step in kept.frames[-1]["steps"]]
    return Written(kept.answer["text"], named, kept.models[0], steps)


# Playing back


async def on_show(session: AsyncSession, visitor: uuid.UUID) -> Application | None:
    """The application whose letter they can watch being written. None when there's no recording
    yet, or when they've taken the job off their board."""
    if await session.scalar(select(DemoRun.goal).where(DemoRun.goal == GOAL)) is None:
        return None
    return await _application(session, visitor)


async def play(
    session: AsyncSession, application: Application, text: ApplicationText, tell: TellSteps
) -> Written:
    """Writes the text of a visitor the way it was written before."""
    kept = await session.get_one(DemoRun, GOAL)
    written, frames = _written(kept), kept.frames
    # The database has others to serve in the meantime.
    await session.commit()
    for frame in frames:
        steps = [Step(**step) for step in frame["steps"]]
        await asyncio.sleep(_pause(steps, frame["after"]))
        await tell(steps)
    await asyncio.sleep(READS)
    return written


def _pause(steps: Collection[Step], after: int) -> float:
    """How many seconds to wait before showing these."""
    *before, last = steps
    if last.status == "working":
        return READS if before else 0
    return min(max(after / 1000, WORKS), WORKS_AT_MOST)
