"""What slips on a board, and putting it off."""

import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import delete, func, update

from landswell.applications.nudges import QUIET, Nudge, find_nudges
from landswell.cv.changes import Change, ChangeState, as_json
from landswell.db.models import (
    Application,
    ApplicationCv,
    ApplicationText,
    Interview,
    Job,
    JobFeedback,
    JobRequirements,
    Preferences,
    PutOff,
)
from tests.agent_helpers import FERRIES, PIPELINES, SAUNAS, Opening, set_up
from tests.conftest import TokenFactory, auth

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

DAY = timedelta(days=1)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def me(make_token: TokenFactory, user_id: uuid.UUID) -> dict[str, str]:
    return auth(make_token(user_id=user_id))


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id, PIPELINES, SAUNAS, FERRIES)


def today() -> date:
    return datetime.now(ZoneInfo("Europe/Helsinki")).date()


async def change(app: FastAPI, *statements: Any) -> None:
    async with app.state.sessionmaker() as session:
        for statement in statements:
            await session.execute(statement)
        await session.commit()


async def put(
    app: FastAPI, user_id: uuid.UUID, job_id: int, stage: str = "saved", *, days: int, **more: Any
) -> uuid.UUID:
    """An application that nobody has touched for some days."""
    then = func.now() - days * DAY
    if stage != "saved":
        more = {"applied_on": today() - days * DAY, **more}
    async with app.state.sessionmaker() as session:
        application = Application(
            user_id=user_id, job_id=job_id, stage=stage, moved_at=then, updated_at=then, **more
        )
        session.add(application)
        await session.commit()
        return application.id


async def write(
    app: FastAPI,
    application_id: uuid.UUID,
    *,
    days: int,
    letter: str = "",
    cv: ChangeState | None = None,
) -> None:
    then = func.now() - days * DAY
    async with app.state.sessionmaker() as session:
        if letter:
            approved = then if letter == "approved" else None
            session.add(
                ApplicationText(
                    application_id=application_id, kind="letter", status=letter, body="Dear Acme",
                    approved_at=approved, updated_at=then,
                )
            )  # fmt: skip
        if cv:
            other = Change("a", "headline", before=(), after=("Data engineer",), state=cv)
            changes = [as_json(other)]
            session.add(
                ApplicationCv(application_id=application_id, changes=changes, updated_at=then)
            )
        await session.commit()


async def nudges(app: FastAPI, user_id: uuid.UUID) -> list[Nudge]:
    async with app.state.sessionmaker() as session:
        return await find_nudges(session, user_id)


async def said(app: FastAPI, user_id: uuid.UUID) -> list[tuple[str, str]]:
    return [(each.title, each.text) for each in await nudges(app, user_id)]


async def test_nothing_to_say(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int], me: dict[str, str]
) -> None:
    assert await nudges(app, uuid.uuid4()) == []
    assert await nudges(app, user_id) == []
    await put(app, user_id, ids[PIPELINES], days=9)
    await put(app, user_id, ids[SAUNAS], "applied", days=13)
    await put(app, user_id, ids[FERRIES], "closed", days=99, outcome="rejected")
    assert await nudges(app, user_id) == []


async def test_nobody_answered(app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]) -> None:
    one = await put(app, user_id, ids[SAUNAS], "applied", days=16)
    [found] = await nudges(app, user_id)
    assert (found.kind, found.application_id) == ("follow_up", one)
    assert found.title == "No answer yet from Borealis"
    assert found.text == "You applied for Backend Engineer 16 days ago."
    # They have a plan already.
    await change(app, update(Application).values(next_step="Ask how it's going"))
    assert await nudges(app, user_id) == []


async def test_nothing_planned(app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]) -> None:
    await put(app, user_id, ids[SAUNAS], "interview", days=0)
    assert await nudges(app, user_id) == []
    await change(app, delete(Application))
    await put(app, user_id, ids[SAUNAS], "interview", days=2)
    assert await said(app, user_id) == [
        (
            "What's next with Borealis?",
            "You're at interviews for Backend Engineer, and nothing is planned.",
        )
    ]
    async with app.state.sessionmaker() as session:
        [one] = await find_nudges(session, user_id)
        session.add(PutOff(user_id=user_id, key=one.key, until=func.now() + DAY))
        await session.commit()
    assert await nudges(app, user_id) == []
    # That was about the interview.
    then = func.now() - 2 * DAY
    await change(app, update(Application).values(stage="offer", updated_at=then))
    [(_, text)] = await said(app, user_id)
    assert text == "You have an offer for Backend Engineer. When do they want an answer?"


async def interview(app: FastAPI, application_id: uuid.UUID, *, days: int) -> None:
    """One that was so many days ago, or is so many days ahead."""
    async with app.state.sessionmaker() as session:
        session.add(
            Interview(
                application_id=application_id, name="First call", held_on=today() - days * DAY
            )
        )
        await session.commit()


