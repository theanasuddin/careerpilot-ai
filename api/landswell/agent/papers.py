"""Letters and CV changes that the agent has made during a run.

They're made the same way as on the application's page, with the same checks and the same
limits, and that's where the person finds them. Here is how it goes, told on the step, and
what the agent hears about it.
"""

import time
import uuid
from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.agent.deadline import ROOM_TO_ANSWER
from landswell.agent.desk import Desk
from landswell.agent.jobs import read_jobs
from landswell.agent.steps import Step
from landswell.applications import board
from landswell.attachments.asked import Wanted
from landswell.attachments.pack import pack_for
from landswell.core.live import Live
from landswell.cv import store as cvs
from landswell.cv.changes import Change, ChangeKind
from landswell.cv.rules import either, listing
from landswell.db.models import Application, ApplicationCv, ApplicationText
from landswell.jobs.search import JobRow
from landswell.letters import store as letters
from landswell.letters.sources import read_both_sides
from landswell.llm.plain import tidy_line
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.voice.voice import VoiceName

# With less time than this there'd be a draft, but nobody would have checked it.
LEAST_SECONDS = 60.0
NO_SUCH_JOB = "There's no open job with this id. Use ids from search_jobs or list_applications."
NO_TIME = (
    "There's no time left for that in this run. Tell them to ask you again, or to use the button "
    "on the application's page."
)
# What the person reads when nothing could be written.
_NOT_NOW: dict[type[Exception], str] = {
    letters.EmptyProfile: "Your profile has no work or projects to write about yet.",
    letters.LimitReached: "You've had today's share of these. There are new ones tomorrow.",
    letters.StillWriting: "One is being written right now, on the application's page.",
}


async def draft_letter(
    desk: Desk,
    why: str,
    job_id: int,
    *,
    their_words: str | None,
    short: bool,
    again: bool,
    tone: VoiceName | None = None,
) -> str:
    """Have a letter written, unless there is one. Returns what the agent hears."""
    desk.tried.add(kind := "draft_cover_letter")
    async with desk.sessions() as session:
        if (row := await _job(session, desk, job_id)) is None:
            return NO_SUCH_JOB
        there = row.application and await letters.letter_of(session, row.application)
    job = desk.seen[job_id]
    if there and there.body and not again:
        reading, read = f"Reading your letter for {job}", f"Read your letter for {job}"
        async with desk.steps.working(kind, reading, read, why) as step:
            step.jobs = [job_id]
            said = await _about_letter(desk, row, there.id)
            step.found = "You've approved it." if there.approved_at else "It's still a draft."
            return desk.tells(
                f"They have a letter for this job already. Only write another with again=true if "
                f"that's what they asked for.\n{said}"
            )
    if (seconds := _time_for_it(desk)) is None:
        return NO_TIME
    writing, wrote = f"Drafting a letter for {job}", f"Drafted a letter for {job}"
    async with desk.steps.working(kind, writing, wrote, why) as step:
        step.jobs = [job_id]
        own_words = desk.quoted(their_words or "")
        try:
            async with desk.sessions() as session:
                application = await on_their_board(session, desk, job_id)
                text_id = await letters.begin_letter(
                    session, application, own_words=own_words or None, short=short, tone=tone
                )
        except tuple(_NOT_NOW) as exc:
            return _gave_up(step, _NOT_NOW[type(exc)])
        seconds = min(seconds, letters.MAX_SECONDS)
        live = letters.write(desk.sessions, desk.settings, text_id, seconds=seconds)
        steps = select(ApplicationText.steps).where(ApplicationText.id == text_id)
        await _watch(desk, step, live, steps)
        async with desk.sessions() as session:
            text, _ = await letters.find(session, desk.user_id, text_id)
        if text.problem:
            return _gave_up(step)
        said = await _about_letter(desk, row, text_id)
        if their_words and not own_words:
            said += "\ntheir_words weren't theirs, so they aren't in it."
        return desk.tells(f"The draft is on the application's page.\n{said}")


async def tailor_cv(desk: Desk, why: str, job_id: int, *, again: bool) -> str:
    """Have the CV looked at for one job, unless that was done. Returns what the agent hears."""
    desk.tried.add(kind := "suggest_cv_changes")
    async with desk.sessions() as session:
        if (row := await _job(session, desk, job_id)) is None:
            return NO_SUCH_JOB
        there = await cvs.look(session, row.application) if row.application else None
        along = await _goes_along(session, row.application) if row.application else []
    job = desk.seen[job_id]
    if there and there.changes and not again:
        reading, read = f"Reading your CV for {job}", f"Read your CV for {job}"
        async with desk.steps.working(kind, reading, read, why) as step:
            step.jobs = [job_id]
            step.found = _how_many(there)
            return desk.tells(
                f"They have suggestions for this job already. Only look again with again=true if "
                f"that's what they asked for.\n{_about_cv(there, along)}"
            )
    if (seconds := _time_for_it(desk)) is None:
        return NO_TIME
    looking, looked = f"Reading your CV next to the ad for {job}", f"Went through your CV for {job}"
    async with desk.steps.working(kind, looking, looked, why) as step:
        step.jobs = [job_id]
        try:
            async with desk.sessions() as session:
                application = await on_their_board(session, desk, job_id)
                await cvs.begin(session, application)
        except tuple(_NOT_NOW) as exc:
            return _gave_up(step, _NOT_NOW[type(exc)])
        seconds = min(seconds, cvs.MAX_SECONDS)
        live = cvs.write(desk.sessions, desk.settings, application.id, seconds=seconds)
        steps = select(ApplicationCv.steps).where(ApplicationCv.application_id == application.id)
        await _watch(desk, step, live, steps)
        async with desk.sessions() as session:
            look = await cvs.look(session, application)
            along = await _goes_along(session, application)
        if not look.changes and look.row and look.row.problem:
            return _gave_up(step)
        step.found = "\n".join(filter(None, [step.found, _how_many(look)]))
        return desk.tells(f"They're on the application's CV page.\n{_about_cv(look, along)}")


