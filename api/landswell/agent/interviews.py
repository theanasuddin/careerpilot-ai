"""Interviews in a run. One that the person writes about goes on their board after a yes, and
when they want to get ready for one, the agent puts the likely questions together.

Rules read what the person wrote, the way they read an invitation that's pasted on the
application's page. The agent says which application it's about, and which day it understood.
"""

import asyncio
import re
import time
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from datetime import time as Clock
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.agent.desk import Desk
from landswell.agent.jobs import read_jobs
from landswell.agent.papers import NO_SUCH_JOB, on_their_board
from landswell.agent.stages import KINDS, day_label, interview_in_words, when_label
from landswell.db.models import Application, Interview, InterviewQuestion, Profile
from landswell.interviews import planned, store
from landswell.interviews.day import points_of
from landswell.interviews.invitation import Invitation, Moment, read_invitation, time_in
from landswell.interviews.planned import Details, clock, is_a_link, is_one, place_label
from landswell.interviews.store import Preparation
from landswell.interviews.topics import Topic
from landswell.jobs.search import JobRow
from landswell.letters.store import LimitReached
from landswell.sources.text import fold

_DETAILS = TypeAdapter(Details)
_GETS_READY = re.compile(
    r"\binterview|\bprepar|\bpracti[cs]|\bready\b|\bhaastattel|\bintervju|\bvorstellungsg",
    re.IGNORECASE,
)
_MOST_AHEAD = 5


def about_interviews(desk: Desk) -> bool:
    """Whether there's one ahead, or any talk of one."""
    at_it = desk.ahead or desk.board.get("interview")
    return bool(at_it) or any(map(_GETS_READY.search, desk.they_wrote))


def is_news(desk: Desk) -> bool:
    """Whether they write of a day that has no interview on their board yet."""
    known = {interview.held_on for interview in desk.ahead.values()}
    said = (read_invitation(text, desk.now).moments for text in desk.lately)
    return any(moment.on not in known for moments in said for moment in moments)


def next_ones(desk: Desk) -> str:
    """What the agent is told about their interviews."""
    ahead = [
        f"#{job_id} {desk.seen[job_id]}: {interview_in_words(interview, desk.today)}"
        for job_id, interview in zip(desk.invited_to, desk.ahead.values(), strict=True)
    ]
    return "\n".join(
        [
            "Their next interviews",
            *(ahead[:_MOST_AHEAD] or ["None with a day on their board."]),
            "When they want to get ready for one, call prepare_interview before anything else. "
            "When they tell you about a new one, call update_application first, with what it is "
            "and the time in next_step, such as Technical interview at 13:00, and the day in "
            "next_on.",
        ]
    )


# Putting one on the board

