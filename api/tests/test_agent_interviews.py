"""Interviews in a chat with the agent: putting one on the board from what someone writes, and
getting ready for it."""

import json
import uuid
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
import respx
from agents.testing import ScriptedModel
from fastapi import FastAPI
from sqlalchemy import select, update

from landswell.agent import interviews
from landswell.agent.answer import best_so_far, check_answer
from landswell.agent.changes import Proposal
from landswell.agent.desk import Desk
from landswell.agent.instructions import instructions
from landswell.agent.run import Reply, pursue
from landswell.agent.tools import propose, tools_for
from landswell.core.config import Settings
from landswell.db.models import (
    Application,
    DailyUsage,
    Interview,
    InterviewPrep,
    InterviewQuestion,
    Job,
    Task,
)
from landswell.db.usage import DAILY_LIMITS
from landswell.interviews import planned, store
from landswell.interviews.planned import Details
from tests.agent_helpers import FERRIES, PIPELINES, SAUNAS, Opening, call, calls, says, set_up
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY
from tests.test_agent_applications import Board
from tests.test_agent_run import follow, heard

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

# A Monday morning far enough ahead.
NOW = datetime(2030, 1, 7, 9, 0, tzinfo=ZoneInfo("Europe/Helsinki"))
WEDNESDAY, THURSDAY, FRIDAY = (NOW.date() + timedelta(days=days) for days in (2, 3, 4))
TEAMS = "Acme invited me to a technical interview on Thursday at 13:00, on Teams with Petra Salo "
TEAMS += "and Joonas Virta"
ON_TEAMS = "on Microsoft Teams, with Petra Salo and Joonas Virta"


@pytest.fixture(autouse=True)
def monday(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Desk, "now", NOW)


@pytest.fixture(autouse=True)
def net() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        router.post(GROQ).mock(return_value=BUSY)
        router.post(CLOUDFLARE).mock(return_value=BUSY)
        yield router


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def there(app: FastAPI, user_id: uuid.UUID) -> Board:
    return Board(app, user_id, await set_up(app, user_id))


async def talk(there: Board, opening: Opening, on: date = THURSDAY, **more: Any) -> Interview:
    """Put an interview on the board."""
    async with there.app.state.sessionmaker() as session:
        application = await session.get_one(Application, (await there.get(opening)).id)
        details = Details(**{"name": "Technical interview", "held_on": on} | more)
        interview = await planned.add(session, application, details, today=NOW.date())
        await session.commit()
        return interview


async def talks(there: Board, opening: Opening) -> list[Interview]:
    application = await there.get(opening)
    async with there.app.state.sessionmaker() as session:
        return list(await planned.all_of(session, application.id))


async def says_so(desk: Desk, goal: str, *comments: str, **sent: Any) -> str:
    """What they'd say yes to when they write this and the agent calls the tool like that."""
    desk.they_wrote, desk.comments = [goal, *comments], len(comments)
    proposal = await propose(desk, "update_application", {"updates": [sent]})
    if isinstance(proposal, str):
        return proposal
    [job] = proposal.data["jobs"]
    return job["note"]


# Putting one on the board


