"""Keeping letters and answers: writing them, what the person decides about a sentence, and
approval.

The web app and the agent both go through here. A text is written in a task of its own that
stores every step, so a page that lost its connection reads the same text from the database.
The one that was there before stays until the new one is done.
"""

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.applications import board
from landswell.core.config import Settings
from landswell.core.live import Live, Tell
from landswell.core.steps import Step, TellSteps
from landswell.db.models import Application, ApplicationText, Job
from landswell.db.usage import Action, give_back, use_one
from landswell.letters.questions import ALIKE, alike, only_they_know
from landswell.letters.review import RestsOn, Review, review, unchecked
from landswell.letters.sources import BothSides, read_both_sides
from landswell.letters.text import lines_of, names_of
from landswell.letters.write import MAX_SECONDS, Writer, Written
from landswell.llm.grounding import Line
from landswell.llm.own import routes_for
from landswell.llm.router import NoModelAvailable
from landswell.reading.spelling import is_english
from landswell.sources.text import fold
from landswell.voice.tones import Opening
from landswell.voice.voice import Voice, VoiceName

log = logging.getLogger(__name__)

# Writing takes less time than this. One that has been quiet for longer ended with the server
# it was written on.
QUIET = timedelta(minutes=3)
# A server stops after 300 seconds, whatever it's doing.
MAX_SECONDS_FOR_TWO = 280.0

Decision = Literal["vouch", "keep", "reopen", "remove"]
Problem = Literal["models_busy", "models_missing", "broke_off"]
# What belongs to one version of a text, next to when it was approved.
_VERSION = (
    "body", "vouched", "kept", "rests_on", "steps", "made_by", "own_words", "short", "tone",
    "opens",
)  # fmt: skip
_SIDES = ("ad", "profile")
# Forms with more questions than this are rare, and worth a second thought.
MAX_QUESTIONS = 25
_WRITES: dict[str, Action] = {"letter": "write_letter", "answer": "write_answer"}


class NoSuchText(Exception):
    """There's none with this ID, or it's someone else's."""


class NoSuchSentence(Exception):
    """The text has changed since the page showed it."""


class StillWriting(Exception):
    """A model is at work on it."""


class LimitReached(Exception):
    """That was the last one for today."""

    def __init__(self, action: Action) -> None:
        super().__init__(action)
        self.action: Action = action


class EmptyProfile(Exception):
    """There's nothing to write about yet."""


class InDoubt(Exception):
    """A sentence in it says something that nothing backs up."""


class TooManyQuestions(Exception):
    """One application has room for MAX_QUESTIONS."""


class NothingBefore(Exception):
    """There's no earlier version to go back to."""


class NothingBetter(Exception):
    """No model found a better way to say it."""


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
        query = query.with_for_update(of=ApplicationText).execution_options(populate_existing=True)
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


def voice_of(text: ApplicationText, sides: BothSides) -> Voice:
    """How a text is meant to sound. What someone wrote themselves is held to their own way."""
    name = text.tone or ("plain" if text.made_by else "own")
    return sides.voice(name)  # type: ignore[arg-type]


def look_over(text: ApplicationText, sides: BothSides) -> Review:
    """Both checks, with what the person has decided so far."""
    if (text.question and only_they_know(text.question)) or not is_english(text.body):
        return unchecked(text.body, sides.grounds)
    return review(
        text.body,
        sides.grounds.with_question(text.question).with_own_words(text.own_words),
        named={sentence: from_json(lines) for sentence, lines in text.rests_on.items()},
        vouched=text.vouched,
        kept=text.kept,
        voice=voice_of(text, sides),
        opens=text.opens or "them",  # type: ignore[arg-type]
    )


async def better_writer(
    session: AsyncSession, settings: Settings, letter: ApplicationText, sides: BothSides
) -> bool:
    """Whether a draft is from a model that only stood in, and one that writes better, or that
    the person has picked, has time now."""
    user_id = sides.profile.user_id
    routes = await routes_for(session, settings, user_id, "writing")
    # The same model writes the same letter, wherever it runs.
    writers = list(dict.fromkeys(model.short_name for model in routes["write_text"]))
    wrote = (letter.made_by or "").split(" on ")[0]
    if letter.status != "draft" or wrote not in writers[1:]:
        return False
    grounds = sides.grounds.with_own_words(letter.own_words)
    writer = Writer(
        session, settings, grounds, user_id=user_id, voice=voice_of(letter, sides), routes=routes
    )
    free = await writer.who_would_write(short=letter.short)
    return free is not None and writers.index(free.short_name) < writers.index(wrote)


