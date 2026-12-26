"""The person's applications: what the agent can look up, and what it may change after a yes.

Changes go through applications/board.py, like the ones that people make themselves.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any

from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.agent.changes import Proposal
from landswell.agent.days import applied_when
from landswell.agent.desk import Desk
from landswell.agent.interviews import Invited, in_words, invited, put_on_board
from landswell.agent.jobs import read_jobs
from landswell.agent.stages import ENDED, STAGES, day_label, still_silent, when_label
from landswell.applications import board
from landswell.applications.board import ORDER, Outcome, Stage
from landswell.cv import store as cvs
from landswell.db.models import Application
from landswell.jobs.search import JobRow, select_jobs
from landswell.letters import store as letters
from landswell.llm.plain import links_in, tidy_line

ROWS, CHANGE_AT_ONCE = 20, 10
# How many to name that aren't in the stage that the agent asked for.
ALSO = 12
# As much as the form for a next step takes. A note can be longer there.
MAX_STEP, MAX_NOTE = 160, 600


# Looking things up


@dataclass(frozen=True)
class OnBoard:
    row: JobRow
    application: Application
    letter: letters.Standing | None
    cv: cvs.CvStanding | None


async def read_board(session: AsyncSession, desk: Desk) -> list[OnBoard]:
    """What needs the person first comes first: an interview or a step with a date, then an offer,
    then the applications that have waited longest, then the best of the rest."""
    await desk.look_ahead(session)
    rows = await session.execute(select_jobs(desk.user_id).where(Application.id.is_not(None)))
    by_letter = await letters.standings(session, desk.user_id)
    by_cv = await cvs.standings(session, desk.user_id)

    def comes_first(each: OnBoard) -> tuple[Any, ...]:
        application, fit = each.application, desk.viewer.fit(each.row)
        over = application.stage == "closed"
        coming = desk.ahead.get(application.id)
        days = (application.next_on, coming and coming.held_on)
        return (
            over,
            min([] if over else filter(None, days), default=date.max),
            -ORDER[application.stage],
            -fit.total if fit and application.stage == "saved" else 0,
            application.moved_at,
        )

    there = [
        OnBoard(row, application, by_letter.get(application.id), by_cv.get(application.id))
        for each in rows
        if (application := (row := JobRow(*each)).application)
    ]
    return sorted(there, key=comes_first)


COLUMNS = "id | title | employer | stage | what's next | letter and CV | fit"
_LETTER = {"writing": "letter being written", "draft": "letter drafted", "approved": "letter ready"}
_CV = {"writing": "CV being read", "open": "CV suggestions to go through", "ready": "CV ready"}


def board_table(desk: Desk, there: Sequence[OnBoard]) -> str:
    """As text for the model."""
    lines = [COLUMNS]
    for each in there[:ROWS]:
        job, fit = each.row.job, desk.viewer.fit(each.row)
        ahead = "; ".join(desk.whats_next(each.row)) or still_silent(each.application, desk.today)
        letter, cv = each.letter, each.cv
        papers = ", ".join(filter(None, [letter and _LETTER[letter.state], cv and _CV[cv.state]]))
        cells = [
            str(job.id), tidy_line(job.title, 60), job.company_name, desk.standing(each.row),
            ahead, papers, str(fit.total) if fit else "?",
        ]  # fmt: skip
        lines.append(" | ".join(cell.replace("|", "/") for cell in cells))
    if len(there) > ROWS:
        lines.append(f"{len(there) - ROWS} more. Ask for one stage to see those.")
    return "\n".join(lines)


def also_there(desk: Desk, others: Sequence[OnBoard]) -> str:
    """The rest of the board in a line, when the agent asked for one stage."""
    if not others:
        return ""
    said = [
        f"#{job_id} {desk.seen[job_id]} ({each.application.stage})"
        for each, job_id in zip(others, desk.saw(each.row for each in others), strict=True)
    ]
    more = f" and {len(said) - ALSO} more" if len(said) > ALSO else ""
    return f"Also on their board: {', '.join(said[:ALSO])}{more}."


async def meant_by(desk: Desk, goal: str) -> list[int]:
    """The jobs on their board that a goal names."""
    async with desk.sessions() as session:
        return desk.meant(goal, desk.saw(each.row for each in await read_board(session, desk)))


# Changing them


class Update(BaseModel):
    id: int
    stage: Stage | None = None
    outcome: Annotated[Outcome | None, Field(description="How it ended, when it's closed")] = None
    applied_on: Annotated[date | None, Field(description="The day they applied")] = None
    next_step: Annotated[
        str | None,
        Field(description="What they do next: Call Laura, or Technical interview at 13:00"),
    ] = None
    next_on: Annotated[date | None, Field(description="The day for that")] = None
    note: Annotated[str | None, Field(description="What else to remember")] = None

    @model_validator(mode="before")
    @classmethod
    def _as_models_write_it(cls, sent: Any) -> Any:
        """Models send blanks for what they leave out, and now and then a capital letter."""
        if not isinstance(sent, dict):
            return sent
        given = {name: value for name, value in sent.items() if value not in (None, "")}
        for name in ("stage", "outcome"):
            if isinstance(value := given.get(name), str):
                given[name] = value.strip().lower().replace(" ", "_")
        if "outcome" in given:
            given.setdefault("stage", "closed")
        return given


async def propose_updates(desk: Desk, updates: Iterable[Update]) -> Proposal | str:
    """The changes in plain words, or what's wrong with the call."""
    wanted = {update.id: update for update in updates}
    if len(wanted) > CHANGE_AT_ONCE:
        return f"At most {CHANGE_AT_ONCE} applications at once."
    alone = len(wanted) == 1
    updates_of: dict[int, Update] = {}
    interviews: dict[int, Invited] = {}
    jobs: list[dict[str, Any]] = []
    async with desk.sessions() as session:
        rows = {row.job.id: row for row in await read_jobs(session, desk.viewer, wanted)}
        wrong = [
            f"#{job_id} isn't a job from your tools. Look with list_applications or search_jobs."
            for job_id in wanted
            if job_id not in rows
        ]
        for job_id, row in rows.items():
            application = row.application
            update = _completed(desk, application, wanted[job_id], alone=alone)
            if problem := _problem_with(desk, application, update):
                wrong.append(f"#{job_id}: {problem}")
                continue
            found = await invited(
                session, desk, job_id, application,
                stage=update.stage, step=update.next_step or "", on=update.next_on, alone=alone,
            )  # fmt: skip
            if isinstance(found, str):
                wrong.append(f"#{job_id}: {found}")
                continue
            if found:
                update = _without_the_talk(application, update, found)
                interviews[job_id] = found
            updates_of[job_id] = update
    for job_id, update in updates_of.items():
        row, talk = rows[job_id], interviews.get(job_id)
        coming = in_words(talk, desk.today) if talk and talk.details else None
        if said := _in_words(row.application, update, coming, desk.today):
            stored = update.model_dump(mode="json", exclude_none=True)
            job = {"id": job_id, "note": said, "update": stored}
            jobs.append(job | ({"interview": talk.as_json()} if talk and coming else {}))
        else:
            stands = desk.standing(row) or "not on their board"
            wrong.append(f"#{job_id} is like that already: {stands}.")
    if wrong:
        return "\n".join(wrong)
    desk.saw(rows.values())
    ids = tuple(job["id"] for job in jobs)
    return Proposal(_title(desk, "Update", ids), {"jobs": jobs}, ids)