@pytest.mark.parametrize(
    ("goal", "sent", "note"),
    [
        (
            TEAMS, {"next_step": "Technical interview at 13:00", "next_on": "2030-01-10"},
            f"Technical interview, on Thu 10 January at 13:00, {ON_TEAMS}.",
        ),
        # Models leave out what they've been told now and then.
        (TEAMS, {}, f"Technical interview, on Thu 10 January at 13:00, {ON_TEAMS}."),
        (
            TEAMS, {"next_on": "2030-01-10"},
            f"Technical interview, on Thu 10 January at 13:00, {ON_TEAMS}.",
        ),
        (
            "I've got an interview at Acme in two days at 10",
            {"next_step": "Interview at 10:00", "next_on": "2030-01-09"},
            "Interview, on Wed 9 January at 10:00.",
        ),
        ("They called me from Acme on Thursday and want to interview me", {}, ""),
        (
            "Acme can do Thursday at 13:00 or Friday at 10:00", {},
            "Next: Choose a time: Thu 10 January at 13:00 or Fri 11 January at 10:00.",
        ),
        (
            "Acme can do Thursday at 13:00 or Friday at 10:00, and I'll take Friday",
            {"next_step": "Interview at 10:00", "next_on": "2030-01-11"},
            "Interview, on Fri 11 January at 10:00.",
        ),
        (
            "They want to interview me on 15 January at 10, and I have to reply by Friday",
            {"next_step": "Reply to Acme", "next_on": "2030-01-11"},
            "Interview, on Tue 15 January at 10:00. Next: Reply to Acme, on Fri 11 January.",
        ),
        (
            "Acme sent me a coding test for next Monday at 9:00",
            {"next_step": "Coding test at 9:00", "next_on": "2030-01-14"},
            "Coding test, due on Mon 14 January at 09:00, a task.",
        ),
        (
            "First interview at Acme on 9 January at 14.30 at their office, Satamakatu 5, Tampere",
            {"next_step": "First interview at 14:30", "next_on": "2030-01-09"},
            "First interview, on Wed 9 January at 14:30, at Satamakatu 5, Tampere.",
        ),
    ],
)  # fmt: skip
async def test_from_what_they_write(
    there: Board, goal: str, sent: dict[str, Any], note: str
) -> None:
    await there.put(FERRIES, "applied", days_ago=9)
    said = await says_so(await there.desk(), goal, id=there.ids[FERRIES], stage="interview", **sent)
    assert said == f"From Applied to Interview. {note}".strip()


async def test_a_step_about_an_interview_is_none(there: Board) -> None:
    await there.put(FERRIES, "applied")
    desk, step = await there.desk(), "Call Laura about the interview"
    goal = "Remind me to call Laura on Thursday at 10 about the interview"
    said = await says_so(desk, goal, id=there.ids[FERRIES], next_step=step, next_on="2030-01-10")
    assert said == f"Next: {step}, on Thu 10 January."


async def test_the_agent_looks_again_when_the_days_differ(there: Board) -> None:
    await there.put(FERRIES, "interview")
    desk = await there.desk()
    sent = {"id": there.ids[FERRIES], "next_step": "Interview at 13:00", "next_on": "2030-01-11"}
    said = await says_so(desk, "The interview at Acme is on Thursday at 13:00", **sent)
    assert said.startswith(
        f"#{there.ids[FERRIES]}: You put it on Fri 11 January, and what they wrote says Thu 10 "
        "January. Look again"
    )
    # It has looked, and they see the day before anything changes.
    said = await says_so(desk, "The interview at Acme is on Thursday at 13:00", **sent)
    assert said == "Interview, on Fri 11 January at 13:00."


async def test_two_at_once(there: Board) -> None:
    """Which part of the text belongs to which job is up to the agent."""
    await there.put(FERRIES, "applied")
    await there.put(SAUNAS, "interview")
    desk = await there.desk()
    desk.they_wrote = ["Acme wants me on Thursday at 13:00 and Borealis again on Friday at 10"]
    updates = [
        {
            "id": there.ids[FERRIES], "stage": "interview", "next_step": "Interview at 13:00",
            "next_on": "2030-01-10",
        },
        {
            "id": there.ids[SAUNAS], "next_step": "Second interview, a video call at 10:00",
            "next_on": "2030-01-11",
        },
    ]  # fmt: skip
    proposal = await propose(desk, "update_application", {"updates": updates})
    assert isinstance(proposal, Proposal)
    assert [job["note"] for job in proposal.data["jobs"]] == [
        "From Applied to Interview. Interview, on Thu 10 January at 13:00.",
        "Second interview, on Fri 11 January at 10:00, a video call.",
    ]