@dataclass(frozen=True)
class Standing:
    """How far a letter is, for lists of applications."""

    state: Literal["writing", "draft", "approved"]
    # When it was approved, or else when it last changed.
    at: datetime


async def standings(session: AsyncSession, user_id: uuid.UUID) -> dict[uuid.UUID, Standing]:
    """How far someone's letters are, by application. Empty ones aren't there."""
    rows = await session.execute(
        select(
            ApplicationText.application_id,
            ApplicationText.status,
            ApplicationText.body != "",
            ApplicationText.approved_at,
            ApplicationText.updated_at,
        )
        .join(Application, Application.id == ApplicationText.application_id)
        .where(Application.user_id == user_id, ApplicationText.kind == "letter")
    )
    found: dict[uuid.UUID, Standing] = {}
    for application_id, status, there, approved_at, updated_at in rows:
        if status == "writing" and updated_at > datetime.now(UTC) - QUIET:
            found[application_id] = Standing("writing", updated_at)
        elif there and approved_at:
            found[application_id] = Standing("approved", approved_at)
        elif there:
            found[application_id] = Standing("draft", updated_at)
    return found


async def answers_there(session: AsyncSession, user_id: uuid.UUID) -> dict[uuid.UUID, int]:
    """How many questions of a form have an answer, by application."""
    rows = await session.execute(
        select(ApplicationText.application_id, func.count())
        .join(Application, Application.id == ApplicationText.application_id)
        .where(
            Application.user_id == user_id,
            ApplicationText.kind == "answer",
            ApplicationText.body != "",
        )
        .group_by(ApplicationText.application_id)
    )
    return {application_id: count for application_id, count in rows}


def names_company(question: str, company: str) -> bool:
    """ "Why Wolt?" has an answer that no one else can use."""
    said = f" {fold(question)} "
    return any(f" {fold(name)} " in said for name in names_of(company))


@dataclass(frozen=True)
class EarlierAnswer:
    """What the person told another employer who asked the same."""

    question: str
    body: str
    company: str
    at: datetime


async def earlier_answers(
    session: AsyncSession, application: Application, questions: Sequence[str]
) -> dict[str, EarlierAnswer]:
    """The best answer someone gave before to each question, if they gave one."""
    if not questions:
        return {}
    rows = await session.execute(
        select(ApplicationText, Job.company_name)
        .join(Application, Application.id == ApplicationText.application_id)
        .join(Job, Job.id == Application.job_id)
        .where(
            Application.user_id == application.user_id,
            ApplicationText.application_id != application.id,
            ApplicationText.kind == "answer",
            ApplicationText.approved_at.is_not(None),
        )
        .order_by(ApplicationText.approved_at.desc())
        .limit(200)
    )
    given = [
        EarlierAnswer(text.question or "", text.body, company, text.approved_at or text.updated_at)
        for text, company in rows
        if only_they_know(text.question or "") or not names_company(text.question or "", company)
    ]
    found: dict[str, EarlierAnswer] = {}
    for question in questions:
        # The newest one comes first, so that's the one when two are equally close.
        best = max(given, key=lambda each: alike(question, each.question), default=None)
        if best and alike(question, best.question) >= ALIKE:
            found[question] = best
    return found


def from_json(lines: dict[str, list[dict[str, Any]]]) -> RestsOn:
    return RestsOn(*(tuple(Line(**line) for line in lines[side]) for side in _SIDES))


def as_json(basis: RestsOn) -> dict[str, list[dict[str, Any]]]:
    return {side: [asdict(line) for line in getattr(basis, side)] for side in _SIDES}


# Writing


