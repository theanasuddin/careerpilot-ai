"""CVs for one job in the API: the changes, what someone says to them, and the finished CV."""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any

import httpx
import pytest
import respx
from docx import Document
from fastapi import FastAPI
from sqlalchemy import delete, func, select, update

from careerpilot.db.models import (
    ApplicationCv,
    DailyUsage,
    InternalSetting,
    Job,
    Preferences,
    Profile,
    ProfileItem,
    ProfileSkill,
)
from careerpilot.reading.skills import catalog
from tests.agent_helpers import Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY, Letters, code
from tests.matching_helpers import SKILLS
from tests.tailor_helpers import tailored

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

# For the person from the matching tests, who has built pipelines in Python and Spark.
ASKS = ("Data pipelines in production", "Python", "Kafka", "Data quality")
JOB = Opening("Data Engineer", ASKS, "Helsinki, Finland")
LINE = "Built pipelines in Python and Spark"
MODELS = "Wrote dbt models"
BETTER = "Built data pipelines in Python and Spark"
TESTED = "Wrote dbt models with data quality tests"
HEADLINE = "Data engineer, Python and Spark"
SUMMARY = "I have built data pipelines in Python and Spark at Some Company since 2023."
# The two lines of the CV as a model gets them.
FIRST, SECOND = 7, 9


@pytest.fixture(autouse=True)
def models() -> Iterator[respx.Route]:
    """What Groq answers. Cloudflare has nothing to say."""
    with respx.mock:
        respx.post(CLOUDFLARE).mock(return_value=BUSY)
        yield respx.post(GROQ).mock(
            return_value=tailored(HEADLINE, [SUMMARY], {FIRST: BETTER, SECOND: TESTED})
        )


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


class Cvs(Letters):
    """The CV for one application, as a signed-in person's browser sees it."""

    async def cv(self, method: str = "GET", path: str = "", **body: Any) -> Any:
        return await self.done(method, f"/applications/{self.application}/cv{path}", **body)

    async def suggest(self) -> Any:
        return (await self.states(f"/applications/{self.application}/cv"))[-1]

    async def on_the_board(self) -> str | None:
        [application] = (await self.done("GET", "/applications"))["items"]
        return application["cv"] and application["cv"]["state"]

    async def say(self, change: Any, state: str) -> Any:
        return await self.cv("PUT", f"/changes/{change['id']}", state=state)

    async def finished(self, style: str = "List Bullet") -> list[str]:
        """The paragraphs of the finished CV that have this style."""
        response = await self.ask("GET", f"/applications/{self.application}/cv/word")
        return [text for name, text in paper(response) if name == style]


@pytest.fixture
async def cvs(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID
) -> Cvs:
    ids = await set_up(app, user_id, JOB)
    cvs = Cvs(client, auth(make_token(user_id=user_id)))
    cvs.application = (await cvs.done("PUT", f"/jobs/{ids[JOB]}/saved"))["id"]
    return cvs


def of(cv: Any, kind: str, was: str | None = None) -> Any:
    """The change of this kind, or to this line."""
    [change] = [
        each
        for each in cv["changes"]
        if each["kind"] == kind and (was is None or each["before"] == [was])
    ]
    return change


def paper(response: httpx.Response) -> list[tuple[str, str]]:
    assert response.status_code == 200, response.text
    document = Document(BytesIO(response.content))
    return [
        ((paragraph.style and paragraph.style.name) or "", paragraph.text)
        for paragraph in document.paragraphs
    ]


def lines(cv: Any) -> list[str]:
    entries = [entry for section in cv["sections"] for entry in section["entries"]]
    return [line["text"] for entry in entries for line in entry["lines"]]


async def test_before_anyone_asks_it_is_the_profile(cvs: Cvs) -> None:
    now = await cvs.cv()
    assert (now["status"], now["changes"], now["open"]) == ("none", [], 0)
    assert (now["left"], now["a_day"], now["can_write"]) == (8, 8, True)
    assert now["gaps"] == ["Apache Kafka", "Data quality"]
    assert now["cv"]["headline"] == {"text": "Data engineer", "change": None}
    assert lines(now["cv"]) == [LINE, MODELS]


