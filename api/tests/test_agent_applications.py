"""What the agent knows about applications, and what it may do with them."""

import json
import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from landswell.agent.answer import best_so_far, check_answer
from landswell.agent.applications import Update
from landswell.agent.changes import Proposal
from landswell.agent.desk import Desk
from landswell.agent.instructions import about, instructions
from landswell.agent.run import Reply, left_undone
from landswell.agent.tools import propose
from landswell.applications import board
from landswell.applications.board import Stage, today_for
from landswell.db.models import (
    Application,
    ApplicationCv,
    ApplicationEvent,
    ApplicationText,
    Job,
)
from tests.agent_helpers import (
    BERLIN,
    FERRIES,
    OLD,
    PIPELINES,
    SAUNAS,
    Opening,
    call,
    calls,
    desk_of,
    last_day,
    says,
    set_up,
)
from tests.test_agent_run import follow, heard, resume

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


class Board:
    """The person's board, for a test to fill and to look at."""

    def __init__(self, app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]) -> None:
        self.app, self.user_id, self.ids = app, user_id, ids

    async def put(
        self,
        opening: Opening,
        stage: Stage = "saved",
        *,
        days_ago: int = 0,
        outcome: Any = None,
        step: str | None = None,
        in_days: int | None = None,
    ) -> uuid.UUID:
        async with self.app.state.sessionmaker() as session:
            today = await today_for(session, self.user_id)
            came = today - timedelta(days=days_ago)
            application = await board.keep(session, self.user_id, self.ids[opening])
            if stage != "saved":
                await board.move(session, application, stage, outcome, today=came, by_agent=False)
            if step:
                due = None if in_days is None else today + timedelta(days=in_days)
                await board.plan(session, application, step, due)
            await session.execute(
                update(Application)
                .where(Application.id == application.id)
                .values(moved_at=Application.moved_at - timedelta(days=days_ago))
            )
            await session.commit()
            return application.id

    async def add(self, *rows: Any) -> None:
        async with self.app.state.sessionmaker() as session:
            session.add_all(rows)
            await session.commit()

    async def get(self, opening: Opening) -> Application:
        async with self.app.state.sessionmaker() as session:
            application = await session.scalar(
                select(Application).where(
                    Application.user_id == self.user_id, Application.job_id == self.ids[opening]
                )
            )
            assert application is not None
            return application

    async def history(self, opening: Opening) -> list[tuple[str, str | None, str | None, bool]]:
        application = await self.get(opening)
        async with self.app.state.sessionmaker() as session:
            events = await session.scalars(
                select(ApplicationEvent)
                .where(ApplicationEvent.application_id == application.id)
                .order_by(ApplicationEvent.id)
            )
            return [(event.kind, event.stage, event.text, event.by_agent) for event in events]

    async def desk(self) -> Desk:
        return await desk_of(self.app, self.user_id)


@pytest.fixture
async def there(app: FastAPI, user_id: uuid.UUID) -> Board:
    return Board(app, user_id, await set_up(app, user_id))


def rows_of(said: str) -> list[list[str]]:
    """The cells of a table, without its header."""
    lines = [line for line in said.splitlines() if " | " in line]
    return [[cell.strip() for cell in line.split(" | ")] for line in lines[1:]]


def on(day: date, today: date) -> str:
    return f"{day:%-d %B}" if day.year == today.year else f"{day:%-d %B %Y}"


# Looking


async def test_a_job_they_took_off_their_board(there: Board) -> None:
    """A run can wait for days, and the board doesn't."""
    await there.put(SAUNAS)
    desk = await there.desk()
    await call(desk, "list_applications")
    job_id = there.ids[SAUNAS]
    assert desk.stands == {job_id: "saved today"}

    async with there.app.state.sessionmaker() as session:
        assert await board.let_go(session, there.user_id, job_id)
        await session.commit()
    assert "On their board" not in await call(desk, "read_jobs", ids=[job_id])
    assert not desk.stands