def _completed(
    desk: Desk, application: Application | None, update: Update, *, alone: bool
) -> Update:
    """With what goes without saying, and in plain words. `alone` when no other application
    changes with it, so the day they name belongs to this one."""
    new: dict[str, Any] = {}
    saved = application is None or application.stage == "saved"
    if saved and update.applied_on and not update.stage:
        new["stage"] = "applied"
    if update.applied_on or (saved and update.stage == "applied"):
        theirs = applied_when(desk.lately, desk.today)
        first, second = (theirs, update.applied_on) if alone else (update.applied_on, theirs)
        new["applied_on"] = first or second or desk.today
    step = update.next_step
    if update.next_on and not step:
        # A day on its own is that of the interview they've just told us about.
        step = "Interview" if update.stage == "interview" else application and application.next_step
    if step:
        new["next_step"] = tidy_line(step, MAX_STEP).rstrip(".")
    if update.note:
        new["note"] = tidy_line(update.note, MAX_NOTE)
    return update.model_copy(update=new)


def _without_the_talk(application: Application | None, update: Update, found: Invited) -> Update:
    """What's left to change once an interview has a place of its own."""
    new: dict[str, Any] = {}
    if found.choice or found.is_the_step:
        new |= {"next_step": found.choice, "next_on": None}
    if update.stage is None and (application is None or application.stage in ("saved", "applied")):
        new["stage"] = "interview"
    return update.model_copy(update=new)