async def test_another_job_from_the_question_before(there: Board) -> None:
    """ "And Borealis wants to talk to me too" has no day of its own."""
    await there.put(SAUNAS, "applied")
    desk = await there.desk()
    desk.they_wrote = ["Borealis wants to interview me too", TEAMS]
    sent = {"id": there.ids[SAUNAS], "stage": "interview"}
    proposal = await propose(desk, "update_application", {"updates": [sent]})
    assert isinstance(proposal, Proposal)
    assert proposal.data["jobs"][0]["note"] == "From Applied to Interview."
    # But "put it on my board" means the one from before.
    desk.they_wrote = ["Put that on my board", TEAMS]
    sent |= {"next_step": "Interview at 13:00", "next_on": "2030-01-10"}
    proposal = await propose(desk, "update_application", {"updates": [sent]})
    assert isinstance(proposal, Proposal)
    assert proposal.data["jobs"][0]["note"] == (
        f"From Applied to Interview. Technical interview, on Thu 10 January at 13:00, {ON_TEAMS}."
    )


async def test_what_they_say_with_a_no_comes_first(there: Board) -> None:
    await there.put(FERRIES, "interview")
    desk = await there.desk()
    sent = {"id": there.ids[FERRIES], "next_step": "Technical interview at 14:00"}
    said = await says_so(
        desk, TEAMS, "No, it's at 14:00, at their office", next_on="2030-01-10", **sent
    )
    assert said == (
        "Technical interview, on Thu 10 January at 14:00, at their place, with Petra Salo and "
        "Joonas Virta."
    )
    said = await says_so(desk, TEAMS, "No, on Friday", next_on="2030-01-11", **sent)
    assert said.startswith("Technical interview, on Fri 11 January at 14:00, on Microsoft Teams")


async def test_one_that_is_there_already(there: Board) -> None:
    await there.put(FERRIES, "interview")
    known: dict[str, Any] = {
        "starts_at": time(13), "kind": "video", "place": "Microsoft Teams",
        "people": ("Petra Salo, team lead",), "notes": "Bring the map.",
    }  # fmt: skip
    old = await talk(there, FERRIES, **known)
    desk, job_id = await there.desk(), there.ids[FERRIES]
    step = {"id": job_id, "next_step": "Interview at 13:00", "next_on": "2030-01-10"}
    said = await says_so(desk, "The interview at Acme is on Thursday at 13:00", **step)
    assert said.startswith(f"#{job_id} is like that already: ")

    more = "The interview at Acme on Thursday is an hour long and Joonas Virta joins: meet Petra "
    more += "Salo and Joonas Virta at their office"
    said = await says_so(desk, more, **step)
    assert said == (
        "Technical interview, on Thu 10 January at 13:00, at their place, with Petra Salo and "
        "Joonas Virta."
    )

    moved = "Acme moved my interview to Friday at 10"
    step |= {"next_step": "Interview at 10:00", "next_on": "2030-01-11"}
    desk.they_wrote, desk.comments = [moved], 0
    proposal = await propose(desk, "update_application", {"updates": [step]})
    assert isinstance(proposal, Proposal)
    [job] = proposal.data["jobs"]
    assert job["note"] == (
        "Technical interview, now on Fri 11 January at 10:00, on Microsoft Teams, with Petra Salo."
    )
    assert job["interview"]["id"] == str(old.id)
    assert (await talks(there, FERRIES))[0].held_on == THURSDAY
    # What the new day doesn't say stays as it was.
    async with there.app.state.sessionmaker() as session:
        application = await session.get_one(Application, old.application_id)
        kept = json.loads(json.dumps(job["interview"]))
        await interviews.put_on_board(session, application, kept, NOW.date())
        await session.commit()
    [now] = await talks(there, FERRIES)
    assert (now.id, now.held_on, now.starts_at) == (old.id, FRIDAY, time(10))
    assert (now.people, now.notes) == (["Petra Salo, team lead"], "Bring the map.")

    # A second one is news.
    step |= {"next_step": "Second interview at 9:00", "next_on": "2030-01-16"}
    said = await says_so(await there.desk(), "The second interview is on 16 January at 9", **step)
    assert said == "Second interview, on Wed 16 January at 09:00."