async def test_the_board_begins_with_what_needs_them(there: Board) -> None:
    await there.put(SAUNAS)
    await there.put(BERLIN, "applied", days_ago=19)
    applied = await there.put(FERRIES, "applied", days_ago=4)
    talk = await there.put(PIPELINES, "interview", days_ago=2, step="Call Laura", in_days=1)
    await there.put(OLD, "closed", days_ago=30, outcome="rejected")
    await there.add(
        ApplicationText(application_id=talk, kind="letter", body="Hi.", status="draft"),
        ApplicationCv(application_id=applied, status="ready", changes=[]),
    )  # fmt: skip
    desk = await there.desk()
    said = await call(desk, "list_applications")

    found = "5 jobs: 1 saved, 2 applied, 1 at interview, 1 closed"
    assert said.startswith(f"{found}.\nid | title | employer | stage | what's next | letter and CV")
    table = rows_of(said)
    assert [int(row[0]) for row in table] == [
        there.ids[each] for each in (PIPELINES, BERLIN, FERRIES, SAUNAS, OLD)
    ]
    ago, ask_from = desk.today - timedelta(days=19), desk.today + timedelta(days=10)
    assert table[0][4:6] == ["Call Laura, tomorrow", "letter drafted"]
    assert table[1][3] == f"applied 19 days ago, on {on(ago, desk.today)}"
    # Four days of silence are nothing.
    assert [row[4] for row in table[1:]] == [
        "no answer yet, so it's time to ask them",
        f"no answer yet, and it's too early to ask before {on(ask_from, desk.today)}",
        "",
        "",
    ]
    assert "they said no" in table[4][3]
    [step] = desk.steps.all
    assert (step.title, step.found, step.status) == ("Looked at your board", found, "done")
    assert desk.stands[there.ids[PIPELINES]].endswith("; Call Laura, tomorrow")


async def test_saved_jobs_that_close(app: FastAPI, there: Board) -> None:
    await there.put(SAUNAS)
    await there.put(PIPELINES)
    await there.put(FERRIES, "applied", days_ago=2)
    today = (await there.desk()).today
    soon = await last_day(app, there.ids[SAUNAS], 3)
    over = await last_day(app, there.ids[PIPELINES], -3)
    await last_day(app, there.ids[FERRIES], 3)
    said = await call(await there.desk(), "list_applications")

    assert f"saved today, applications close on {on(soon, today)}" in said
    assert f"saved today, applications closed on {on(over, today)}" in said
    # They've sent theirs, so it doesn't matter any more.
    assert said.count("applications close") == 2


async def test_one_stage_of_the_board(there: Board) -> None:
    await there.put(SAUNAS)
    await there.put(FERRIES, "applied", days_ago=1)
    desk = await there.desk()
    said = await call(desk, "list_applications", stage="applied")
    assert [(row[1], row[3]) for row in rows_of(said)] == [(FERRIES.title, "applied yesterday")]
    assert desk.steps.all[-1].title == "Looked at your board, under Applied"
    # Someone who says that they've applied may mean one that's still under Saved.
    saunas = f"#{there.ids[SAUNAS]} Backend Engineer at Borealis (saved)"
    assert said.endswith(f"\nAlso on their board: {saunas}.")
    assert desk.steps.all[-1].jobs == [there.ids[FERRIES]] and there.ids[SAUNAS] in desk.seen

    said = await call(desk, "list_applications", stage="offer")
    ferries = f"#{there.ids[FERRIES]} Backend Developer at Acme (applied)"
    assert said == f"Nothing there.\nAlso on their board: {ferries}, {saunas}."
    assert desk.steps.all[-1].found == "Nothing there yet"


async def test_the_application_they_mean(there: Board) -> None:
    await there.put(SAUNAS)
    await there.put(FERRIES, "applied", days_ago=4)
    desk = await there.desk()
    desk.wants = frozenset({"update_application"})
    goal = "I applied to the Borealis job yesterday"
    # It only looked at what they've applied to, and took the wrong one.
    await call(desk, "list_applications", stage="applied")
    said = "You applied to the Borealis role 4 days ago."

    assert await left_undone(desk, said, goal) == (
        f"(Not yet. First call update_application for #{there.ids[SAUNAS]}, because they asked "
        "for that. Then write the whole answer again.)"
    )
    # When it still doesn't, nobody reads that it did, or something that isn't so.
    answer = await check_answer(desk, said, goal)
    assert answer.text == "I haven't changed anything on your board."
    told = str(await left_undone(desk, said, "I applied to Nokia yesterday"))
    assert "call update_application, after a search if it isn't on their board, because" in told


async def test_an_empty_board(there: Board) -> None:
    desk = await there.desk()
    assert await call(desk, "list_applications") == "Nothing there."
    assert about(desk).endswith("On their board: nothing yet")


async def test_the_agent_knows_the_board_and_the_day(there: Board) -> None:
    await there.put(SAUNAS)
    await there.put(FERRIES, "applied")
    desk = await there.desk()
    told = instructions(desk)
    assert "On their board: 1 saved, 1 applied\n" in told
    assert told.endswith(f"Today is {desk.today:%A %-d %B %Y}.")