async def begin_letter(
    session: AsyncSession,
    application: Application,
    *,
    own_words: str | None = None,
    short: bool = False,
    tone: VoiceName | None = None,
    opens: Opening = "them",
    counts_as: Action = "write_letter",
) -> uuid.UUID:
    """Get a letter ready to be written. One that's there stays until the new one is done.
    Without a `tone` it gets the one the person usually wants. `application` has to be locked.
    Commits."""
    await _end_quiet_ones(session, application)
    letter = await letter_of(session, application) or _new_text(application, "letter")
    return await _begin(
        session, application, letter, own_words=own_words, short=short, tone=tone, opens=opens,
        counts_as=counts_as,
    )  # fmt: skip


async def begin_answer(
    session: AsyncSession,
    application: Application,
    text: ApplicationText,
    own_words: str | None,
    tone: VoiceName | None = None,
) -> uuid.UUID:
    """The same for the answer to a question that's there."""
    return await _begin(
        session, application, text, own_words=own_words, tone=tone, counts_as="write_answer"
    )


async def _begin(
    session: AsyncSession,
    application: Application,
    text: ApplicationText,
    *,
    own_words: str | None,
    short: bool = False,
    tone: VoiceName | None = None,
    opens: Opening | None = None,
    counts_as: Action,
) -> uuid.UUID:
    sides = await read_both_sides(session, application)
    if not sides.grounds.entries:
        raise EmptyProfile
    if text.status == "writing":
        raise StillWriting
    if not await use_one(session, application.user_id, counts_as):
        raise LimitReached(counts_as)
    if text.body:
        text.previous = _version(text) | {"before": text.previous}
    text.own_words, text.short = own_words, short
    text.tone, text.opens = sides.voice(tone).name, opens
    text.status, text.steps = "writing", []
    text.problem = text.retry_at = text.asks = None
    session.add(text)
    text_id = text.id
    await session.flush()
    await board.see_if_started(session, application)
    await session.commit()
    return text_id


def _new_text(application: Application, kind: Literal["letter", "answer"]) -> ApplicationText:
    return ApplicationText(
        id=uuid.uuid4(), application_id=application.id, kind=kind, status="draft",
        body="", vouched=[], kept=[], rests_on={}, steps=[],
    )  # fmt: skip


# Writes a text for an application, and tells after every step.
type Write = Callable[[AsyncSession, Application, ApplicationText, TellSteps], Awaitable[Written]]


def write(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    text_id: uuid.UUID,
    *,
    seconds: float = MAX_SECONDS,
    then: Opening | None = None,
) -> Live:
    """Has it written, in about so many seconds at most. `then` is for a second draft, see
    `written_by`."""
    over = time.monotonic() + MAX_SECONDS_FOR_TWO

    async def ask_a_model(
        session: AsyncSession, application: Application, text: ApplicationText, tell: TellSteps
    ) -> Written:
        user_id = application.user_id
        sides = await read_both_sides(session, application)
        writer = Writer(
            session, settings, sides.grounds.with_own_words(text.own_words), user_id=user_id,
            tell=tell, voice=voice_of(text, sides), seconds=min(seconds, over - time.monotonic()),
            routes=await routes_for(session, settings, user_id, "writing"),
        )  # fmt: skip
        if text.question:
            return await writer.answer(text.question, max_chars=text.max_chars)
        opens: Opening = text.opens or "them"  # type: ignore[assignment]
        return await writer.letter(sides.profile.full_name, short=text.short, opens=opens)

    return written_by(ask_a_model, sessions, text_id, then=then)


def written_by(
    writes: Write,
    sessions: async_sessionmaker[AsyncSession],
    text_id: uuid.UUID,
    *,
    then: Opening | None = None,
    counts_as: Action = "write_letter",
) -> Live:
    """The same for whoever else can write one. With `then`, another one follows that begins with
    that, and the first is the version before it. When nothing comes of the second, the first
    stays."""

    async def work(tell: Tell) -> None:
        there = await _write(writes, sessions, text_id, tell)
        if there and then and (first := await _begin_another(sessions, text_id, then, counts_as)):
            await _write(writes, sessions, text_id, tell, after=first)

    return Live(text_id, work)