async def test_suggestions_come_step_by_step(cvs: Cvs) -> None:
    states = await cvs.states(f"/applications/{cvs.application}/cv")
    assert (states[0]["status"], states[0]["left"]) == ("writing", 7)
    done = states[-1]
    assert (done["status"], done["open"], done["accepted"]) == ("ready", 5, 0)
    assert done["made_by"] == "gpt-oss-120b on Groq"
    assert [step["title"] for step in done["steps"]] == [
        "Read the ad and your CV",
        "Wrote a headline, a summary and 2 clearer lines",
        "Checked 4 new sentences and lines",
    ]
    assert [change["kind"] for change in done["changes"]] == [
        "headline",
        "summary",
        "skills",
        "line",
        "line",
    ]
    better = of(done, "line", LINE)
    assert better["diff"] == [
        {"kind": "same", "text": "Built"},
        {"kind": "new", "text": "data"},
        {"kind": "same", "text": "pipelines in Python and Spark"},
    ]
    assert (better["why"], better["ad"]) == (
        "It names data pipelines, which the ad asks for.",
        [{"text": "Data pipelines in production", "where": "Must have"}],
    )
    # The CV has them in their places, and the finished one doesn't have them yet.
    assert lines(done["cv"]) == [BETTER, TESTED]
    assert await cvs.finished() == [LINE, MODELS]
    assert await cvs.cv() == done


async def test_accepting_and_skipping(cvs: Cvs) -> None:
    assert await cvs.on_the_board() is None
    done = await cvs.suggest()
    assert await cvs.on_the_board() == "open"
    after = await cvs.say(of(done, "line", LINE), "accepted")
    assert (after["open"], after["accepted"]) == (4, 1)
    assert await cvs.finished() == [BETTER, MODELS]
    after = await cvs.say(of(done, "headline"), "skipped")
    assert after["cv"]["headline"]["text"] == "Data engineer"

    # All that's left, but for the one that only they can confirm.
    after = await cvs.cv("POST", "/accept")
    assert (after["open"], after["accepted"]) == (1, 3)
    [doubted] = [change for change in after["changes"] if change["state"] == "open"]
    assert doubted["before"] == [MODELS]
    assert doubted["doubts"] == [
        "Your profile doesn't say \u201cdata quality\u201d. Is that what this was?"
    ]
    application = await cvs.done("GET", f"/applications/{cvs.application}")
    assert [event["kind"] for event in application["events"]] == ["stage"]

    # With the last one settled, the CV is ready, and the history says so.
    after = await cvs.say(doubted, "accepted")
    assert after["open"] == 0
    assert await cvs.on_the_board() == "ready"
    application = await cvs.done("GET", f"/applications/{cvs.application}")
    assert [event["kind"] for event in application["events"]] == ["cv", "stage"]
    assert await cvs.finished() == [BETTER, TESTED]
    texts = await cvs.finished("Normal")
    assert SUMMARY in texts and any("Data pipelines" in text for text in texts)

    after = await cvs.say(doubted, "open")
    assert after["open"] == 1


async def test_asking_again_keeps_what_was_settled(cvs: Cvs, models: respx.Route) -> None:
    done = await cvs.suggest()
    await cvs.say(of(done, "line", LINE), "accepted")
    await cvs.say(of(done, "skills"), "skipped")
    models.mock(return_value=tailored("Pipeline engineer, Spark", [], {FIRST: BETTER}))
    again = await cvs.suggest()
    assert [(change["kind"], change["state"]) for change in again["changes"]] == [
        ("headline", "open"),
        ("skills", "skipped"),
        ("line", "accepted"),
    ]
    assert of(again, "headline")["after"] == ["Pipeline engineer, Spark"]
    question = json.loads(models.calls[-1].request.content)["messages"][1]["content"]
    assert question.endswith(f"SETTLED\nThe line {FIRST} of the CV")