async def test_ads_say_how_it_stands_with_them(app: FastAPI, there: Board) -> None:
    await there.put(FERRIES, "applied", days_ago=3)
    async with app.state.sessionmaker() as session:
        # An ad that has closed can still be read once they've applied, and others can't.
        await session.execute(update(Job).values(closed_at=Job.listed_at))
        await session.commit()
    desk = await there.desk()
    said = await call(desk, "read_jobs", ids=[there.ids[FERRIES], there.ids[SAUNAS]])
    assert "It has closed since." in said and f"#{there.ids[SAUNAS]}" not in said
    assert "\nOn their board: applied 3 days ago" in said


# Changing


async def test_an_update_waits_for_a_yes(app: FastAPI, there: Board, user_id: uuid.UUID) -> None:
    await there.put(FERRIES, "applied", days_ago=12)
    desk = await there.desk()
    friday = desk.today + timedelta(days=(4 - desk.today.weekday()) % 7 + 7)
    updates = [
        {
            "id": there.ids[FERRIES], "stage": "interview", "next_step": "Call Laura",
            "next_on": friday.isoformat(), "note": "Laura leads the data team",
            "outcome": None, "applied_on": "",
        }
    ]  # fmt: skip
    outcome, _ = await follow(
        desk, calls("update_application", updates=updates), goal="They want to talk to me!"
    )
    assert outcome.status == "waiting"
    step = desk.steps.all[-1]
    assert (step.title, step.status) == ("Update Backend Developer at Acme", "waiting")
    assert step.proposal is not None
    [job] = step.proposal["jobs"]
    when = f"{friday:%a} {on(friday, desk.today)}"
    note = (
        f"From Applied to Interview. Next: Call Laura, on {when}. "
        "Note: \u201cLaura leads the data team\u201d."
    )
    assert job["note"] == note
    # Nothing has changed so far.
    assert (await there.get(FERRIES)).stage == "applied"

    step.comment = "Her name is Laura Niemi"
    reply = Reply("call_1", yes=True, comment=step.comment)
    day = on(friday, desk.today)
    line = f"Good luck with it.\n#{there.ids[FERRIES]}: You have an interview on {day}."
    later, outcome, model = await resume(
        app, user_id, desk, json.loads(json.dumps(outcome.paused)), reply, says(line)
    )
    assert heard(model) == [
        f'Done.\n#{there.ids[FERRIES]}: {note} They added: "Her name is Laura Niemi"'
    ]
    step = later.steps.all[-1]
    assert (step.title, step.status) == ("Updated Backend Developer at Acme", "done")
    assert (step.found, step.jobs) == (note, [there.ids[FERRIES]])
    assert outcome.answer is not None and outcome.answer.dropped == ()

    application = await there.get(FERRIES)
    assert (application.stage, application.next_step) == ("interview", "Call Laura")
    assert application.next_on == friday
    history = await there.history(FERRIES)
    assert ("stage", "interview", None, True) in history
    assert ("note", None, "Laura leads the data team", True) in history


async def test_only_the_ones_they_ticked(app: FastAPI, there: Board, user_id: uuid.UUID) -> None:
    await there.put(FERRIES)
    await there.put(SAUNAS)
    desk = await there.desk()
    ids = [there.ids[FERRIES], there.ids[SAUNAS]]
    updates = [{"id": job_id, "stage": "applied"} for job_id in ids]
    outcome, _ = await follow(
        desk, calls("update_application", updates=updates), goal="I applied to both today"
    )
    step = desk.steps.all[-1]
    assert step.title == "Update 2 applications" and step.proposal is not None
    # They applied today, unless they say something else.
    today = f"From Saved to Applied on {on(desk.today, desk.today)}."
    assert [job["note"] for job in step.proposal["jobs"]] == [today, today]
    later, _, model = await resume(
        app, user_id, desk, outcome.paused, Reply("call_1", yes=True, jobs=ids[:1]), says("Done.")
    )
    assert heard(model)[0].endswith(f"They didn't want #{ids[1]}.")
    assert later.steps.all[-1].title == "Updated Backend Developer at Acme"
    assert (await there.get(FERRIES)).applied_on == desk.today
    assert (await there.get(SAUNAS)).stage == "saved"


