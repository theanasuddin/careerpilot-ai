"""Do letters and answers come out well with the models as they are today?

POST /internal/check-letter has one written for a made-up person, to a job that's really open,
and shows what the checks made of the first draft and of the last one.
"""

import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy import any_, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.core.config import Settings
from landswell.db.models import Application, Job, JobRequirements
from landswell.demo import DEMO_PERSON
from landswell.letters.review import review
from landswell.letters.sources import read_both_sides
from landswell.letters.write import Writer, problems_of
from landswell.llm.router import ROUTES, NoModelAvailable, Routes, only
from landswell.profile.sample import SAMPLE_NAME, calls_of, made_up_person, unanswered
from landswell.voice.tones import Opening
from landswell.voice.voice import VoiceName
from landswell.voice.writing import Writing


@dataclass
class LetterCheck:
    job: str
    body: str = ""
    # What the person would have to say first, when it's an answer.
    asks: str | None = None
    words: int = 0
    # How many sentences there are, and the ones the person would have to settle.
    sentences: int = 0
    left: list[dict[str, Any]] = field(default_factory=list)
    seconds: float = 0.0
    tokens: int = 0
    steps: list[dict[str, Any]] = field(default_factory=list)
    unanswered: list[str] = field(default_factory=list)


async def an_ad(sessions: async_sessionmaker[AsyncSession], job_id: int | None) -> Job | None:
    """One to try things on: the newest that asks for Python, unless it's a certain one."""
    ads = select(Job)
    if job_id is None:
        ads = (
            ads.join(JobRequirements, JobRequirements.job_id == Job.id)
            .where(Job.added_by.is_(None), Job.closed_at.is_(None), Job.language == "en")
            .where(literal("python") == any_(JobRequirements.must_skills))
            .order_by(Job.listed_at.desc(), Job.id)
            .limit(1)
        )
    else:
        # A job that someone added is theirs alone.
        ads = ads.where(Job.id == job_id, or_(Job.added_by.is_(None), Job.added_by == DEMO_PERSON))
    async with sessions() as session:
        return await session.scalar(ads)


async def check_letter(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    job_id: int | None = None,
    short: bool = False,
    own_words: str | None = None,
    question: str | None = None,
    max_chars: int | None = None,
    model: str | None = None,
    effort: str | None = None,
    system: str | None = None,
    tone: VoiceName = "plain",
    opens: Opening = "them",
    samples: Sequence[str] = (),
) -> LetterCheck | None:
    """A letter, or an answer when there's a `question`. `model` is part of the name of the
    only model to write the draft, `effort` how long it thinks, and `system` other instructions
    for a letter. None for the usual ones, and for the newest ad that asks for Python. `samples`
    are texts of the person whose way of writing is "own"."""
    if (job := await an_ad(sessions, job_id)) is None:
        return None
    check = LetterCheck(f"{job.title}, {job.company_name}")
    async with made_up_person(sessions) as user_id, sessions() as session:
        application = Application(user_id=user_id, job_id=job.id)
        sides = await read_both_sides(session, application)
        grounds = sides.grounds.with_own_words(own_words)
        routes: Routes = {**ROUTES, "write_text": only("write_text", model, effort)}
        voice = Writing(samples=tuple(samples)).voice(tone)
        writer = Writer(
            session, settings, grounds, user_id=user_id, voice=voice, routes=routes, system=system
        )
        started = time.monotonic()
        try:
            if question:
                written = await writer.answer(question, max_chars=max_chars)
            else:
                written = await writer.letter(SAMPLE_NAME, short=short, opens=opens)
        except NoModelAvailable:
            pass
        else:
            asked = grounds.with_question(question)
            found = review(
                written.body, asked, named=written.named, voice=voice, opens=written.opens or opens
            )
            check.body, check.asks, check.words = written.body, written.asks, found.words
            check.sentences = len(found.sentences)
            check.left = [
                {"text": each.text, "why": problems_of(each)}
                for each in found.sentences
                if problems_of(each)
            ]
        check.seconds = round(time.monotonic() - started, 1)
        check.steps = [
            {key: value for key, value in asdict(step).items() if value} for step in writer.steps
        ]
        calls = await calls_of(sessions, user_id)
        check.tokens = sum(call.input_tokens + call.output_tokens for call in calls)
        check.unanswered = unanswered(calls)
    return check
