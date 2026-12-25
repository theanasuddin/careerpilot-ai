"""Runs as people see them: the steps, what waits for a yes, and the answer with its jobs."""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.api.job_views import summary
from landswell.api.schemas import (
    AgentAnswerOut,
    ChatRefOut,
    JobRefOut,
    JobSummaryOut,
    NotedJobOut,
    PickOut,
    PicksOut,
    ProposalOut,
    RunOut,
    StepOut,
)
from landswell.applications.board import Stage
from landswell.db.models import AgentRun, AgentStep, Application, Job, Preferences
from landswell.interviews import planned
from landswell.jobs.search import JobRow, Viewer, read_viewer, select_jobs
from landswell.letters.text import as_people_say
from landswell.reading.roles import ROLES
from landswell.scout.round import picked_in

SUGGESTIONS = 4
# A level of Finnish that covers most jobs that ask for it.
_GOOD_FINNISH = ("b2", "c1", "c2", "native")


async def runs_out(
    session: AsyncSession, user_id: uuid.UUID, runs: Sequence[AgentRun]
) -> list[RunOut]:
    steps: dict[uuid.UUID, list[AgentStep]] = defaultdict(list)
    for step in await session.scalars(
        select(AgentStep)
        .where(AgentStep.run_id.in_([run.id for run in runs]))
        .order_by(AgentStep.run_id, AgentStep.position)
    ):
        steps[step.run_id].append(step)
    all_steps = [step for each in steps.values() for step in each]
    refs = await _refs(session, user_id, {job_id for step in all_steps for job_id in step.jobs})
    cards = await _cards(
        session,
        user_id,
        {job["job_id"] for run in runs if run.answer for job in run.answer["jobs"]}
        | {
            job["id"]
            for step in all_steps
            if step.status == "waiting" and step.proposal
            for job in step.proposal.get("jobs", ())
        },
    )
    return [_run_out(run, steps[run.id], refs, cards) for run in runs]


def _run_out(
    run: AgentRun,
    steps: Iterable[AgentStep],
    refs: dict[int, JobRefOut],
    cards: dict[int, JobSummaryOut],
) -> RunOut:
    answer = None
    if run.answer:
        answer = AgentAnswerOut(
            text=run.answer["text"],
            jobs=_noted(((job["job_id"], job["text"]) for job in run.answer["jobs"]), cards),
        )
    seen = [_step_out(step, refs, cards) for step in steps]
    return RunOut(
        id=run.id,
        chat_id=run.chat_id,
        scheduled=run.scheduled,
        goal=run.goal,
        status=run.status,  # type: ignore[arg-type]
        stopping=run.status == "working" and run.stop_asked,
        steps=seen,
        answer=answer,
        cut_short=run.cut_short,  # type: ignore[arg-type]
        retry_at=run.retry_at,
        models=run.models,
        # The run is only added up when it's over.
        tokens=max(run.input_tokens + run.output_tokens, sum(step.tokens for step in seen)),
        cached_tokens=run.cached_tokens,
        milliseconds=run.milliseconds,
        created_at=run.created_at,
        finished_at=run.finished_at,
    )


async def picks_out(session: AsyncSession, user_id: uuid.UUID, run: AgentRun) -> PicksOut:
    [round_] = await runs_out(session, user_id, [run])
    new = {job["job_id"] for job in run.answer["jobs"] if job.get("new")} if run.answer else set()
    jobs = [
        PickOut(job=noted.job, note=noted.note, new=noted.job.id in new)
        for noted in (round_.answer.jobs if round_.answer else ())
        if noted.job.closed_at is None and noted.job.feedback != "bad"
    ]
    return PicksOut(
        chat_id=run.chat_id,
        text=round_.answer.text if round_.answer else "",
        looked=round_.steps[0].title if round_.steps else "",
        picked=len(picked_in(run)),
        jobs=jobs,
        created_at=run.created_at,
    )


def _step_out(
    step: AgentStep, refs: dict[int, JobRefOut], cards: dict[int, JobSummaryOut]
) -> StepOut:
    proposal = None
    if step.status == "waiting" and step.proposal:
        jobs = step.proposal.get("jobs", ())
        proposal = ProposalOut(
            jobs=_noted(((job["id"], job["note"]) for job in jobs), cards),
            changes=step.proposal.get("says", []),
            new_job=step.proposal.get("job"),
        )
    asked = step.asked or {}
    return StepOut(
        position=step.position,
        kind=step.kind,  # type: ignore[arg-type]
        title=step.title,
        why=step.why,
        found=step.found,
        status=step.status,  # type: ignore[arg-type]
        jobs=[refs[job_id] for job_id in step.jobs if job_id in refs],
        proposal=proposal,
        link=(step.proposal or {}).get("link"),
        comment=step.comment,
        model=asked.get("model"),
        tokens=asked.get("input_tokens", 0) + asked.get("output_tokens", 0),
        milliseconds=asked.get("milliseconds", 0) + step.milliseconds,
    )


def _noted(jobs: Iterable[tuple[int, str]], cards: dict[int, JobSummaryOut]) -> list[NotedJobOut]:
    return [NotedJobOut(job=cards[job_id], note=note) for job_id, note in jobs if job_id in cards]