async def test_room_for_so_many(there: Board, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(planned, "MOST", 1)
    await there.put(FERRIES, "interview")
    await talk(there, FERRIES)
    said = await says_so(
        await there.desk(), "The second interview at Acme is on Friday at 10",
        id=there.ids[FERRIES], next_step="Second interview at 10:00", next_on="2030-01-11",
    )  # fmt: skip
    assert "There's room for 1 interviews." in said


# The whole way


async def test_told_and_ready(app: FastAPI, there: Board, user_id: uuid.UUID) -> None:
    await there.put(FERRIES, "applied", days_ago=9)
    desk, job_id = await there.desk(), there.ids[FERRIES]
    sent = {
        "id": job_id, "stage": "interview", "next_step": "Technical interview at 13:00",
        "next_on": "2030-01-10",
    }  # fmt: skip
    goal = f"{TEAMS}. Help me prepare for it"
    outcome, _ = await follow(
        desk, calls("update_application", updates=[sent], call_id="c1"), goal=goal
    )
    assert outcome.status == "waiting" and not await talks(there, FERRIES)
    answer = (
        "Your technical interview is on Thu 10 January at 13:00. I've prepared the questions and "
        "put it on your board. Begin with the one about Docker."
    )
    later = await there.desk()
    later.steps.all = list(desk.steps.all)
    outcome, model = await follow(
        later, calls("prepare_interview", "c2", why="They asked for it"), says(answer),
        goal=goal, paused=json.loads(json.dumps(outcome.paused)), replies=[Reply("c1", yes=True)],
    )  # fmt: skip
    told, ready = heard(model)
    assert told.startswith("Done.") and "Technical interview, on Thu 10 January" in told
    assert ready.startswith(f"#{job_id} Backend Developer at Acme: Technical interview, on Thu")
    assert outcome.answer is not None
    assert (outcome.answer.text, outcome.answer.dropped) == (answer, ())
    assert [(step.kind, step.title, step.status) for step in later.steps.all] == [
        ("update_application", "Updated Backend Developer at Acme", "done"),
        ("prepare_interview", "Prepared your interview at Acme", "done"),
    ]
    assert later.steps.all[-1].jobs == [job_id]

    application = await there.get(FERRIES)
    [interview] = await talks(there, FERRIES)
    assert (application.stage, application.next_step) == ("interview", None)
    assert (interview.held_on, interview.starts_at, interview.kind) == (THURSDAY, time(13), "video")
    assert interview.people == ["Petra Salo", "Joonas Virta"]
    assert ("stage", "interview", None, True) in await there.history(FERRIES)
    async with app.state.sessionmaker() as session:
        # Whoever adds one on its page gets the questions from the scheduler as well.
        assert await session.scalar(select(Task.id).where(Task.kind == store.PREPARE))


async def test_the_board_knows_what_is_ahead(there: Board) -> None:
    await there.put(SAUNAS, "applied", days_ago=2, step="Call Laura", in_days=0)
    await there.put(FERRIES, "interview", days_ago=1)
    await there.put(PIPELINES, "interview")
    await talk(there, FERRIES, starts_at=time(13), kind="phone", people=("Aino Technical",))
    await talk(there, PIPELINES, WEDNESDAY, kind="task", name="Case")
    desk = await there.desk()
    assert desk.invited_to == [there.ids[PIPELINES], there.ids[FERRIES]]
    told = instructions(desk)
    assert (
        f"Their next interviews\n#{there.ids[PIPELINES]} Data Engineer at Acme: Case, due on Wed 9 "
        f"January, a task\n#{there.ids[FERRIES]} Backend Developer at Acme: Interview, on Thu 10 "
        "January at 13:00, a phone call\n"
    ) in told
    # Not even in the name of an interview.
    assert "Aino" not in told and "Technical interview, on" not in told
    said = await call(desk, "list_applications")
    assert "| Interview, on Thu 10 January at 13:00, a phone call |" in said
    note = (await check_answer(desk, f"#{there.ids[FERRIES]}:", "How does it stand?")).jobs[0]
    assert note.text.endswith("Next: Interview, on Thu 10 January at 13:00, a phone call.")


async def test_a_run_that_ends_early_shows_no_board_nobody_asked_for(there: Board) -> None:
    await there.put(FERRIES, "interview")
    await talk(there, FERRIES)
    assert (await best_so_far(await there.desk(), "Out of time.")).jobs == ()


# Getting ready


async def ready_for(there: Board, opening: Opening = FERRIES) -> Desk:
    await there.put(opening, "interview")
    await talk(there, opening, starts_at=time(13), people=("Petra Salo",))
    return await there.desk()


async def used(there: Board) -> int:
    async with there.app.state.sessionmaker() as session:
        found = await session.scalar(
            select(DailyUsage.used).where(
                DailyUsage.user_id == there.user_id, DailyUsage.action == "prepare_interview"
            )
        )
        return found or 0


async def test_what_the_agent_hears(there: Board, net: respx.MockRouter) -> None:
    desk = await ready_for(there)
    better = "How do you go about it when a SQL query takes too long?"

    def answer(request: httpx.Request) -> httpx.Response:
        lines = json.loads(request.content)["messages"][1]["content"].splitlines()
        at = next(line.split(".")[0] for line in lines if "used SQL" in line)
        return model_reply({"questions": [{"number": at, "question": better, "next": "Why?"}]})

    route = net.post(GROQ).mock(side_effect=answer)
    said = await call(desk, "prepare_interview")
    assert await used(there) == 1 and better in said
    [step] = desk.steps.all
    assert (step.title, step.jobs) == ("Prepared your interview at Acme", [there.ids[FERRIES]])
    assert step.found and step.found.startswith(f"{said.splitlines()[1].split(' ')[0]} likely")
    assert "Likely questions, and what on their profile answers each:\n- " in said
    assert "What to get across:" in said and "What they could ask: " in said
    # Nobody's name, and nothing about money, dates and permits.
    assert not any(word in said for word in ("Petra", "earn", "start?", "permit"))

    # The second time it's there, and it takes none of the day's share.
    async with there.app.state.sessionmaker() as session:
        await session.execute(
            update(InterviewQuestion)
            .where(InterviewQuestion.topic == "opening")
            .values(notes="Say that Petra knows me", ready=True)
        )
        await session.commit()
    asked = route.call_count
    again = await call(desk, "prepare_interview", id=there.ids[FERRIES])
    assert desk.steps.all[-1].title == "Read your preparation for Acme"
    assert "1 ready" in (desk.steps.all[-1].found or "") and "Petra" not in again
    assert (await used(there), route.call_count) == (1, asked)
    await call(desk, "prepare_interview", again=True)
    assert await used(there) == 2


async def test_without_a_share_the_rules_do_it(there: Board, net: respx.MockRouter) -> None:
    desk = await ready_for(there)
    async with there.app.state.sessionmaker() as session:
        most = DAILY_LIMITS["prepare_interview"]
        today = datetime.now(ZoneInfo("UTC")).date()
        session.add(
            DailyUsage(user_id=there.user_id, action="prepare_interview", day=today, used=most)
        )
        await session.commit()
    said = await call(desk, "prepare_interview")
    assert "Likely questions" in said and not net.post(GROQ).called


async def test_someone_else_is_at_it(there: Board, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = await ready_for(there)
    application = await there.get(FERRIES)
    await there.add(InterviewPrep(application_id=application.id, status="writing"))
    waited: list[float] = []

    async def wait(seconds: float) -> None:
        waited.append(seconds)
        if len(waited) == 3:
            async with there.app.state.sessionmaker() as session:
                await store.choose(session, await session.get_one(Application, application.id))
                await session.commit()

    monkeypatch.setattr(interviews.asyncio, "sleep", wait)
    assert "Likely questions" in await call(desk, "prepare_interview") and len(waited) == 3

    # It doesn't wait for ever.
    async with there.app.state.sessionmaker() as session:
        await session.execute(update(InterviewPrep).values(status="writing"))
        await session.commit()
    said = await call(desk, "prepare_interview")
    assert said.startswith("Nothing is there yet.") and len(waited) == 33
    assert desk.steps.all[-1].status == "failed"


async def test_which_interview(there: Board) -> None:
    desk = await there.desk()
    desk.they_wrote = ["Help me prepare for my interview"]
    assert "There's no interview on their board." in await call(desk, "prepare_interview")
    assert not desk.steps.all and "prepare_interview" in desk.tried
    assert "no open job with this id" in await call(desk, "prepare_interview", id=999_999)

    # One without a day is meant when it's the only one.
    await there.put(FERRIES, "interview")
    said = await call(desk, "prepare_interview")
    assert said.startswith(f"#{there.ids[FERRIES]} Backend Developer at Acme: no day on the board")
    await there.put(SAUNAS, "interview")
    assert "There's no interview on their board." in await call(desk, "prepare_interview")
    await talk(there, SAUNAS, FRIDAY)
    said = await call(desk, "prepare_interview")
    assert said.startswith(f"#{there.ids[SAUNAS]} Backend Engineer at Borealis: Technical")


@pytest.mark.parametrize(
    ("goal", "opening"),
    [
        ("Help me get ready for my next interview", FERRIES),
        ("Help me prepare for Friday", SAUNAS),
        ("Help me prepare for my interview at Borealis", SAUNAS),
        ("What will they ask at the Backend Engineer interview?", SAUNAS),
        # The name counts, whatever the day.
        ("Is Thursday enough to prepare for Borealis?", SAUNAS),
        # One of these has no day on the board.
        ("Help me prepare for the Data Engineer one", PIPELINES),
        ("Help me prepare for Saturday", FERRIES),
    ],
)
async def test_the_one_they_write_about(there: Board, goal: str, opening: Opening) -> None:
    """Models leave out the id now and then."""
    for each in (FERRIES, SAUNAS, PIPELINES):
        await there.put(each, "interview")
    await talk(there, SAUNAS, FRIDAY)
    await talk(there, FERRIES, THURSDAY)
    async with there.app.state.sessionmaker() as session:
        job = await session.get_one(Job, there.ids[SAUNAS])
        job.title = f"{job.title}, Next.js"
        await session.commit()
    desk = await there.desk()
    desk.they_wrote = [goal]
    said = await call(desk, "prepare_interview")
    assert said.startswith(f"#{there.ids[opening]} ")


@pytest.mark.parametrize(
    ("goal", "wants"),
    [
        ("Help me prepare for Thursday", {"prepare_interview"}),
        # That day has no interview on their board yet.
        ("Help me prepare for Friday", {"prepare_interview", "update_application"}),
        ("Help me get ready for my next interview", {"prepare_interview"}),
    ],
)
async def test_what_it_should_have_done(
    there: Board, net: respx.MockRouter, settings: Settings, goal: str, wants: set[str]
) -> None:
    """A small model hears "interview" and thinks of both."""
    desk = await ready_for(there)
    said = {"about_work": True, "wants": ["application_updated", "interview_prepared"]}
    net.post(GROQ).mock(return_value=model_reply(said))
    model = ScriptedModel([says("Sleep well."), says("Sleep well.")])
    outcome = await pursue(desk, goal, model=model)
    assert desk.wants == wants
    assert model.last_call is not None and outcome.answer is not None
    sent_back = str(model.last_call.input[-1])
    assert {tool for tool in wants if tool in sent_back} == wants
    assert ("update_application" in sent_back) == ("update_application" in wants)
    assert outcome.answer.text.endswith("I haven't prepared any questions.")


async def test_the_tool_is_there_when_it_matters(there: Board) -> None:
    def has_it(desk: Desk) -> bool:
        return "prepare_interview" in {tool.name for tool in tools_for(desk)}

    desk = await there.desk()
    desk.they_wrote = ["Find backend jobs in Tampere"]
    assert not has_it(desk) and "interview" not in instructions(desk).partition("The person")[2]
    desk.they_wrote = ["Help me prepare for Thursday"]
    assert has_it(desk) and "None with a day on their board." in instructions(desk)
    await there.put(FERRIES, "interview")
    assert has_it(await there.desk())