async def test_their_own_words(cvs: Cvs) -> None:
    done = await cvs.suggest()
    mine = "Built data pipelines in Python and Spark for 30 shops"
    after = await cvs.cv("PUT", "/wording", kind="line", line=LINE, text=f" {mine}\n")
    change = of(after, "line", LINE)
    assert (change["after"], change["by_hand"], change["state"]) == ([mine], True, "accepted")
    assert change["id"] == of(done, "line", LINE)["id"] and change["ad"]
    # A line that nobody made a suggestion for would work the same way. An empty one goes.
    after = await cvs.cv("PUT", "/wording", kind="line", line=MODELS, text="")
    assert lines(after["cv"]) == [mine, ""]
    assert await cvs.finished() == [mine]
    # Skipping their own words brings back what the profile says.
    after = await cvs.say(of(after, "line", MODELS), "skipped")
    assert lines(after["cv"]) == [mine, MODELS]
    assert not [change for change in after["changes"] if change["before"] == [MODELS]]
    # So does writing what was there.
    after = await cvs.cv("PUT", "/wording", kind="line", line=LINE, text=LINE)
    assert lines(after["cv"]) == [LINE, MODELS]

    after = await cvs.cv("PUT", "/wording", kind="summary", text="One.\n\nTwo.")
    assert after["cv"]["summary"]["text"] == "One.\n\nTwo."
    gone = await cvs.ask(
        "PUT", f"/applications/{cvs.application}/cv/wording", kind="line", line="No.", text="Yes."
    )
    assert code(gone) == (409, "changed")


async def test_leaving_out_an_entry(cvs: Cvs) -> None:
    [job, *_] = (await cvs.cv())["cv"]["sections"][0]["entries"]
    after = await cvs.cv("PUT", f"/entries/{job['key']}", left_out=True)
    assert (after["status"], after["accepted"]) == ("ready", 1)
    assert after["cv"]["sections"][0]["entries"][0]["left_out"] == of(after, "left_out")["id"]
    assert await cvs.finished() == [MODELS]
    after = await cvs.cv("PUT", f"/entries/{job['key']}", left_out=False)
    assert after["changes"] == []
    path = f"/applications/{cvs.application}/cv/entries/nothing"
    assert code(await cvs.ask("PUT", path, left_out=True)) == (409, "changed")


async def test_keeping_an_entry_off_every_cv(cvs: Cvs, app: FastAPI, user_id: uuid.UUID) -> None:
    async def changed() -> Any:
        async with app.state.sessionmaker() as session:
            return await session.scalar(select(Profile.updated_at))

    async def general() -> str:
        return "\n".join(text for _, text in paper(await cvs.ask("GET", "/profile/cv/word")))

    at = await changed()
    [_, first_job] = (await cvs.cv())["cv"]["sections"][0]["entries"]
    key, title = first_job["key"], first_job["title"]
    profile = await cvs.done("PUT", "/profile/cv/entries", keys=[key], left_out=True)
    jobs = [each for each in profile["items"] if each["kind"] == "experience"]
    assert [job["on_cv"] for job in jobs] == [True, False] and jobs[1]["key"] == key
    assert MODELS not in await general() and MODELS not in await cvs.finished()
    # The page for this job says what else there is.
    now = await cvs.cv()
    assert now["cv"]["not_on_it"] == [{"key": key, "name": title}]
    assert (len(now["cv"]["sections"][0]["entries"]), now["changes"]) == (1, [])
    # It says nothing new about how well a job fits.
    assert await changed() == at
    # Another title doesn't bring it back.
    renamed = [jobs[0], jobs[1] | {"title": "Junior data engineer"}]
    saved = await cvs.done("PUT", "/profile/items/experience", items=renamed)
    jobs = [each for each in saved["items"] if each["kind"] == "experience"]
    assert [job["on_cv"] for job in jobs] == [True, False]

    # On the CV for one job, and on no other.
    [other] = (await cvs.cv())["cv"]["not_on_it"]
    after = await cvs.cv("PUT", f"/entries/{other['key']}", left_out=False)
    put_on = of(after, "put_on")
    assert (put_on["state"], put_on["by_hand"], after["accepted"]) == ("accepted", True, 1)
    assert after["cv"]["sections"][0]["entries"][1]["put_on"] == put_on["id"]
    assert after["cv"]["not_on_it"] == []
    assert MODELS in await cvs.finished() and MODELS not in await general()
    after = await cvs.cv("PUT", f"/entries/{other['key']}", left_out=True)
    assert (after["changes"], after["cv"]["not_on_it"]) == ([], [other])

    # And back on all of them.
    await cvs.done("PUT", "/profile/cv/entries", keys=[other["key"]], left_out=False)
    assert MODELS in await general() and MODELS in await cvs.finished()
    answer = await cvs.ask("PUT", "/profile/cv/entries", keys=["nothing"], left_out=True)
    assert code(answer) == (404, "not_found")