# When nobody says what kind of talk it is.
_NAMELESS = "Interview"
_MOVED = re.compile(
    r"\b(?:mov(?:ed|e|ing)|re-?schedul\w+|postpon\w+|push(?:ed)?|chang(?:ed|e)|instead|"
    r"(?:another|new|different) (?:day|time|date|slot))\b",
    re.IGNORECASE,
)
_SAME_TIME = re.compile(r"\b(?:the|at the) same (?:time|hour)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Invited:
    """What an update says about an interview."""

    # None when that's what the board says already, or while there's a time to choose.
    details: Details | None = None
    # The one on their board that it's about, when it moves or they know more about it now.
    known: Interview | None = None
    # What they do next when there are several times on offer: choose one.
    choice: str | None = None
    # Whether the agent's next step is the interview itself.
    is_the_step: bool = False

    def as_json(self) -> dict[str, Any]:
        """For the proposal, until they've said yes."""
        assert self.details is not None
        return {
            "id": str(self.known.id) if self.known else None,
            "details": _DETAILS.dump_python(self.details, mode="json"),
        }


async def invited(
    session: AsyncSession,
    desk: Desk,
    job_id: int,
    application: Application | None,
    *,
    stage: str | None,
    step: str,
    on: date | None,
    alone: bool,
) -> Invited | str | None:
    """The interview that an update is about. None when it isn't about one, and a text when the
    agent has to look again. `alone` when nothing else changes with it, so that what the person
    wrote is about this one."""
    if stage != "interview" and not is_one(step):
        return None
    texts = _read(desk, await session.get(Profile, desk.user_id)) if alone else []
    is_the_step = is_one(step) or _names_one(step, on, texts)
    moment = _when(desk, job_id, texts, step, on, is_the_step=is_the_step)
    if isinstance(moment, str):
        return moment
    if isinstance(moment, tuple):
        # What else they mean to do comes first.
        said = _to_choose(moment, desk.today)
        return Invited(choice=said, is_the_step=is_the_step) if is_the_step or not step else None
    if moment is None:
        return None
    details = _put_together(moment, texts, step if is_the_step else "", desk)
    there = await planned.all_of(session, application.id) if application else []
    ahead = [each for each in there if not planned.is_over(each, desk.now)]
    if known := _the_same_one(ahead, details, desk.lately if alone else [step]):
        details = _with_what_was_known(known, details, desk.lately)
        if details == details_of(known):
            return Invited(is_the_step=is_the_step)
    elif len(there) >= planned.MOST:
        return f"There's room for {planned.MOST} interviews. They can delete one on its page."
    return Invited(details, known, is_the_step=is_the_step)


@dataclass(frozen=True)
class _Text:
    """Something the person typed, read as an invitation."""

    said: Invitation
    # A time without a day: "No, it's at 14:00."
    at: Clock | None
    # Whether it belongs to the question before this one.
    earlier: bool


def _read(desk: Desk, profile: Profile | None) -> list[_Text]:
    """What they wrote, the latest first."""
    me = profile and profile.full_name
    return [
        _Text(read_invitation(text, desk.now, me=me), time_in(text), number > desk.comments)
        for number, text in enumerate(desk.lately)
    ]


def _names_one(step: str, on: date | None, texts: Sequence[_Text]) -> bool:
    """ "Coding test at 9:00", on the day and at the time that they've been given."""
    at = time_in(step)
    moments = (each for text in texts for each in text.said.moments)
    return at is not None and any((each.on, each.at) == (on, at) for each in moments)


def _when(
    desk: Desk,
    job_id: int,
    texts: Sequence[_Text],
    step: str,
    on: date | None,
    *,
    is_the_step: bool,
) -> Moment | tuple[Moment, ...] | str | None:
    """The day and the time. All of them when there are several to choose from, and a text when
    the agent and the person don't say the same."""
    offered = next((text.said.moments for text in texts if text.said.moments), ())
    now = next((text.said.moments for text in texts if text.said.moments and not text.earlier), ())
    if not is_the_step or on is None:
        # A day on its own may be the one they called, and not the one they want to talk.
        timed = tuple(each for each in now if each.at)
        return timed[0] if len(timed) == 1 else timed or None
    at = time_in(step)
    chosen = tuple(each for each in offered if each.on == on)
    if len(chosen) > 1 and at:
        chosen = tuple(each for each in chosen if each.at == at) or chosen
    if len(chosen) > 1:
        return chosen
    if not chosen and now and (job_id, on) not in desk.doubted:
        desk.doubted.add((job_id, on))
        days = " and ".join(dict.fromkeys(_day(each.on, desk.today) for each in now))
        return (
            f"You put it on {_day(on, desk.today)}, and what they wrote says {days}. Look again, "
            "and call this once more with the day that's right."
        )
    moment = chosen[0] if chosen else Moment(on)
    # What they said along with a no puts right what they wrote first.
    later = next((text.at for text in texts[: desk.comments] if text.at), None)
    if moment.at is None or (desk.comments and (at or later)):
        moment = replace(moment, at=at or later or moment.at)
    return moment


def _to_choose(moments: Sequence[Moment], today: date) -> str:
    """ "Choose a time: Thu 7 January at 13:00 or Fri 8 January at 10:00" """
    said = [_day(each.on, today) + (f" at {clock(each.at)}" if each.at else "") for each in moments]
    return f"Choose a time: {', '.join(said[:-1])} or {said[-1]}"


def _day(day: date, today: date) -> str:
    return f"{day:%a} {day_label(day, today)}"


def _put_together(moment: Moment, texts: Sequence[_Text], step: str, desk: Desk) -> Details:
    """The latest text that says something about it counts, for each part of it. The agent knows
    best what to call it."""
    # The question before this one may have been about another job.
    there = any(moment.on == each.on for text in texts for each in text.said.moments)
    said = [text.said for text in texts if there or not text.earlier]
    mine = read_invitation(step, desk.now)
    said.insert(desk.comments or len(said), mine)
    way = next((each for each in said if each.kind), None) or Invitation(
        place=next((each.place for each in said if each.place), None)
    )
    names = [mine.name, *(each.name for each in said), _called(step)]
    return Details(
        name=next(filter(None, names), _NAMELESS),
        held_on=moment.on,
        starts_at=moment.at,
        minutes=moment.minutes,
        kind=way.kind,
        place=way.place,
        people=next((each.people for each in said if each.people), ()),
        notes=next((each.notes for each in said if each.notes), None),
    )


# Where the name of a talk ends: "Coding test at 9:00", "Interview with Petra".
_AFTER_NAME = re.compile(r"\s+(?:at|on|with|from|via|in|by|about|for|klo)\b|\s*[,:;(\u2013\u2014]")
_MOST_WORDS = 4


def _called(step: str) -> str | None:
    name = _AFTER_NAME.split(step, maxsplit=1)[0].strip(" .")
    if not name or len(name.split()) > _MOST_WORDS:
        return None
    return name[0].upper() + name[1:]


def _the_same_one(
    ahead: Sequence[Interview], details: Details, texts: Iterable[str]
) -> Interview | None:
    for each in ahead:
        times = {each.starts_at, details.starts_at} - {None}
        if each.held_on == details.held_on and len(times) < 2:
            return each
    if ahead and any(map(_MOVED.search, texts)):
        called = (each for each in ahead if each.name == details.name)
        return next(called, ahead[0])
    return None


def _with_what_was_known(known: Interview, new: Details, texts: Iterable[str]) -> Details:
    old = details_of(known)
    moved = new.held_on != old.held_on
    same_time = not moved or any(map(_SAME_TIME.search, texts))
    return Details(
        name=old.name if new.name == _NAMELESS else new.name,
        held_on=new.held_on,
        starts_at=new.starts_at or (old.starts_at if same_time else None),
        minutes=new.minutes or old.minutes,
        kind=new.kind or old.kind,
        place=new.place or (old.place if new.kind in (None, old.kind) else None),
        people=new.people or old.people,
        notes=new.notes or old.notes,
    )


def details_of(interview: Interview) -> Details:
    return Details(
        name=interview.name,
        held_on=interview.held_on,
        starts_at=interview.starts_at,
        minutes=interview.minutes,
        kind=interview.kind,  # type: ignore[arg-type]
        place=interview.place,
        people=tuple(interview.people),
        notes=interview.notes,
    )


def in_words(found: Invited, today: date) -> str:
    """ "Technical interview, on Tue 5 January 2027 at 13:00, on Microsoft Teams, with Petra
    Salo", for the person to say yes to."""
    details, known = found.details, found.known
    assert details is not None
    when = when_label(details.held_on, today)
    if details.kind in planned.DUE:
        when = when.replace(", ", ", due ", 1)
    if known and (known.held_on, known.starts_at) != (details.held_on, details.starts_at):
        when = when.replace(", ", ", now ", 1)
    if details.starts_at:
        when += f" at {clock(details.starts_at)}"
    names = [person.partition(",")[0] for person in details.people]
    who = f"with {', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else ""
    return ", ".join(
        filter(
            None,
            [
                f"{details.name}{when}",
                _where(details),
                who or (f"with {names[0]}" if names else ""),
            ],
        )
    )


def _where(details: Details) -> str:
    place = place_label(details.place) if details.place else ""
    if place and (details.kind == "video" or is_a_link(details.place)):
        return f"on {place}"
    if place and details.kind in ("on_site", None):
        return f"at {place}"
    return KINDS[details.kind] if details.kind else ""


async def put_on_board(
    session: AsyncSession, application: Application, kept: dict[str, Any], today: date
) -> None:
    """After their yes. `application` is locked, and the caller commits."""
    details = _DETAILS.validate_python(kept["details"])
    there = {str(each.id): each for each in await planned.all_of(session, application.id)}
    if known := there.get(kept["id"] or ""):
        await planned.change(session, known, details)
    else:
        await planned.add(session, application, details, today=today, by_agent=True)
    await store.get_ready_soon(session, application)


# Getting them ready

KIND = "prepare_interview"
# What a model may see. What people wrote themselves stays with them, and what they want to earn
# is asked in no chat.
_TO_TELL: frozenset[Topic] = frozenset(("opening", "motive", "work", "skill", "story", "gap"))
MOST_QUESTIONS, MOST_TO_ASK = 8, 3
# How long to wait while somebody else puts the same questions together.
_PATIENCE = 30.0
_NO_INTERVIEW = (
    "There's no interview on their board. Ask them which job it's for. If they've told you when "
    "it is, call update_application first."
)
_HOW_TO_ANSWER = (
    "(Answer in four to six whole sentences, the way you'd say it to a friend: when it is, the "
    "two questions to practise first, word for word, each with the piece of their own work that "
    "answers it, and what the ad wants that isn't on their profile, with an honest way to talk "
    "about that. No labels such as “Practise first:”, no quotes from the ad, and nothing about "
    "work or studies that aren't on their profile. Don't list the other questions: they're on the "
    "interview's page, where they can practise them too. No line for the job.)"
)


async def get_ready(desk: Desk, why: str, job_id: int | None, *, again: bool) -> str:
    """Have the questions for an interview put together, unless they're there. Returns what the
    agent hears."""
    desk.tried.add(KIND)
    async with desk.sessions() as session:
        job_id = job_id or await _which_one(session, desk)
        if job_id is None:
            return _NO_INTERVIEW
        rows = await read_jobs(session, desk.viewer, [job_id])
        if not rows:
            return NO_SUCH_JOB
        desk.saw(rows)
        application = await on_their_board(session, desk, job_id)
        there = await store.read(session, application)
        await session.commit()
    company = desk.seen[job_id].company
    doing, done = f"Preparing your interview at {company}", f"Prepared your interview at {company}"
    if known := there.status == "ready" and not again:
        doing = f"Reading your preparation for {company}"
        done = f"Read your preparation for {company}"
    async with desk.steps.working(KIND, doing, done, why) as step:
        step.jobs = [job_id]
        if not known:
            began = time.monotonic()
            await _put_questions(desk, application.id)
            desk.deadline.leave_out(time.monotonic() - began)
        async with desk.sessions() as session:
            [row] = await read_jobs(session, desk.viewer, [job_id])
            desk.saw([row])
            assert row.application is not None
            found = await store.read(session, row.application)
        if found.status != "ready":
            step.status = "failed"
            step.found = (
                "Somebody is putting the questions together already. Try again in a minute."
            )
            return f"Nothing is there yet. This is what they see: {step.found}"
        step.found = _how_many(found)
        return f"{desk.tells(_in_short(desk, row, found))}\n\n{_HOW_TO_ANSWER}"


async def _which_one(session: AsyncSession, desk: Desk) -> int | None:
    """The job whose interview they write about. When they don't say, it's the next one on their
    board, or the only application that's at the interviews."""
    await desk.look_ahead(session)
    at_it = select(Application.job_id).where(
        Application.user_id == desk.user_id,
        Application.stage == "interview",
        Application.job_id.not_in(desk.invited_to),
    )
    without_a_day = (await session.scalars(at_it)).all()
    others = desk.saw(await read_jobs(session, desk.viewer, without_a_day))
    if spoken_of := _spoken_of(desk, others):
        return spoken_of
    if desk.invited_to:
        return desk.invited_to[0]
    return others[0] if len(others) == 1 else None


# "My next interview" isn't the one for a Next.js developer.
_MY_NEXT = re.compile(r"\bnext (?=\w)", re.IGNORECASE)


def _spoken_of(desk: Desk, others: Sequence[int]) -> int | None:
    """The one whose job they name, or the one on the day that they give."""
    for text in desk.lately:
        named = desk.meant(_MY_NEXT.sub("", text), [*desk.invited_to, *others])
        days = {moment.on for moment in read_invitation(text, desk.now).moments}
        then = [
            job_id
            for job_id, interview in zip(desk.invited_to, desk.ahead.values(), strict=True)
            if interview.held_on in days
        ]
        if meant := [job_id for job_id in named if job_id in then] or named or then:
            said = {*fold(text).split()}
            # "The backend engineer one", next to a backend developer.
            return max(
                meant, key=lambda job_id: len(said & {*fold(desk.seen[job_id].title).split()})
            )
    return None


async def _put_questions(desk: Desk, application_id: uuid.UUID) -> None:
    """The way the interview's page does it, model included as long as they have a share left
    and there's time."""
    waited = 0.0
    with_model = desk.deadline.left > store.SECONDS * 2
    while True:
        async with desk.sessions() as session:
            application = await session.get_one(Application, application_id, with_for_update=True)
            try:
                await store.prepare_for(session, desk.settings, application, with_model=with_model)
            except LimitReached:
                await session.rollback()
                with_model = False
                continue
            except store.StillPreparing:
                await session.rollback()
                # The scheduler may have begun, because they've only just put it on the board.
                if waited >= _PATIENCE:
                    return
            else:
                return
        await asyncio.sleep(1)
        waited += 1


def _how_many(found: Preparation) -> str:
    """ "14 likely questions and 6 to ask them. 2 are ready." """
    questions = len(found.questions)
    said = f"{questions} likely question{'' if questions == 1 else 's'}"
    if found.for_them:
        said += f" and {len(found.for_them)} to ask them"
    ready = sum(row.ready for row in found.questions)
    practised = sum(bool(found.tries.get(row.id)) for row in found.questions)
    more = [f"{ready} ready" if ready else "", f"{practised} practised" if practised else ""]
    return ", ".join(filter(None, [said, *more]))


def _in_short(desk: Desk, row: JobRow, found: Preparation) -> str:
    """What the agent hears of it: the questions that come first, and what they have for each."""
    job, application = row.job, row.application
    interview = desk.ahead.get(application.id) if application else None
    when = interview_in_words(interview, desk.today) if interview else "no day on the board yet"
    lines = [f"#{job.id} {desk.seen[job.id]}: {when}.", f"{_how_many(found)}."]
    likely = [each for each in found.questions if each.topic in _TO_TELL][:MOST_QUESTIONS]
    lines += ["Likely questions, and what on their profile answers each:"]
    lines += [f"- {each.question} {_answered_by(found, each)}" for each in likely]
    if found.prep and found.prep.points is None and (points := points_of(found)):
        lines += ["What to get across:", *(f"- {point.text}" for point in points)]
    if gap := found.sides.grounds.gap:
        lines.append(f"The ad wants {' or '.join(gap.names)}, and it isn't there. {gap.said}")
    if ask := [each.question for each in found.for_them if each.chosen and each.why][:MOST_TO_ASK]:
        lines.append(f"What they could ask: {' '.join(ask)}")
    return "\n".join(lines)


def _answered_by(found: Preparation, question: InterviewQuestion) -> str:
    points = [each for each in found.outline(question) if each.kind in ("profile", "say")]
    if not points:
        return "(only they know an example)"
    first = points[0]
    return f"({first.text.rstrip('.')}{f', {first.where}' if first.where else ''})"