def _problem_with(desk: Desk, application: Application | None, update: Update) -> str | None:
    today = desk.today
    stage = update.stage or (application.stage if application else "saved")
    if update.stage == "closed" and not update.outcome:
        return f"Say how it ended: {', '.join(ENDED)}."
    if update.outcome and update.stage != "closed":
        return "An outcome only goes with the stage closed."
    if update.applied_on and update.applied_on > today:
        return f"{update.applied_on} hasn't come yet. Today is {today}."
    if update.next_on and update.next_on < today:
        return f"{update.next_on} is over. Today is {today}."
    if update.next_on and not update.next_step:
        return "Say in next_step what they do that day."
    if update.next_step and stage == "closed":
        return "There's no next step for one that's closed."
    # Such as one to a video call. A link from anywhere else has no business there.
    wrote = " ".join(desk.they_wrote)
    if any(link not in wrote for link in links_in(f"{update.next_step} {update.note}")):
        return "Leave out links they didn't write themselves."
    return None


def _in_words(
    application: Application | None, update: Update, interview: str | None, today: date
) -> str:
    """ "From Saved to Applied on 3 December. Next: Call Laura, on Tue 5 January 2027." """
    said: list[str] = []
    if application is None:
        said.append(f"New on your board, as {STAGES[update.stage or 'saved']}")
    elif update.stage and update.stage != application.stage:
        said.append(f"From {STAGES[application.stage]} to {STAGES[update.stage]}")  # type: ignore[index]
    elif update.outcome and update.outcome != application.outcome:
        said.append("Closed")
    if said and update.outcome:
        said[0] += f", {ENDED[update.outcome]}"
    if update.applied_on and update.applied_on != (application and application.applied_on):
        day = f"on {day_label(update.applied_on, today)}"
        if said and update.stage == "applied":
            said[0] += f" {day}"
        else:
            said.append(f"Applied {day}")
    if interview:
        said.append(interview)
    planned = application and (application.next_step, application.next_on)
    if update.next_step and (update.next_step, update.next_on) != planned:
        said.append(f"Next: {update.next_step}{when_label(update.next_on, today)}")
    if update.note:
        said.append(f"Note: \u201c{update.note.rstrip('.')}\u201d")
    return " ".join(f"{each}." for each in said)


async def apply_updates(desk: Desk, jobs: Sequence[dict[str, Any]]) -> None:
    async with desk.sessions() as session:
        for job in jobs:
            update = Update.model_validate({"id": job["id"], **job["update"]})
            kept = await board.keep(
                session, desk.user_id, update.id, by_agent=True, run_id=desk.run_id
            )
            application = await board.find(session, desk.user_id, kept.id, to_change=True)
            if update.stage:
                await board.move(
                    session, application, update.stage, update.outcome,
                    today=desk.today, by_agent=True,
                )  # fmt: skip
            if update.applied_on:
                application.applied_on = update.applied_on
            if coming := job.get("interview"):
                await put_on_board(session, application, coming, desk.today)
            if update.next_step:
                await board.plan(session, application, update.next_step, update.next_on)
            if update.note:
                await board.add_note(session, application, update.note, by_agent=True)
        await session.commit()
        await desk.look_ahead(session)
        desk.saw(await read_jobs(session, desk.viewer, [job["id"] for job in jobs]))


def updated_title(desk: Desk, ids: Sequence[int]) -> str:
    return _title(desk, "Updated", ids)


def _title(desk: Desk, verb: str, ids: Sequence[int]) -> str:
    return f"{verb} {desk.seen[ids[0]]}" if len(ids) == 1 else f"{verb} {len(ids)} applications"