async def test_keeping_a_section_of_their_own_off_every_cv(cvs: Cvs) -> None:
    referees = {"heading": "References", "lines": ["Anna Virtanen, Kuura Oy"]}
    saved = await cvs.done("PUT", "/profile/sections", sections=[referees])
    [own] = saved["own_sections"]
    assert own == referees | {"on_cv": True, "key": own["key"]}
    after = await cvs.done("PUT", "/profile/cv/entries", keys=[own["key"]], left_out=True)
    assert after["own_sections"] == [own | {"on_cv": False}]
    assert "References" not in await cvs.finished("Heading 1")
    await cvs.cv("PUT", f"/entries/{own['key']}", left_out=False)
    assert (await cvs.finished("Heading 1"))[-1] == "References"


async def test_leaving_out_a_section_of_their_own(cvs: Cvs) -> None:
    radios = {"heading": "Interests", "lines": ["Old radios"]}
    referees = {"heading": "References", "lines": ["Anna Virtanen, Kuura Oy", "Pekka Korhonen"]}
    await cvs.done("PUT", "/profile/sections", sections=[radios, referees])
    cv = (await cvs.cv())["cv"]
    assert [(own["heading"], own["left_out"]) for own in cv["own_sections"]] == [
        ("Interests", None),
        ("References", None),
    ]
    assert cv["own_sections"][1]["lines"] == referees["lines"]
    interests, references = cv["own_sections"]

    after = await cvs.cv("PUT", f"/entries/{references['key']}", left_out=True)
    change = of(after, "left_out")
    assert (change["before"], after["accepted"]) == (["References"], 1)
    assert [own["left_out"] for own in after["cv"]["own_sections"]] == [None, change["id"]]
    assert (await cvs.finished("Heading 1"))[-1] == "Interests"
    # The general CV still has both.
    general = paper(await cvs.ask("GET", "/profile/cv/word"))
    assert ("Heading 1", "References") in general

    await cvs.cv("PUT", f"/entries/{references['key']}", left_out=False)
    assert (await cvs.finished("Heading 1"))[-2:] == ["Interests", "References"]

    # One that's gone from the profile is gone from here, and nothing hangs on it.
    await cvs.cv("PUT", f"/entries/{interests['key']}", left_out=True)
    await cvs.done("PUT", "/profile/sections", sections=[referees])
    now = await cvs.cv()
    assert [own["heading"] for own in now["cv"]["own_sections"]] == ["References"]
    assert now["changes"] == []


async def test_starting_over(cvs: Cvs) -> None:
    await cvs.suggest()
    after = await cvs.cv("DELETE")
    assert (after["status"], after["changes"], lines(after["cv"])) == ("none", [], [LINE, MODELS])
    # Nothing happened on the board either, so taking the job off it doesn't lose anything.
    [application] = (await cvs.done("GET", "/applications"))["items"]
    assert not application["started"]


async def test_busy_models_leave_what_the_rules_found(cvs: Cvs, models: respx.Route) -> None:
    await cvs.suggest()
    models.mock(return_value=BUSY)
    busy = await cvs.suggest()
    assert (busy["status"], busy["problem"], busy["left"]) == ("ready", "models_busy", 7)
    assert busy["retry_at"] is not None
    # The texts from the last time are still there.
    assert [change["kind"] for change in busy["changes"]] == [
        "headline",
        "summary",
        "skills",
        "line",
        "line",
    ]


async def test_a_cv_in_finnish_keeps_its_wording(
    cvs: Cvs, app: FastAPI, models: respx.Route
) -> None:
    """The models write English. What to put first doesn't depend on that."""
    assert (await cvs.cv())["new_wordings"] is True
    async with app.state.sessionmaker() as session:
        lines = ["Rakensin raportit myynnin kanssa", "Siirsin putket Pythonilla ja Sparkilla"]
        await session.execute(update(ProfileItem).values(title="Kehittäjä", highlights=lines))
        await session.execute(update(Profile).values(headline="Datainsinööri"))
        await session.commit()
    done = await cvs.suggest()
    assert (done["new_wordings"], done["status"], done["problem"]) == (False, "ready", None)
    assert [change["kind"] for change in done["changes"]] == ["skills"]
    assert done["steps"][-1]["title"] == "Left your wording alone"
    assert not models.called