async def _begin_another(
    sessions: async_sessionmaker[AsyncSession],
    text_id: uuid.UUID,
    opens: Opening,
    counts_as: Action,
) -> Step | None:
    """A second draft next to the one that's there. Returns what to say about the first, or None
    when it's the last one for today or no longer the draft we wrote."""
    async with sessions() as session:
        text = await session.get(ApplicationText, text_id)
        if text is None or text.status != "draft" or not text.body:
            return None
        there = await session.get_one(Application, text.application_id)
        try:
            application = await board.find(session, there.user_id, there.id, to_change=True)
            tone: VoiceName | None = text.tone  # type: ignore[assignment]
            begins = _HOW_IT_BEGINS[text.opens or "them"]
            await begin_letter(
                session, application, own_words=text.own_words, short=text.short, tone=tone,
                opens=opens, counts_as=counts_as,
            )  # fmt: skip
        except (LimitReached, StillWriting, board.NoSuchApplication):
            return None
    return Step("draft", "The first of two is ready", "done", f"It begins with {begins}.")


_HOW_IT_BEGINS: dict[str, str] = {
    "them": "what they do",
    "work": "your closest work",
    "reason": "why you want this job",
}


def other_opening(own_words: str | None) -> Opening:
    """How the second of two drafts begins. Why they want the job only they can say."""
    return "reason" if own_words else "work"


async def _write(
    writes: Write,
    sessions: async_sessionmaker[AsyncSession],
    text_id: uuid.UUID,
    tell: Tell,
    after: Step | None = None,
) -> bool:
    """Returns whether there's something new."""

    async def store(steps: Sequence[Step]) -> None:
        async with sessions() as session:
            await session.execute(
                update(ApplicationText)
                .where(ApplicationText.id == text_id)
                .values(steps=[asdict(step) for step in (*([after] if after else []), *steps)])
            )
            await session.commit()
        tell()

    written: Written | None = None
    problem: Problem = "broke_off"
    retry_at: datetime | None = None
    async with sessions() as session:
        if (text := await session.get(ApplicationText, text_id)) is None:
            return False
        application = await session.get_one(Application, text.application_id)
        user_id = application.user_id
        try:
            written = await writes(session, application, text, store)
        except NoModelAvailable as exc:
            problem = "models_busy" if exc.configured else "models_missing"
            retry_at = exc.retry_at
        except Exception:
            log.exception("Writing %s broke off", text_id)
    async with sessions() as session:
        # They may have deleted it in the meantime.
        text = await session.get(ApplicationText, text_id, with_for_update=True)
        if text is None or text.status != "writing":
            return False
        if written:
            _put_in(text, written)
        else:
            await _give_up(session, user_id, text, problem, retry_at)
        await session.commit()
    return written is not None and not written.asks


def _put_in(text: ApplicationText, written: Written) -> None:
    if written.asks:
        # A model needs to hear something from them first. What was there before stays.
        text.status = "draft"
        _go_on_with_the_one_before(text)
        text.asks = written.asks
        return
    text.body, text.made_by, text.opens = written.body, written.made_by, written.opens
    text.rests_on = {sentence: as_json(basis) for sentence, basis in written.named.items()}
    text.vouched, text.kept = [], []
    text.status, text.approved_at = "draft", None
    if text.previous:
        text.previous = {name: text.previous.get(name) for name in (*_VERSION, "approved_at")}


async def _give_up(
    session: AsyncSession,
    user_id: uuid.UUID,
    text: ApplicationText,
    problem: Problem,
    retry_at: datetime | None = None,
) -> None:
    """Nothing came of it. If there was one before, that's the text again."""
    text.status = "failed"
    _go_on_with_the_one_before(text)
    text.problem, text.retry_at = problem, retry_at
    await give_back(session, user_id, _WRITES[text.kind])


def _go_on_with_the_one_before(text: ApplicationText) -> None:
    if text.body and text.previous:
        before = text.previous["before"]
        _restore(text, text.previous)
        text.previous = before


async def letter_of(session: AsyncSession, application: Application) -> ApplicationText | None:
    return await session.scalar(
        select(ApplicationText).where(
            ApplicationText.application_id == application.id, ApplicationText.kind == "letter"
        )
    )