async def test_a_job_they_applied_to_without_us(app: FastAPI, there: Board) -> None:
    desk = await there.desk()
    before = desk.today - timedelta(days=9)
    sent = {"updates": [{"id": there.ids[BERLIN], "applied_on": before.isoformat()}]}
    proposal = await propose(desk, "update_application", sent)
    assert isinstance(proposal, Proposal)
    [job] = proposal.data["jobs"]
    assert job["note"] == f"New on your board, as Applied on {on(before, desk.today)}."
    assert job["update"]["stage"] == "applied"


@pytest.mark.parametrize(
    ("goal", "sent", "days"),
    [
        # Models leave the day out, or count wrong.
        ("I applied to the ferry job yesterday", {"stage": "applied"}, 1),
        ("I applied to the ferry job three days ago", {"applied_on": 0}, 3),
        ("I applied to the ferry job", {"stage": "applied"}, 0),
        ("I applied to the ferry job", {"applied_on": 6}, 6),
    ],
)
async def test_the_day_they_applied_is_the_one_they_name(
    there: Board, goal: str, sent: dict[str, Any], days: int
) -> None:
    await there.put(FERRIES)
    desk = await there.desk()
    desk.they_wrote = [goal]
    if "applied_on" in sent:
        sent = {"applied_on": (desk.today - timedelta(days=sent["applied_on"])).isoformat()}
    proposal = await propose(
        desk, "update_application", {"updates": [{"id": there.ids[FERRIES], **sent}]}
    )
    assert isinstance(proposal, Proposal)
    [job] = proposal.data["jobs"]
    assert job["update"]["applied_on"] == (desk.today - timedelta(days=days)).isoformat()


NEXT_WEEK = "2099-01-05"


@pytest.mark.parametrize(
    ("sent", "wrong"),
    [
        ({"stage": "closed"}, "Say how it ended: accepted, rejected, no_answer, withdrawn."),
        ({"stage": "interview", "outcome": "rejected"}, "An outcome only goes with"),
        ({"applied_on": NEXT_WEEK}, "2099-01-05 hasn't come yet."),
        ({"next_step": "Call them", "next_on": "2020-01-05"}, "2020-01-05 is over."),
        ({"next_on": NEXT_WEEK}, "Say in next_step what they do that day."),
        ({"outcome": "No answer", "next_step": "Call"}, "no next step for one that's closed."),
        ({"next_step": "Join https://evil.example/call"}, "Leave out links they didn't write"),
        ({"stage": "applied"}, "is like that already: applied 4 days ago"),
        ({}, "is like that already: applied 4 days ago"),
        ({"stage": "hired"}, "wrong or missing in it. stage: Input should be 'saved'"),
        ({"next_on": "next Friday"}, "wrong or missing in it. next_on: "),
    ],
)  # fmt: skip
async def test_updates_that_make_no_sense(there: Board, sent: dict[str, Any], wrong: str) -> None:
    await there.put(FERRIES, "applied", days_ago=4)
    desk = await there.desk()
    desk.they_wrote = ["The call is at https://meet.example.com/laura"]
    said = await propose(
        desk, "update_application", {"updates": [{"id": there.ids[FERRIES], **sent}]}
    )
    assert isinstance(said, str) and wrong in said


async def test_an_update_for_a_job_nobody_knows(there: Board) -> None:
    desk = await there.desk()
    said = await propose(desk, "update_application", {"updates": [{"id": 4, "stage": "applied"}]})
    assert said == ("#4 isn't a job from your tools. Look with list_applications or search_jobs.")
    many = [{"id": number, "stage": "applied"} for number in range(1, 12)]
    said = await propose(desk, "update_application", {"updates": many})
    assert said == "At most 10 applications at once."
    assert await call(desk, "update_application", updates=many) == "Nothing was changed."


async def test_links_from_the_person_may_stay(there: Board) -> None:
    await there.put(FERRIES, "applied")
    desk = await there.desk()
    desk.they_wrote = ["The call is at https://meet.example.com/laura on Friday"]
    step = "Join https://meet.example.com/laura"
    proposal = await propose(
        desk, "update_application", {"updates": [{"id": there.ids[FERRIES], "next_step": step}]}
    )
    assert isinstance(proposal, Proposal)
    assert proposal.data["jobs"][0]["note"] == f"Next: {step}."


def test_updates_as_models_write_them() -> None:
    update = Update.model_validate(
        {"id": 4, "stage": "", "outcome": "No Answer", "note": None, "next_on": ""}
    )
    assert (update.stage, update.outcome, update.next_on) == ("closed", "no_answer", None)


# What it may say