async def test_what_cannot_be_done_now(
    cvs: Cvs, app: FastAPI, user_id: uuid.UUID, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    done = await cvs.suggest()
    path = f"/applications/{cvs.application}/cv"
    assert code(await cvs.ask("PUT", f"{path}/changes/gone", state="accepted")) == (409, "changed")
    someone_else = Cvs(client, auth(make_token(user_id=uuid.uuid4())))
    assert code(await someone_else.ask("GET", path)) == (404, "not_found")
    assert code(await someone_else.ask("GET", f"{path}/word")) == (404, "not_found")

    async def make_it(**values: Any) -> None:
        async with app.state.sessionmaker() as session:
            await session.execute(update(ApplicationCv).values(**values))
            await session.commit()

    await make_it(status="writing", updated_at=datetime.now(UTC))
    assert code(await cvs.ask("POST", path)) == (409, "still_writing")
    change = f"{path}/changes/{done['changes'][0]['id']}"
    assert code(await cvs.ask("PUT", change, state="accepted")) == (409, "still_writing")
    # The server that was writing has stopped long ago.
    await make_it(updated_at=datetime.now(UTC) - timedelta(minutes=5))
    now = await cvs.cv()
    assert (now["status"], now["problem"], now["left"]) == ("ready", "broke_off", 8)

    async with app.state.sessionmaker() as session:
        await session.execute(update(DailyUsage).values(used=8))
        await session.commit()
    assert code(await cvs.ask("POST", path)) == (429, "daily_limit")

    async with app.state.sessionmaker() as session:
        await session.execute(delete(ProfileItem).where(ProfileItem.user_id == user_id))
        await session.commit()
    assert not (await cvs.cv())["can_write"]
    assert code(await cvs.ask("POST", path)) == (409, "empty_profile")


async def test_a_suggestion_for_a_line_that_changed_does_not_wait_forever(
    cvs: Cvs, app: FastAPI, user_id: uuid.UUID
) -> None:
    done = await cvs.suggest()
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(ProfileItem)
            .where(ProfileItem.user_id == user_id, ProfileItem.title == "Junior Data Engineer")
            .values(highlights=["Wrote dbt models for the finance team"])
        )
        await session.commit()
    now = await cvs.cv()
    assert (now["open"], len(now["changes"])) == (4, 4)
    for change in now["changes"]:
        now = await cvs.say(change, "accepted")
    assert now["open"] == 0
    application = await cvs.done("GET", f"/applications/{cvs.application}")
    assert application["events"][0]["kind"] == "cv"
    async with app.state.sessionmaker() as session:
        row = await session.scalar(select(ApplicationCv))
        assert row and of(done, "line", MODELS)["id"] not in [each["id"] for each in row.changes]


async def test_the_board_asks_for_a_look_only_when_there_is_something_to_see(cvs: Cvs) -> None:
    done = await cvs.suggest()
    last = of(done, "line", MODELS)
    for change in done["changes"]:
        if change != last:
            await cvs.say(change, "accepted")
    assert await cvs.on_the_board() == "open"
    # The job goes off the CV, and the last suggestion with it.
    [_, first_job] = done["cv"]["sections"][0]["entries"]
    await cvs.done("PUT", "/profile/cv/entries", keys=[first_job["key"]], left_out=True)
    assert (await cvs.cv())["open"] == 0
    assert await cvs.on_the_board() == "ready"


# On paper