async def _job(session: AsyncSession, desk: Desk, job_id: int) -> JobRow | None:
    rows = await read_jobs(session, desk.viewer, [job_id])
    desk.saw(rows)
    return rows[0] if rows else None


async def on_their_board(session: AsyncSession, desk: Desk, job_id: int) -> Application:
    """The application, locked. A job that isn't on the board comes to it: that's where the
    person finds what was written, and it's easy to take off again."""
    kept = await board.keep(session, desk.user_id, job_id, by_agent=True, run_id=desk.run_id)
    return await board.find(session, desk.user_id, kept.id, to_change=True)


def _time_for_it(desk: Desk) -> float | None:
    seconds = desk.deadline.at_most - ROOM_TO_ANSWER
    return seconds if seconds >= LEAST_SECONDS else None


def _gave_up(step: Step, said: str | None = None) -> str:
    """Nothing came of it. The step says why, and the agent hears the same."""
    step.status = "failed"
    step.found = said or step.found
    return f"Nothing was written. This is what they see: {step.found}"


async def _watch(desk: Desk, step: Step, live: Live, steps: Select[Any]) -> None:
    """Tell on the step how it goes, a line for each part. The time it takes isn't the run's."""
    began = time.monotonic()
    async with live:
        async for _ in live.changes():
            async with desk.sessions() as session:
                parts: Sequence[Mapping[str, Any]] = await session.scalar(steps) or ()
            if (found := "\n".join(map(_in_a_line, parts)) or None) != step.found:
                step.found = found
                await desk.steps.changed(step)
    desk.deadline.leave_out(time.monotonic() - began)


def _in_a_line(part: Mapping[str, Any]) -> str:
    """ "Checked 12 sentences: 2 say more than your profile or the ad." """
    title, found = part["title"], part["found"]
    return f"{title}: {found[0].lower()}{found[1:]}" if found else title


# What the agent hears


async def _about_letter(desk: Desk, row: JobRow, text_id: uuid.UUID) -> str:
    async with desk.sessions() as session:
        text, application = await letters.find(session, desk.user_id, text_id)
        found = letters.look_over(text, await read_both_sides(session, application))
        along = await _goes_along(session, application)
    paragraphs = [
        " ".join(sentence.text for sentence in line.sentences)
        for line in found.lines
        if line.kind == "text"
    ]
    said = [f"It has {found.words} words:", *paragraphs]
    if doubted := [f"\u201c{each.text}\u201d" for each in found.sentences if each.in_doubt]:
        said.append(f"Nothing backs these up, so they have to decide: {' '.join(doubted)}")
    if row.job.language and row.job.language != "en":
        name = LANGUAGE_NAMES.get(row.job.language, "another language")  # type: ignore[call-overload]
        said.append(f"The ad is in {name}, and the letter in English.")
    return "\n".join([*said, *along])


# What an ad can want besides those two. Few do.
_BESIDES: Mapping[Wanted, str] = {
    "work_sample": "a work sample",
    "transcript": "a transcript of records",
    "diploma": "a degree certificate",
    "work_certificate": "a work certificate",
    "certificate": "certificates",
    "reference": "a reference",
}


async def _goes_along(session: AsyncSession, application: Application) -> list[str]:
    """What else the ad asks for, and whether they have it."""
    pack = await pack_for(session, application)
    missing = {each.what: each for each in pack.missing}
    said: list[str] = []
    for ask in pack.asked.documents:
        if (name := _BESIDES.get(ask.what)) is None:
            continue
        wants = f"The ad {'would also take' if ask.optional else 'also asks for'} {name}"
        gap = missing.get(ask.what)
        there = f"there's none in their documents. {gap.how}" if gap else "they have it here."
        said.append(f"{wants}, and {there}")
    if said:
        going = [part.label for part in pack.goes_out if part.paper]
        said.append(
            f"{listing(going) if going else 'Nothing else'} goes along so far. They choose that "
            "under What to send on the application's page."
        )
    return said


_KINDS: dict[ChangeKind, str] = {
    "headline": "a headline",
    "summary": "a summary",
    "line": "a line in other words",
    "skills": "skills in this order",
    "points": "this point first",
    "projects": "this project first",
    "left_out": "without this one",
    "put_on": "with this one, which isn't on their CV for other jobs",
}


def _about_cv(look: cvs.Look, along: Sequence[str] = ()) -> str:
    said = [_how_many(look), *map(_about_change, look.changes)]
    if look.gaps:
        gaps = listing([either(names) for names in look.gaps])
        said.append(f"The ad insists on {gaps}, and the profile doesn't show it.")
    return "\n".join([*said, *along])


def _how_many(look: cvs.Look) -> str:
    """ "7 suggestions: 5 to go through and 2 accepted" """
    count = len(look.changes)
    if not count:
        return "Nothing to change"
    names = {"open": "to go through", "accepted": "accepted", "skipped": "skipped"}
    parts = [f"{many} {name}" for state, name in names.items() if (many := look.count(state))]  # type: ignore[arg-type]
    return f"{count} suggestion{'' if count == 1 else 's'}: {listing(parts)}"


def _about_change(change: Change) -> str:
    new = change.after or change.before
    text = ", ".join(new[:8]) if change.kind == "skills" else new[0]
    said = f"- {_KINDS[change.kind]}: {tidy_line(text, 200)}"
    if change.doubts:
        said += f" They have to tell whether that's right: {' '.join(change.doubts)}"
    return said if change.state == "open" else f"{said} ({change.state})"
