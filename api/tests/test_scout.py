"""The daily round: whose turn it is, which jobs come up, and what's kept of it."""

import json
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import delete, func, select, update

from careerpilot.core.config import Settings
from careerpilot.db.models import (
    AgentRun,
    AgentStep,
    Application,
    Job,
    JobFeedback,
    JobRating,
    Preferences,
    Profile,
    ProfileItem,
    ProfileLanguage,
    ProfileSkill,
    ScoutedJob,
    Task,
)
from careerpilot.jobs.search import read_viewer
from careerpilot.scout.candidates import Shortlist, shortlist
from careerpilot.scout.round import (
    Round,
    make_it_again,
    make_round,
    next_round,
    queue_rounds,
    sum_up,
)
from careerpilot.tasks.errors import TaskError
from careerpilot.tasks.tick import run_tick
from tests.agent_helpers import FERRIES, OLD, PIPELINES, SAUNAS, Opening, add_round, set_up
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.matching_helpers import EMBEDDINGS, vectors_reply

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

HELSINKI = "Helsinki, Finland"
LONG_THERE = Opening("Data Platform Engineer", ("Python", "SQL", "Spark"), HELSINKI, days_old=90)
ANCIENT = Opening("Junior Data Engineer", ("Python", "SQL", "Airflow"), HELSINKI, days_old=500)
OTHER_WORK = Opening("Payroll Specialist", ("Fluent Finnish", "SAP"), HELSINKI)
WHY = "They keep a ferry line's bookings running. You built pipelines in Python and Spark."
BUSY = httpx.Response(429, json={"error": {"message": "Slow down"}}, headers={"retry-after": "600"})


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    found = await set_up(
        app, user_id, PIPELINES, FERRIES, SAUNAS, LONG_THERE, ANCIENT, OTHER_WORK, OLD
    )
    async with app.state.sessionmaker() as session:
        await session.execute(update(Profile).values(email="mira@example.com"))
        await session.commit()
    return found


async def change(app: FastAPI, *statements: Any) -> None:
    async with app.state.sessionmaker() as session:
        for statement in statements:
            await session.execute(statement)
        await session.commit()


async def look(app: FastAPI, user_id: uuid.UUID, **options: Any) -> Shortlist:
    async with app.state.sessionmaker() as session:
        await read_viewer(session, user_id)
        return await shortlist(session, user_id, **options)


def picks(*chosen: tuple[int, str]) -> httpx.Response:
    return model_reply({"plan": "Python", "picks": [{"job": id, "why": why} for id, why in chosen]})


def here(app: FastAPI) -> date:
    return datetime.now(ZoneInfo("Europe/Helsinki")).date()


async def go(app: FastAPI, settings: Settings, user_id: uuid.UUID, attempt: int = 1) -> Round:
    made = await make_round(app.state.sessionmaker, settings, user_id, here(app), attempt=attempt)
    assert made
    return made


# The shortlist