async def test_the_cv_as_a_word_file(cvs: Cvs, app: FastAPI, user_id: uuid.UUID) -> None:
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(Profile)
            .where(Profile.user_id == user_id)
            .values(email="test@example.com", links=["https://github.com/someone"])
        )
        await session.commit()
    done = await cvs.suggest()
    await cvs.say(of(done, "headline"), "accepted")
    await cvs.say(of(done, "line", LINE), "accepted")

    response = await cvs.ask("GET", f"/applications/{cvs.application}/cv/word")
    assert response.headers["content-disposition"].endswith(
        "''Test%20Person%2C%20CV%2C%20Acme.docx"
    )
    assert paper(response) == [
        ("Normal", "Test Person"),
        ("Normal", HEADLINE),
        ("Normal", "Helsinki, Finland  |  test@example.com  |  github.com/someone"),
        ("Heading 1", "Skills"),
        ("Normal", "Programming: Python, SQL"),
        ("Normal", "Data: Apache Spark, Apache Airflow, dbt"),
        ("Normal", "Cloud and DevOps: AWS, Docker"),
        ("Normal", "Languages: English (C1), Finnish (A2)"),
        ("Heading 1", "Work experience"),
        ("Normal", "Data Engineer\tJan 2023 \u2013 Present"),
        ("Normal", "Some Company"),
        ("List Bullet", BETTER),
        ("Normal", "Junior Data Engineer\tJan 2021 \u2013 Dec 2022"),
        ("Normal", "Some Company"),
        ("List Bullet", MODELS),
        ("Heading 1", "Education"),
        ("Normal", "MSc in Computer Science\t2018 \u2013 2020"),
        ("Normal", "Some Company"),
    ]
    general = await cvs.ask("GET", "/profile/cv/word")
    assert general.headers["content-disposition"].endswith("''Test%20Person%2C%20CV.docx")
    assert ("Normal", "Data engineer") in paper(general)
    assert ("List Bullet", LINE) in paper(general)


async def test_how_many_pages_it_takes(cvs: Cvs, app: FastAPI, user_id: uuid.UUID) -> None:
    assert await cvs.cv(path="/length") == {"pages": 1, "at_most": None}
    async with app.state.sessionmaker() as session:
        session.add_all(
            ProfileItem(
                user_id=user_id,
                kind="experience",
                position=place,
                title=f"Developer {place}",
                start_date=f"{2020 - place}-01",
                end_date=f"{2020 - place}-12",
                highlights=[f"Built part {part} of it." for part in range(12)],
            )
            for place in range(8)
        )
        await session.commit()
    assert await cvs.cv(path="/length") == {"pages": 3, "at_most": None}
    await cvs.done("PUT", "/design", pages=1)
    assert await cvs.cv(path="/length") == {"pages": 3, "at_most": 1}

    # The first two jobs are the ones they had before.
    [experience, *_] = (await cvs.cv())["cv"]["sections"]
    for entry in experience["entries"][4:]:
        await cvs.cv("PUT", f"/entries/{entry['key']}", left_out=True)
    assert await cvs.cv(path="/length") == {"pages": 1, "at_most": 1}


async def test_only_the_best_skills(cvs: Cvs, app: FastAPI, user_id: uuid.UUID) -> None:
    known = [skill for skill in catalog().skills.values() if skill.slug != "apache-kafka"]
    async with app.state.sessionmaker() as session:
        await session.execute(delete(ProfileSkill).where(ProfileSkill.user_id == user_id))
        session.add_all(
            ProfileSkill(user_id=user_id, position=place, slug=skill.slug, name=skill.name)
            for place, skill in enumerate([*known[:40], catalog().skills["apache-kafka"]])
        )
        await session.commit()
    assert (await cvs.done("GET", "/design"))["skills"] == 41
    before = await cvs.cv()
    assert (len(before["cv"]["skills"]), before["skills_left_out"]) == (41, 0)

    await cvs.done("PUT", "/design", most_skills=20)
    now = await cvs.cv()
    assert (len(now["cv"]["skills"]), now["skills_left_out"]) == (20, 21)
    # The ad asks for it, so it stays, although it's the last one on the list.
    assert now["cv"]["skills"][-1] == "Apache Kafka"
    [general] = [text for text in await cvs.finished("Normal") if "Apache Kafka" in text]
    assert general


# What people notice