async def test_after_an_interview(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    application = await put(app, user_id, ids[SAUNAS], "interview", days=9)
    await interview(app, application, days=1)
    assert await said(app, user_id) == [
        (
            "How did it go at Borealis?",
            "Write down what they asked while you remember it, and when you'll hear back.",
        )
    ]
    # Another one is coming, so there's something planned.
    await interview(app, application, days=-3)
    assert await nudges(app, user_id) == []
    await change(app, delete(Interview))
    await interview(app, application, days=6)
    assert await said(app, user_id) == [
        (
            "What's next with Borealis?",
            "Your last interview for Backend Engineer was 6 days ago, and nothing is planned.",
        )
    ]


@pytest.mark.parametrize(
    ("letter", "cv", "days", "says"),
    [
        ("approved", None, 2, "Your letter for Acme is ready to go"),
        ("approved", None, 1, None),
        ("", "accepted", 3, "Your CV for Acme is ready to go"),
        ("approved", "accepted", 3, "Your CV and letter for Acme are ready to go"),
        # They can send the letter with the CV they have.
        ("approved", "open", 3, "Your letter for Acme is ready to go"),
        ("draft", "accepted", 4, None),
        ("draft", "accepted", 5, "Finish your application to Acme"),
        ("draft", None, 6, "Finish your application to Acme"),
        ("", "open", 6, "Finish your application to Acme"),
    ],
)
async def test_letters_and_cvs(
    app: FastAPI,
    user_id: uuid.UUID,
    ids: dict[Opening, int],
    letter: str,
    cv: ChangeState | None,
    days: int,
    says: str | None,
) -> None:
    one = await put(app, user_id, ids[PIPELINES], days=20)
    await write(app, one, days=days, letter=letter, cv=cv)
    assert [title for title, _ in await said(app, user_id)] == ([says] if says else [])


async def test_a_job_that_was_only_saved(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    await put(app, user_id, ids[PIPELINES], days=12)
    assert await said(app, user_id) == [
        ("Still interested in Acme?", "You saved Data Engineer 12 days ago.")
    ]
    this = JobRequirements.job_id == ids[PIPELINES]
    await change(app, update(JobRequirements).where(this).values(closes_on=today()))
    assert len(await nudges(app, user_id)) == 1
    # Too late to do anything about it.
    await change(app, update(JobRequirements).where(this).values(closes_on=today() - DAY))
    assert await nudges(app, user_id) == []


async def test_the_most_pressing_first_and_three_at_most(app: FastAPI, user_id: uuid.UUID) -> None:
    others = [Opening(title, ("SQL",)) for title in ("QA Engineer", "Data Analyst")]
    ids = await set_up(app, user_id, PIPELINES, SAUNAS, FERRIES, *others)
    quality, analyst = ids[others[0]], ids[others[1]]
    await put(app, user_id, ids[PIPELINES], days=30)
    await put(app, user_id, ids[SAUNAS], "applied", days=16)
    await put(app, user_id, ids[FERRIES], "applied", days=20)
    await put(app, user_id, quality, "interview", days=3)
    ready = await put(app, user_id, analyst, days=9)
    await write(app, ready, days=3, letter="approved")
    found = await nudges(app, user_id)
    assert [each.kind for each in found] == ["plan", "send_it", "follow_up"]
    assert "20 days ago" in found[2].text


async def turn_down(app: FastAPI, user_id: uuid.UUID, *ids: int, verdict: str = "bad") -> None:
    async with app.state.sessionmaker() as session:
        session.add_all(JobFeedback(user_id=user_id, job_id=id_, verdict=verdict) for id_ in ids)
        await session.commit()


async def test_an_employer_they_keep_turning_down(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, me: dict[str, str]
) -> None:
    titles = ("Data Analyst", "QA Engineer", "Site Reliability Engineer", "Tech Lead")
    others = [Opening(title, ("SQL",)) for title in titles]
    [one, two, three, last] = (await set_up(app, user_id, *others)).values()
    await turn_down(app, user_id, one, two)
    assert await nudges(app, user_id) == []
    await turn_down(app, user_id, three)
    [found] = await nudges(app, user_id)
    assert (found.kind, found.employer, found.application_id) == ("skip_employer", "Acme", None)
    assert found.title == "You've turned down 3 jobs at Acme"

    # Nothing more would come from them.
    await change(app, update(Job).where(Job.id == last).values(closed_at=func.now()))
    assert await nudges(app, user_id) == []
    await change(app, update(Job).values(closed_at=None))
    # One of their jobs may be right after all.
    await put(app, user_id, last, days=0)
    assert await nudges(app, user_id) == []
    await change(app, delete(Application))
    await turn_down(app, user_id, last, verdict="good")
    assert await nudges(app, user_id) == []
    await change(app, delete(JobFeedback).where(JobFeedback.job_id == last))
    assert len(await nudges(app, user_id)) == 1
    # They said so already.
    await change(app, update(Preferences).values(excluded_companies=["acme"]))
    assert await nudges(app, user_id) == []


async def test_not_now(
    app: FastAPI,
    client: httpx.AsyncClient,
    user_id: uuid.UUID,
    me: dict[str, str],
    ids: dict[Opening, int],
    make_token: TokenFactory,
) -> None:
    one = await put(app, user_id, ids[SAUNAS], "applied", days=16)
    [nudge] = (await client.get("/applications/nudges", headers=me)).json()
    assert nudge == {
        "kind": "follow_up",
        "key": f"follow_up:{one}",
        "title": "No answer yet from Borealis",
        "text": "You applied for Backend Engineer 16 days ago.",
        "application_id": str(one),
        "employer": "Borealis",
    }

    async def off(key: str, who: dict[str, str] = me) -> int:
        answer = await client.put("/applications/nudges/not-now", headers=who, json={"key": key})
        return answer.status_code

    # Someone else's, and one that doesn't exist.
    assert await off(nudge["key"], auth(make_token(user_id=uuid.uuid4()))) == 204
    assert await off("nonsense") == 204 and await off("") == 422
    assert len(await nudges(app, user_id)) == 1

    assert await off(nudge["key"]) == 204 and await off(nudge["key"]) == 204
    assert (await client.get("/applications/nudges", headers=me)).json() == []
    # It comes back after a week.
    await change(app, update(PutOff).values(until=PutOff.until - QUIET["follow_up"]))
    assert len(await nudges(app, user_id)) == 1