async def _refs(session: AsyncSession, user_id: uuid.UUID, ids: set[int]) -> dict[int, JobRefOut]:
    if not ids:
        return {}
    theirs = and_(Application.job_id == Job.id, Application.user_id == user_id)
    rows = await session.execute(
        select(Job.id, Job.title, Job.company_name, Application.id)
        .outerjoin(Application, theirs)
        .where(Job.id.in_(ids))
    )
    return {
        job_id: JobRefOut(id=job_id, title=title, company=company, application_id=application_id)
        for job_id, title, company, application_id in rows
    }


async def _cards(
    session: AsyncSession, user_id: uuid.UUID, ids: set[int]
) -> dict[int, JobSummaryOut]:
    if not ids:
        return {}
    viewer = await read_viewer(session, user_id)
    rows = await session.execute(select_jobs(user_id).where(Job.id.in_(ids)))
    return {row[0].id: summary(JobRow(*row), viewer) for row in rows}


def chat_refs(runs: Iterable[AgentRun]) -> list[ChatRefOut]:
    """Chats with the one used last at the top. `runs` come in the order they were asked."""
    chats: dict[uuid.UUID, list[AgentRun]] = defaultdict(list)
    for run in runs:
        chats[run.chat_id].append(run)
    found = [
        ChatRefOut(
            id=chat_id,
            scheduled=chat[0].scheduled,
            goal=chat[0].goal,
            status=chat[-1].status,  # type: ignore[arg-type]
            questions=len(chat),
            tokens=sum(run.input_tokens + run.output_tokens for run in chat),
            created_at=chat[0].created_at,
            updated_at=chat[-1].updated_at,
        )
        for chat_id, chat in chats.items()
    ]
    return sorted(found, key=lambda chat: chat.updated_at, reverse=True)


async def next_employer(session: AsyncSession, user_id: uuid.UUID) -> str | None:
    """Who the person will talk to next."""
    now = await planned.now_for(session, user_id)
    if not (ahead := await planned.ahead_for(session, user_id, now)):
        return None
    theirs = select(Job.company_name).join(Application, Application.job_id == Job.id)
    company = await session.scalar(theirs.where(Application.id == next(iter(ahead))))
    return company and as_people_say(company)


def suggestions(
    viewer: Viewer, wants: Preferences, board: Mapping[Stage, int], talks_to: str | None
) -> list[str]:
    """Goals to begin with, in the words of the person's own preferences. What's on their
    board says which ones make sense, and an interview goes before everything else."""
    if wants.job_titles:
        work = _in_a_sentence(wants.job_titles[0])
    elif viewer.matcher and viewer.matcher.person.wanted:
        name = ROLES[min(viewer.matcher.person.wanted)]
        work = name if name[:2].isupper() else name[0].lower() + name[1:]
    else:
        work = "software"
    place = f" in {wants.locations[0]}" if wants.locations else ""
    finnish = "" if viewer.levels.get("fi") in _GOOD_FINNISH else " that don't need Finnish"
    found = [f"Help me get ready for my interview at {talks_to}"] if talks_to else []
    found.append(f"Find new {work} jobs{place}{finnish} and shortlist five")
    if viewer.matcher and board.get("saved"):
        found.append("Draft a letter for the best job I've saved")
    if board.get("applied"):
        found.append("Which of my applications need a follow-up?")
    if viewer.matcher:
        found += [
            "What should I learn next to get more strong matches?",
            "Which of this week's new jobs are worth my time?",
            "Compare my three best matches",
        ]
    else:
        found.append(f"Which skills do {work} jobs{place} ask for most?")
    return found[:SUGGESTIONS]


# What job titles are made of. Anything else in one is a name, such as Java or Power BI.
_PLAIN_WORDS = {
    "senior", "junior", "lead", "principal", "staff", "head", "associate", "assistant",
    "graduate", "trainee", "intern", "developer", "engineer", "programmer", "architect",
    "analyst", "scientist", "researcher", "manager", "director", "consultant", "specialist",
    "designer", "tester", "administrator", "technician", "coordinator", "owner", "expert",
    "software", "backend", "back-end", "frontend", "front-end", "full", "stack", "full-stack",
    "fullstack", "web", "mobile", "game", "games", "embedded", "firmware", "hardware",
    "robotics", "system", "systems", "network", "data", "database", "machine", "learning",
    "analytics", "business", "intelligence", "cloud", "platform", "infrastructure", "site",
    "reliability", "security", "cybersecurity", "test", "testing", "automation", "quality",
    "assurance", "product", "project", "program", "technical", "support", "solution",
    "solutions", "integration", "application", "applications", "applied", "research",
    "information", "computer", "vision", "language", "and", "of", "for", "in",
}  # fmt: skip


def _in_a_sentence(title: str) -> str:
    """ "Backend Developer" becomes "backend developer", and "Java Developer" "Java developer"."""
    return " ".join(
        word.lower() if word.lower() in _PLAIN_WORDS else word for word in title.split()
    )