async def test_what_people_notice(cvs: Cvs, app: FastAPI, user_id: uuid.UUID) -> None:
    async def noticed() -> dict[str, bool]:
        found = await cvs.done("GET", "/profile/cv/noticed")
        return {notice["key"]: notice["left"] for notice in found["notices"]}

    async def changed() -> Any:
        async with app.state.sessionmaker() as session:
            return await session.scalar(select(Preferences.updated_at))

    before, at = await noticed(), await changed()
    assert before["phone"] is False
    left = {"key": "phone", "left": True}
    assert (await cvs.ask("PUT", "/profile/cv/noticed", **left)).status_code == 204
    await cvs.ask("PUT", "/profile/cv/noticed", **left)
    assert await noticed() == before | {"phone": True}
    # No score depends on it.
    assert await changed() == at
    await cvs.ask("PUT", "/profile/cv/noticed", key="phone", left=False)
    assert await noticed() == before

    # Whatever they add is gone from the list.
    await cvs.done("PUT", "/me/profile", full_name="Test Person", phone="+358 40 555 0100")
    assert "phone" not in await noticed()
    async with app.state.sessionmaker() as session:
        for table in (ProfileItem, ProfileSkill):
            await session.execute(delete(table).where(table.user_id == user_id))
        await session.commit()
    # There's no CV to look at yet.
    assert await noticed() == {}


async def test_putting_a_typo_right(cvs: Cvs, app: FastAPI, user_id: uuid.UUID) -> None:
    async with app.state.sessionmaker() as session:
        summary = "I build data pipelines, and I recieved a prize for one of them."
        await session.execute(update(Profile).values(headline="Data enginer", summary=summary))
        job = await session.scalar(select(ProfileItem).where(ProfileItem.title == "Data Engineer"))
        job.highlights = [LINE, "Recieved 2,000 orders a day, and recieved a prize"]
        skill = ProfileSkill(user_id=user_id, position=20, slug="pyhton", name="Pyhton")
        session.add(skill)
        await session.commit()
        before = await session.scalar(select(Profile.updated_at))

    async def typos() -> dict[str, list[str]]:
        found = await cvs.done("GET", "/profile/cv/noticed")
        return {each["word"]: each["meant"] for each in found["notices"] if each["word"]}

    async def correct(word: str, meant: str) -> httpx.Response:
        return await cvs.ask("POST", "/profile/cv/noticed/correct", word=word, meant=meant)

    all_of_them = {"enginer": ["engineer"], "recieved": ["received"], "Pyhton": ["Python"]}
    assert await typos() == all_of_them
    # What we wouldn't take it for is an edit, and there's a form for that.
    assert code(await correct("recieved", "sent")) == (404, "not_found")

    now = (await correct("recieved", "received")).json()
    assert now["summary"] == summary.replace("recieved", "received")
    points = next(each for each in now["items"] if each["title"] == "Data Engineer")["highlights"]
    assert points == [LINE, "Received 2,000 orders a day, and received a prize"]
    assert await typos() == {"enginer": ["engineer"], "Pyhton": ["Python"]}
    assert code(await correct("recieved", "received")) == (404, "not_found")
    # The right one was among their skills already.
    skills = [skill["name"] for skill in (await correct("Pyhton", "Python")).json()["skills"]]
    assert len(skills) == len(SKILLS) and skills.count("Python") == 1
    # Their matches can be different now.
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(Profile.updated_at)) > before


# The check with real models, on a made-up person


async def test_checking_a_cv(
    client: httpx.AsyncClient, app: FastAPI, cvs: Cvs, models: respx.Route
) -> None:
    async with app.state.sessionmaker() as session:
        await session.execute(update(Job).values(language="en"))
        await session.commit()
        secret = await session.scalar(
            select(InternalSetting.value).where(InternalSetting.key == "tick_secret")
        )
    headers = {"X-Tick-Secret": secret or ""}
    headline = "Software developer, Python and FastAPI"
    claim = "I have led nine people since 2024."
    models.mock(side_effect=[tailored(headline, [claim], {}), model_reply({"wordings": []})])
    assert (await client.post("/internal/check-cv", json={})).status_code == 403
    response = await client.post("/internal/check-cv", json={}, headers=headers)

    found = response.json()
    assert (response.status_code, found["job"]) == (200, "Data Engineer, Acme")
    assert found["changes"][0] == {
        "kind": "headline",
        "before": ["Backend developer"],
        "after": [headline],
        "why": "It names Python, which the ad asks for.",
    }
    # What isn't true about them is out, and the steps tell why.
    assert not [change for change in found["changes"] if change["kind"] == "summary"]
    assert found["steps"][-1]["changes"][0]["was"] == claim
    assert "Apache Kafka" in found["gaps"] and found["tokens"] > 0
    nobody = await client.post("/internal/check-cv", json={"job_id": 0}, headers=headers)
    assert nobody.status_code == 404
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Profile)) == 1