async def _end_quiet_ones(session: AsyncSession, application: Application) -> None:
    """Give up on texts that nobody is writing any more."""
    quiet = await session.scalars(
        select(ApplicationText)
        .where(
            ApplicationText.application_id == application.id,
            ApplicationText.status == "writing",
            ApplicationText.updated_at < datetime.now(UTC) - QUIET,
        )
        .with_for_update(skip_locked=True)
    )
    for text in quiet.all():
        await _give_up(session, application.user_id, text, "broke_off")


def _version(text: ApplicationText) -> dict[str, Any]:
    version = {name: getattr(text, name) for name in _VERSION}
    return version | {"approved_at": text.approved_at and text.approved_at.isoformat()}


def _restore(text: ApplicationText, version: dict[str, Any]) -> None:
    # Those from before there were tones have none.
    for name in _VERSION:
        setattr(text, name, version.get(name))
    approved = version["approved_at"]
    text.status = "approved" if approved else "draft"
    text.approved_at = datetime.fromisoformat(approved) if approved else None
    text.problem = text.retry_at = text.asks = None


# What the person does with it. Each of these leaves the commit to the caller.


async def save_own(session: AsyncSession, application: Application, body: str) -> ApplicationText:
    """A letter the person wrote themselves, to have it checked."""
    letter = await letter_of(session, application)
    if letter and letter.status == "writing":
        raise StillWriting
    if letter is None:
        letter = _new_text(application, "letter")
        session.add(letter)
    elif letter.body and letter.body != _tidy(body):
        letter.previous, letter.approved_at = _version(letter), None
    letter.steps, letter.made_by, letter.tone, letter.opens = [], None, None, None
    change(letter, body)
    await session.flush()
    await board.see_if_started(session, application)
    return letter


async def add_question(
    session: AsyncSession, application: Application, question: str, max_chars: int | None
) -> ApplicationText:
    """A question from the form, to be answered. Asking the same again changes how long the
    answer can be. `application` has to be locked."""
    there = (
        await session.scalars(
            select(ApplicationText).where(
                ApplicationText.application_id == application.id, ApplicationText.kind == "answer"
            )
        )
    ).all()
    text = next((each for each in there if fold(each.question or "") == fold(question)), None)
    if text is None:
        if len(there) >= MAX_QUESTIONS:
            raise TooManyQuestions
        text = _new_text(application, "answer")
        text.question = question
        session.add(text)
    text.max_chars = max_chars
    await session.flush()
    await board.see_if_started(session, application)
    return text


async def save_edit(
    session: AsyncSession, application: Application, text: ApplicationText, body: str
) -> None:
    """What the person typed. When only they could know it, there's nothing left to check."""
    change(text, body)
    if text.question and only_they_know(text.question):
        await _approve(session, application, text)


def change(text: ApplicationText, body: str) -> None:
    """Save an edit. Decisions about sentences that are still there stay. One that was approved
    is kept as the version before."""
    body = _tidy(body)
    text.problem = text.retry_at = text.asks = None
    if body == text.body:
        return
    if text.approved_at:
        text.previous = _version(text)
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
    if decision == "reopen":
        text.status, text.approved_at = "draft", None


async def correct(
    session: AsyncSession,
    application: Application,
    text: ApplicationText,
    sentence: str,
    *,
    word: str,
    meant: str,
) -> None:
    """Put a typo in a sentence right. Whatever they said about the sentence still counts."""
    right = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lambda _: meant, sentence)
    if right == sentence or sentence not in text.body:
        raise NoSuchSentence

    def moved(sentences: list[str]) -> list[str]:
        return [right if each == sentence else each for each in sentences]

    vouched, kept, basis = moved(text.vouched), moved(text.kept), text.rests_on.get(sentence)
    await save_edit(session, application, text, text.body.replace(sentence, right, 1))
    text.vouched, text.kept = vouched, kept
    if basis:
        text.rests_on = text.rests_on | {right: basis}


async def approve(
    session: AsyncSession, application: Application, text: ApplicationText, sides: BothSides
) -> None:
    """The person has read it and would send it like this."""
    if look_over(text, sides).in_doubt or not text.body:
        raise InDoubt
    await _approve(session, application, text)