async def said_of(desk: Desk, line: str, job_id: int) -> tuple[str, tuple[str, ...]]:
    answer = await check_answer(
        desk, f"This is how it goes.\n#{job_id}: {line}", "How is it going?"
    )
    [note] = answer.jobs
    return note.text, answer.dropped


@pytest.mark.parametrize(
    ("line", "kept"),
    [
        ("You applied 19 days ago and haven't heard back. Ask them how it's going.", None),
        ("You applied about 3 weeks ago. It's time to ask.", None),
        # The advice is good, so it stays, after how the application stands.
        ("You applied 40 days ago and haven't heard back. Ask them.", "{rules} Ask them."),
        ("You have an interview soon.", ""),
        (
            "has waited the longest. Write to {employer} this week.",
            "{rules} It has waited the longest. Write to {employer} this week.",
        ),
        ("You applied to {employer} 19 days ago.", None),
        ("{employer} hasn't answered yet.", None),
        ("They said no. You can let this one go.", "You can let this one go."),
        ("You have an offer from them.", ""),
        ("You applied 19 days ago. I sent them a message.", "You applied 19 days ago."),
        ("You applied 19 days ago. Your application was sent.", "You applied 19 days ago."),
        ("You applied 19 days ago, so it's time to ask them.", None),
    ],
)
async def test_what_may_be_said_about_an_application(
    there: Board, line: str, kept: str | None
) -> None:
    await there.put(BERLIN, "applied", days_ago=19)
    desk = await there.desk()
    await call(desk, "list_applications")
    ago = desk.today - timedelta(days=19)
    # Without anything true to say, it's how the application stands.
    names = {
        "rules": f"You applied 19 days ago, on {on(ago, desk.today)}.",
        "employer": desk.seen[there.ids[BERLIN]].company,
    }
    line = line.format(**names)
    text, dropped = await said_of(desk, line, there.ids[BERLIN])
    assert text == (line if kept is None else (kept or "{rules}").format(**names))
    assert (dropped == ()) == (kept is None or "It has waited" in kept)


async def test_a_saved_job_has_no_application_yet(there: Board) -> None:
    await there.put(BERLIN)
    desk = await there.desk()
    await call(desk, "list_applications")
    text, dropped = await said_of(
        desk, "You applied to this one. You know Python.", there.ids[BERLIN]
    )
    assert (text, dropped) == (
        "You know Python.", (f"#{there.ids[BERLIN]} You applied to this one.",),
    )  # fmt: skip


@pytest.mark.parametrize(
    ("sentence", "stays"),
    [
        ("2 of them have waited for more than two weeks.", True),
        ("You have 2 applications out.", True),
        ("You have 14 applications out.", False),
        ("I saved 2 jobs for you.", False),
        ("I've updated your board.", False),
        ("I wrote a letter for it.", False),
        ("I looked at your board.", True),
        ("I have already submitted your application.", False),
        ("I applied to both for you.", False),
        ("The letter has been sent to them.", False),
    ],
)
async def test_what_may_be_said_around_them(there: Board, sentence: str, stays: bool) -> None:
    await there.put(BERLIN, "applied", days_ago=19)
    await there.put(FERRIES, "applied", days_ago=15)
    desk = await there.desk()
    await call(desk, "list_applications")
    answer = await check_answer(desk, sentence, "How is it going?")
    assert (answer.text == sentence) == stays


async def test_deeds_are_among_the_steps(there: Board) -> None:
    desk = await there.desk()
    async with desk.steps.working("save_jobs", "Saving jobs", "Saved 3 jobs"):
        pass
    for sentence, stays in (("I've saved 3 jobs.", True), ("I also drafted a letter.", False)):
        answer = await check_answer(desk, sentence, "Shortlist three")
        assert (answer.text == sentence) == stays


async def test_a_run_about_the_board_that_ends_early(there: Board) -> None:
    await there.put(BERLIN, "applied", days_ago=19, step="Ask how it's going.", in_days=0)
    await there.put(SAUNAS)
    desk = await there.desk()
    await call(desk, "list_applications")
    answer = await best_so_far(desk, "The agent ran out of time before it was done.")
    assert answer.text == (
        "The agent ran out of time before it was done. This is how your applications stand."
    )
    ago = desk.today - timedelta(days=19)
    assert [note.text for note in answer.jobs] == [
        f"You applied 19 days ago, on {on(ago, desk.today)}. Next: Ask how it's going, today.",
        "You meet 2 of its 3 skill requirements, and come close on 1 more.",
    ]
