"""A letter that visitors of the demo can watch being written, in the tone they pick.

A model writes it for one of Mira's jobs the way it writes everyone's, once in each tone and with
each way to begin, and it's kept when the checks have nothing to say about it. Visitors see the
recording, so nobody waits for a model or uses up what others need. The real thing is over in a few
seconds, which is too quick to follow, so it's played back slower.
"""

import asyncio
import time
import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.core.config import Settings
from landswell.core.steps import Step, TellSteps
from landswell.db.models import Application, ApplicationText, DemoRun
from landswell.demo import DEMO_PERSON, NotKept
from landswell.demo.story import HARBOURS
from landswell.demo.versions import LETTER_VERSIONS
from landswell.demo.visitors import application_for, own_copy
from landswell.letters.review import RestsOn, Sentence, review
from landswell.letters.sources import BothSides, read_both_sides
from landswell.letters.store import as_json, from_json
from landswell.letters.write import Writer, Written
from landswell.llm.router import ROUTES
from landswell.voice.tones import Opening
from landswell.voice.voice import VoiceName

# A job she has saved, with a letter that isn't ready.
FOR = HARBOURS.company
GOAL = f"The letter to {FOR}"


@dataclass(frozen=True)
class Take:
    """One of the ways to write it."""

    tone: VoiceName = "plain"
    opens: Opening = "them"

    @property
    def goal(self) -> str:
        """What it's kept under. The plain one was there before the others."""
        return GOAL if self == Take() else f"{GOAL}, {self.tone}, {self.opens} first"

    @property
    def version(self) -> str:
        return LETTER_VERSIONS[self.tone, self.opens]


TAKES = tuple(Take(*each) for each in LETTER_VERSIONS)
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


# Recording


async def takes_to_record(session: AsyncSession, now: datetime | None = None) -> list[Take]:
    """Those without a recording, or with one that we wouldn't get like this today."""
    old = (now or datetime.now(UTC)) - GETS_OLD
    kept = await _kept(session)
    application = await application_for(session, DEMO_PERSON, FOR)
    sides = await read_both_sides(session, application) if application else None

    def is_due(take: Take) -> bool:
        there = kept.get(take)
        if there is None or there.story != take.version or there.made_at < old:
            return True
        # The checks may have learned something since.
        return sides is not None and _not_for_show(_written(there), sides, take) is not None

    return [take for take in TAKES if is_due(take)]


async def _kept(session: AsyncSession) -> dict[Take, DemoRun]:
    goals = {take.goal: take for take in TAKES}
    rows = await session.scalars(select(DemoRun).where(DemoRun.goal.in_(goals)))
    return {goals[row.goal]: row for row in rows}


async def record_letter(
    sessions: async_sessionmaker[AsyncSession], settings: Settings, take: Take
) -> None:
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
        application = await application_for(session, user_id, FOR)
        if application is None:
            raise NotKept(f"She has nothing on her board for {FOR}.")
        sides = await read_both_sides(session, application)
        writer = Writer(session, settings, sides.grounds, tell=listen, voice=sides.voice(take.tone))
        written = await writer.letter(sides.profile.full_name, opens=take.opens)
    if wrong := _not_for_show(written, sides, take):
        raise NotKept(f"{take.tone}, {take.opens} first: {wrong}")
    values = {
        "frames": frames,
        "story": take.version,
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
            .values(goal=take.goal, **values)
            .on_conflict_do_update(index_elements=["goal"], set_=values | {"made_at": func.now()})
        )
        await session.commit()


def _not_for_show(written: Written, sides: BothSides, take: Take) -> str | None:
    """It's one of our best, and there's nothing left in it to settle."""
    voice = sides.voice(take.tone)
    found = review(written.body, sides.grounds, named=written.named, voice=voice, opens=take.opens)
    if marked := [marks for sentence in found.sentences if (marks := _marks_on(sentence))]:
        return " ".join(marked)
    if found.words not in WORDS:
        return f"The letter has {found.words} words."
    if written.made_by.split(" on ")[0] != ROUTES["write_text"][0].short_name:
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


@dataclass(frozen=True)
class OnShow:
    """The application whose letter they can watch being written, and in which ways."""

    application: Application
    takes: tuple[Take, ...]

    def closest(self, tone: VoiceName | None, opens: Opening) -> Take:
        """The one they asked for, or else one that's like it."""
        wanted = Take(tone or "own", opens)
        return min(
            self.takes,
            key=lambda take: (take.tone != wanted.tone, take.opens != wanted.opens),
        )

    def other_than(self, first: Take) -> Opening | None:
        """How else a letter in the same tone can begin."""
        for take in self.takes:
            if take.tone == first.tone and take.opens != first.opens:
                return take.opens
        return None


async def on_show(session: AsyncSession, visitor: uuid.UUID) -> OnShow | None:
    """None when there's no recording yet, or when they've taken the job off their board."""
    kept = await _kept(session)
    application = await application_for(session, visitor, FOR) if kept else None
    takes = tuple(take for take in TAKES if take in kept)
    return OnShow(application, takes) if application else None


async def play(
    session: AsyncSession, application: Application, text: ApplicationText, tell: TellSteps
) -> Written:
    """Writes the text of a visitor the way it was written before."""
    take = Take(text.tone or "plain", text.opens or "them")  # type: ignore[arg-type]
    kept = await session.get_one(DemoRun, take.goal)
    written, frames = replace(_written(kept), opens=take.opens), kept.frames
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