async def _approve(session: AsyncSession, application: Application, text: ApplicationText) -> None:
    text.problem = text.retry_at = text.asks = None
    if text.status != "approved":
        text.status, text.approved_at = "approved", datetime.now(UTC)
        await board.write_down(session, application, text.kind, text.question)


def go_back(text: ApplicationText) -> None:
    """Swap it with the version before, so that they can change their mind."""
    if not text.previous:
        raise NothingBefore
    before, now = text.previous, _version(text)
    _restore(text, before)
    text.previous = now


def before(text: ApplicationText) -> ApplicationText:
    """The version before, to look at next to this one. It isn't in the database."""
    if not text.previous:
        raise NothingBefore
    other = ApplicationText(
        id=text.id, application_id=text.application_id, kind=text.kind, question=text.question,
        max_chars=text.max_chars, updated_at=text.updated_at,
    )  # fmt: skip
    _restore(other, text.previous)
    return other


def mix(text: ApplicationText, picked: Sequence[str]) -> None:
    """One letter from the paragraphs of this version and the one before, which it replaces."""
    other = before(text)
    ours, theirs = _paragraphs(text.body), _paragraphs(other.body)
    if not picked or any(paragraph not in (*ours, *theirs) for paragraph in picked):
        raise NoSuchSentence
    if list(picked) == ours:
        return
    if list(picked) == theirs:
        go_back(text)
        return
    now, first = _version(text), text if picked[0] in ours else other
    greeting, ends = _around(first.body)
    body = [greeting, *picked, ends]
    text.rests_on = other.rests_on | text.rests_on
    text.vouched = list(dict.fromkeys([*text.vouched, *other.vouched]))
    text.kept = list(dict.fromkeys([*text.kept, *other.kept]))
    # What they said about the job can be in either.
    said = dict.fromkeys(filter(None, (text.own_words, other.own_words)))
    text.own_words = "\n".join(said) or None
    text.tone, text.opens = first.tone, first.opens
    text.approved_at = None
    change(text, "\n\n".join(filter(None, body)))
    text.previous = now


def _paragraphs(body: str) -> list[str]:
    """What stands between the greeting and the end, by paragraph."""
    found: list[str] = []
    for line in lines_of(body):
        if line.kind != "text":
            continue
        said = " ".join(line.sentences)
        if found and not line.gap:
            found[-1] += f"\n{said}"
        else:
            found.append(said)
    return found


def _around(body: str) -> tuple[str, str]:
    lines = lines_of(body)
    greeting = next((line.sentences[0] for line in lines if line.kind == "greeting"), "")
    return greeting, "\n".join(line.sentences[0] for line in lines if line.kind == "closing")


async def say_again(
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    text_id: uuid.UUID,
    sentence: str,
    wish: str | None,
) -> None:
    """Have a model write one sentence again. Commits, because it can take a while."""
    text, application = await find(session, user_id, text_id)
    sides = await read_both_sides(session, application)
    found = look_over(text, sides)
    if not any(each.text == sentence for each in found.sentences):
        raise NoSuchSentence
    if not await use_one(session, user_id, "write_sentence"):
        raise LimitReached("write_sentence")
    grounds = sides.grounds.with_own_words(text.own_words)
    routes = await routes_for(session, settings, user_id, "writing")
    writer = Writer(
        session, settings, grounds, user_id=user_id, voice=voice_of(text, sides), routes=routes
    )
    try:
        new = await writer.again(found, sentence, wish, question=text.question)
    except NoModelAvailable:
        await give_back(session, user_id, "write_sentence")
        await session.commit()
        raise
    await session.commit()
    if new is None:
        raise NothingBetter
    text, _ = await find(session, user_id, text_id, to_change=True)
    if sentence not in text.body:
        raise NoSuchSentence
    change(text, text.body.replace(sentence, " ".join(new.sentences), 1))
    text.rests_on = text.rests_on | {each: as_json(basis) for each, basis in new.named.items()}
    text.vouched = list(dict.fromkeys([*text.vouched, *new.vouched]))
    await session.commit()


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