async def test_new_jobs_come_first_and_old_ones_have_to_fit_better(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    found = await look(app, user_id)

    assert found.ids[0] == ids[PIPELINES] and ids[LONG_THERE] in found.ids
    assert ids[LONG_THERE] not in found.new and ids[PIPELINES] in found.new
    # One is from last year, one is other work, and one is in Tampere.
    assert not {ids[ANCIENT], ids[OTHER_WORK], ids[FERRIES]} & {*found.ids}
    # All but the two in Tampere are in the right place.
    assert found.looked_through == 5
    # For an email during the day, only what's new since the last look counts.
    hour_ago = datetime.now(UTC) - timedelta(hours=1)
    assert ids[LONG_THERE] not in (await look(app, user_id, since=hour_ago)).ids
    assert (await look(app, user_id, since=datetime.now(UTC))).ids == ()
    assert (await look(app, user_id, at_least=101)).ids == ()


async def test_a_job_they_have_settled_does_not_come_up(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    their = {"user_id": user_id, "job_id": ids[PIPELINES]}
    settled = (
        JobFeedback(**their, verdict="good"),
        Application(**their),
        JobRating(**their, position=1, rating="none"),
        ScoutedJob(**their, picked_at=func.now()),
        ScoutedJob(**their, looks=2),
    )
    for row in settled:
        async with app.state.sessionmaker() as session:
            session.add(row)
            await session.commit()
        assert ids[PIPELINES] not in (await look(app, user_id)).ids, row
        await change(app, delete(type(row)))
    # Looked at once, and rated as a possible match: that settles nothing.
    async with app.state.sessionmaker() as session:
        session.add(ScoutedJob(**their))
        session.add(JobRating(**their, position=1, rating="possible"))
        await session.commit()
    assert ids[PIPELINES] in (await look(app, user_id)).ids

    await change(app, update(Preferences).values(excluded_companies=["Acme"]))
    found = await look(app, user_id)
    assert not {ids[PIPELINES], ids[LONG_THERE]} & {*found.ids} and ids[SAUNAS] in found.ids


async def test_two_jobs_from_one_employer_are_enough(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    await change(app, update(Job).values(company_name="Acme"))
    assert len((await look(app, user_id)).ids) == 2
    assert len((await look(app, user_id, most=1)).ids) == 1


# Whose turn it is


async def due(app: FastAPI, now: datetime) -> int:
    async with app.state.sessionmaker() as session:
        queued = await queue_rounds(session, now)
        await session.commit()
    return queued


async def test_a_round_that_is_made_again(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    async with app.state.sessionmaker() as session:

        async def tasks() -> list[tuple[str, str]]:
            there = await session.scalars(select(Task).order_by(Task.id))
            return [(task.status, task.payload["day"]) for task in there]

        today = here(app)
        # It hasn't been made yet, so it comes by itself.
        assert not await make_it_again(session, user_id, today)
        assert await tasks() == []
        await add_round(app, user_id)
        await queue_rounds(session, datetime.combine(today, time(8), ZoneInfo("Europe/Helsinki")))
        await session.execute(update(Task).values(status="done"))
        await session.execute(update(AgentRun).values(created_at=func.now()))
        assert not await make_it_again(session, user_id, today - timedelta(days=1))
        assert await make_it_again(session, user_id, today)
        assert await tasks() == [("queued", today.isoformat())]
        assert await session.scalar(select(func.count()).select_from(AgentRun)) == 0


async def test_a_round_for_everyone_whose_hour_it_is(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    await add_round(app, user_id)
    # 7 in Helsinki is 5 in London, and 4 the day after when the clocks have changed.
    winter = datetime(2026, 12, 23, tzinfo=UTC)
    assert await due(app, winter + timedelta(hours=4, minutes=59)) == 0
    assert await due(app, winter + timedelta(hours=10)) == 0
    assert await due(app, winter + timedelta(hours=9, minutes=59)) == 1
    # Once a day.
    assert await due(app, winter + timedelta(hours=9, minutes=59)) == 0
    assert await due(app, winter + timedelta(days=1, hours=5)) == 1
    async with app.state.sessionmaker() as session:
        [first, _] = await session.scalars(select(Task).order_by(Task.id))
    assert (first.kind, first.payload["day"]) == ("daily_round", "2026-12-23")

    await change(app, update(Preferences).values(timezone="Asia/Tokyo", digest_hour=9))
    assert await due(app, datetime(2026, 12, 25, 0, 30, tzinfo=UTC)) == 1


async def test_the_first_one_comes_when_they_have_said_what_they_look_for(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    ten, in_the_evening = (datetime(2026, 12, 23, hour, tzinfo=UTC) for hour in (8, 19))
    just_now = update(Profile).values(updated_at=ten - timedelta(minutes=2))
    await change(app, just_now, update(Preferences).values(job_titles=[]))

    # They've saved their CV, and they're about to say which jobs they want.
    assert await due(app, ten) == 0
    # They left it at that. The usual hours will do.
    assert await due(app, in_the_evening) == 0
    assert await due(app, ten + timedelta(hours=1)) == 1
    await change(app, delete(Task), update(Preferences).values(job_titles=["Data Engineer"]))
    assert await due(app, in_the_evening) == 1
    assert await due(app, in_the_evening) == 0
    # From then on it's once a day, at their hour.
    await add_round(app, user_id)
    assert await due(app, in_the_evening + timedelta(days=1)) == 0
    assert await due(app, datetime(2026, 12, 25, 5, tzinfo=UTC)) == 1


async def test_when_the_next_one_is(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    helsinki = ZoneInfo("Europe/Helsinki")
    ten = datetime(2026, 12, 23, 10, tzinfo=helsinki)
    today, tomorrow = (datetime(2026, 12, day, 7, tzinfo=helsinki) for day in (23, 24))

    async def coming(now: datetime) -> datetime | None:
        async with app.state.sessionmaker() as session:
            return await next_round(session, user_id, now)

    # The first one begins right away.
    assert await coming(ten + timedelta(hours=9)) is None
    await add_round(app, user_id)
    assert await coming(ten + timedelta(hours=9)) == tomorrow
    assert await coming(today - timedelta(hours=2)) == today
    assert await coming(ten) is None

    assert await due(app, ten) == 1
    await change(app, update(Task).values(run_after=ten))
    assert await coming(ten) is None
    # No model has room before that.
    later = ten + timedelta(minutes=20)
    await change(app, update(Task).values(run_after=later))
    assert await coming(ten) == later
    await change(app, update(Task).values(status="done"))
    assert await coming(ten) == tomorrow


async def test_no_round_for_someone_with_no_use_for_it(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    await add_round(app, user_id)
    seven = datetime(2026, 12, 23, 5, tzinfo=UTC)

    await change(app, update(Preferences).values(digest_enabled=False))
    assert await due(app, seven) == 0
    await change(app, update(Profile).values(last_seen_at=seven - timedelta(days=8)))
    assert await due(app, seven) == 0
    # They read it on the Today page.
    await change(app, update(Profile).values(last_seen_at=seven - timedelta(days=2)))
    assert await due(app, seven) == 1

    await change(app, update(Preferences).values(digest_enabled=True))
    seven += timedelta(days=1)
    # The made-up person of our own checks has no address.
    await change(app, update(Profile).values(email=None))
    assert await due(app, seven) == 0
    await change(app, update(Profile).values(email="mira@example.com"))
    await change(app, delete(ProfileSkill), delete(ProfileItem))
    assert await due(app, seven) == 0


# The round


@respx.mock
async def test_a_round_from_beginning_to_end(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    async with app.state.sessionmaker() as session:
        session.add(Application(user_id=user_id, job_id=ids[FERRIES], stage="applied"))
        session.add(
            JobFeedback(user_id=user_id, job_id=ids[OLD], verdict="bad", reasons=["work", "skills"])
        )
        await session.commit()
    chosen = [(ids[SAUNAS], WHY), (99_999, WHY), (ids[LONG_THERE], "You have Rust. Great fit!")]
    models = respx.post(GROQ).mock(return_value=picks(*chosen))

    made = await go(app, settings, user_id)

    said = json.loads(models.calls[0].request.content)["messages"][1]["content"]
    assert said.startswith("THE PERSON\nLevel: ")
    assert "\n\nTHEY TOOK UP\n- Backend Developer at Acme (applied)\n\n" in said
    turned_down = "THEY TURNED DOWN\n- Senior Backend Engineer at Cargo: another kind of work, "
    assert f"\n\n{turned_down}other skills\n\nJOBS\n\nNew. #" in said
    assert f"Open for a while. #{ids[LONG_THERE]} Data Platform Engineer at Acme" in said

    assert [note.job_id for note in made.notes] == [ids[SAUNAS], ids[LONG_THERE]]
    assert made.text == "1 new job fits you, and 1 that has been open for a while."
    # What it made up isn't there, and our own rules say something true instead.
    [first, second] = made.notes
    assert first.by_model and not second.by_model and "Rust" not in second.text
    async with app.state.sessionmaker() as session:
        run = (await session.scalars(select(AgentRun))).one()
        steps = (await session.scalars(select(AgentStep).order_by(AgentStep.position))).all()
        scouted = {row.job_id: row for row in await session.scalars(select(ScoutedJob))}
    assert (run.scheduled, run.status, run.chat_id) == (True, "done", run.id)
    assert run.answer and run.answer["text"] == made.text and len(run.answer["jobs"]) == 2
    assert run.models == ["gpt-oss-120b on Groq"] and run.input_tokens > 0
    count = len(scouted)
    assert [(step.kind, step.title) for step in steps] == [
        ("search_jobs", "Looked through 5 open jobs"),
        ("read_jobs", f"Read {count} ads"),
        ("pick_jobs", "Picked 2 for you"),
    ]
    assert steps[0].found and steps[0].found.startswith(f"{count} could fit, ")
    assert {job_id for job_id, row in scouted.items() if row.picked_at} == {
        ids[SAUNAS],
        ids[LONG_THERE],
    }

    # Once a day, also when the scheduler asks twice.
    again = await make_round(app.state.sessionmaker, settings, user_id, here(app))
    assert again is None and models.call_count == 1


@respx.mock
async def test_a_day_without_anything_worth_it(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    respx.post(GROQ).mock(return_value=picks())
    made = await go(app, settings, user_id)
    assert (made.text, made.notes) == ("Nothing new fits you today.", ())
    assert made.steps[-1].title == "Picked none this time"

    # After two days on which others were better, or none was, they don't come up again.
    await change(app, delete(AgentRun))
    await go(app, settings, user_id)
    await change(app, delete(AgentRun))
    made = await go(app, settings, user_id)
    assert [step.kind for step in made.steps] == ["search_jobs"]
    assert made.steps[0].found == "Nothing that you haven't seen fits well"


@respx.mock
async def test_when_every_model_is_busy(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    respx.post(GROQ).mock(return_value=BUSY)
    respx.post(CLOUDFLARE).mock(return_value=httpx.Response(500))

    with pytest.raises(TaskError) as caught:
        await go(app, settings, user_id)
    assert caught.value.retryable and caught.value.retry_at
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(AgentRun)) == 0

    # The third time our own rules pick, so there's something to read with the coffee.
    made = await go(app, settings, user_id, attempt=3)
    assert made.notes and not any(note.by_model for note in made.notes)
    assert made.steps[-1].found == "Every model was busy, so our own rules picked."


async def test_someone_without_a_profile(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    await change(app, delete(ProfileSkill), delete(ProfileItem), delete(ProfileLanguage))
    assert await make_round(app.state.sessionmaker, settings, user_id, here(app)) is None
    # Someone who has deleted their account since.
    assert await make_round(app.state.sessionmaker, settings, uuid.uuid4(), here(app)) is None


@respx.mock
async def test_the_scheduler_does_it(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    hour = datetime.now(ZoneInfo("Europe/Helsinki")).hour
    here = update(Profile).values(last_seen_at=func.now())
    await change(app, update(Preferences).values(digest_hour=hour), here, delete(Task))
    respx.post(GROQ).mock(return_value=picks((ids[SAUNAS], WHY)))
    # The boards of the watchlist, and the model behind the scores.
    respx.route().mock(return_value=httpx.Response(404))

    summary = await run_tick(app.state.sessionmaker, settings=settings, budget_seconds=5)

    assert summary.rounds == 1 and summary.done >= 1
    async with app.state.sessionmaker() as session:
        assert (await session.scalars(select(AgentRun))).one().scheduled


@respx.mock
async def test_the_first_round_knows_what_they_have_just_said(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    said = update(Preferences).values(job_titles=["Ferry Engineer"], digest_hour=0)
    await change(app, said, update(Profile).values(last_seen_at=func.now()), delete(Task))
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        if not str(request.url).startswith(EMBEDDINGS):
            asked.append("which jobs")
            return picks((ids[SAUNAS], WHY))
        asked.append("what they mean" if b"Ferry Engineer" in request.content else "ads")
        return vectors_reply(request)

    respx.post(GROQ).mock(side_effect=answer)
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=answer)
    respx.route().mock(return_value=httpx.Response(404))
    await run_tick(app.state.sessionmaker, settings=settings, budget_seconds=5)
    assert asked[:2] == ["what they mean", "which jobs"]


@pytest.mark.parametrize(
    ("new", "older", "says"),
    [
        (0, 0, "Nothing new fits you today."),
        (1, 0, "1 new job fits you."),
        (3, 0, "3 new jobs fit you."),
        (2, 1, "2 new jobs fit you, and 1 that has been open for a while."),
        (1, 2, "1 new job fits you, and 2 that have been open for a while."),
        (0, 1, "Nothing new, but 1 job that has been open for a while fits you."),
        (0, 3, "Nothing new, but 3 jobs that have been open for a while fit you."),
    ],
)
def test_a_round_in_one_sentence(new: int, older: int, says: str) -> None:
    assert sum_up(new, older) == says
