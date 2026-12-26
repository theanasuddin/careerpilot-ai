"""What the agent can look up, what it hears back, and what it may ask to change."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from landswell.agent.changes import Proposal, changed_title
from landswell.agent.desk import Desk
from landswell.agent.tools import TOOLS, best_to_learn, propose
from landswell.applications import board
from landswell.db.models import Application, Job, Profile
from landswell.insights.market import Gap
from tests.agent_helpers import (
    BERLIN,
    FERRIES,
    FINNISH,
    OLD,
    OPENINGS,
    PIPELINES,
    SALES,
    SAUNAS,
    Opening,
    call,
    desk_of,
    last_day,
    set_up,
)
from tests.matching_helpers import add_empty_person

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id)


@pytest.fixture
async def desk(app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]) -> Desk:
    return await desk_of(app, user_id)


def rows(said: str) -> list[str]:
    return [line for line in said.splitlines() if line[:1].isdigit() and " | " in line]


# Searching


async def test_a_search_shows_the_model_a_table_and_the_person_a_step(
    desk: Desk, ids: dict[Opening, int]
) -> None:
    said = await call(
        desk, "search_jobs", why="Start with **backend** jobs in Tampere",
        work="backend jobs", places=["Tampere"], without_finnish=True,
    )  # fmt: skip

    # The remote one is there too, and both the model and the person can tell.
    found = "3 jobs, 1 strong and 2 possible. 2 in Tampere, 1 remote"
    assert said.startswith(f"{found}. Rows 1 to 3:\nid | title | employer | place | listed | fit")
    assert rows(said)[0] == (
        f"{ids[SAUNAS]} | Backend Engineer | Borealis | Finland (remote) | 3 days | 75 | Kubernetes"
    )
    [step] = desk.steps.all
    assert (step.kind, step.status, step.found) == ("search_jobs", "done", found)
    assert step.title == "Looked for backend jobs in Tampere that don't need Finnish"
    assert step.why == "Start with backend jobs in Tampere"
    assert step.jobs == desk.last_found == [ids[SAUNAS], ids[FERRIES], ids[OLD]]
    assert set(desk.seen) == set(step.jobs)


@pytest.mark.parametrize(
    ("wanted", "found"),
    [
        ({"work": "Backend Developer", "places": ["Tampere"]}, {SAUNAS, FERRIES, FINNISH, OLD}),
        ({"work": "backend", "places": ["Finland"], "listed_within_days": 30, "remote_only": True},
         {SAUNAS}),
        ({"work": "data", "places": ["anywhere"], "at_least": "strong"}, {PIPELINES, BERLIN}),
        ({"skills": ["kubernetes", "Go"], "places": ["Tampere"]}, {OLD}),
        ({"about": "ferry line", "places": ["Germany"]}, {BERLIN}),
        ({"employers": ["Borealis"]}, {SAUNAS}),
        # Their own places: Helsinki, and remote work in Finland.
        ({}, {PIPELINES, SAUNAS, SALES}),
        ({"skills": None, "places": None, "at_least": None, "skip": None, "newest_first": None},
         {PIPELINES, SAUNAS, SALES}),
    ],
)  # fmt: skip
async def test_what_a_search_finds(
    desk: Desk, ids: dict[Opening, int], wanted: dict[str, Any], found: set[Opening]
) -> None:
    await call(desk, "search_jobs", **wanted)
    assert set(desk.last_found) == {ids[opening] for opening in found}
    assert not desk.wrong_calls


@pytest.mark.parametrize(
    ("wanted", "hint"),
    [
        ({"work": "backend", "places": ["Tampere"], "listed_within_days": 30},
         "Without listed_within_days there are 4."),
        ({"work": "data engineer", "places": ["Tampere"]}, "With places Finland there is 1."),
        ({"work": "data", "at_least": "strong"}, "With places anywhere there are 2."),
        ({"work": "sales", "at_least": "strong"}, "With at_least weak there is 1."),
        ({"employers": ["Cargo"]}, "With places anywhere there are 2."),
        ({"employers": ["Nokia"]}, "We may not follow this employer."),
        ({"work": "chef", "places": ["Oulu"]}, "Try another word for the work, or fewer skills."),
        ({"work": "backend", "places": ["Atlantis"]}, "I don't know the place Atlantis"),
    ],
)  # fmt: skip
async def test_a_search_that_finds_little_says_what_would_help(
    desk: Desk, wanted: dict[str, Any], hint: str
) -> None:
    assert hint in await call(desk, "search_jobs", **wanted)


async def test_the_same_search_again(desk: Desk) -> None:
    wanted = {"work": "backend", "places": ["Tampere"]}
    first = await call(desk, "search_jobs", **wanted)
    again = await call(desk, "search_jobs", **wanted)

    assert again.startswith("You did this search already.")
    # The person doesn't have to watch it twice.
    assert len(desk.steps.all) == 1
    assert desk.wrong_calls == ["A second time: backend jobs in Tampere"]
    # Other words that bring up the same rows: the model has the table already.
    other = await call(desk, "search_jobs", **wanted, about="ferry")
    assert other.endswith(
        "The same rows as in a search before. "
        "Read the ads you may recommend, look for something else, or answer."
    )
    assert len(desk.steps.all) == 2 and len(other) < len(first)


async def test_the_same_search_again_when_it_found_nothing(desk: Desk) -> None:
    assert "No open jobs match." in await call(desk, "search_jobs", work="chef")
    assert (await call(desk, "search_jobs", work="chef")).startswith("You did this search already.")


async def test_past_the_last_row(desk: Desk) -> None:
    await call(desk, "search_jobs", work="backend", places=["Tampere"])
    said = await call(desk, "search_jobs", work="backend", places=["Tampere"], skip=12)

    assert said.startswith("There are no more rows.")
    step = desk.steps.all[-1]
    assert (step.title, step.found) == (
        "Looked for more backend jobs in Tampere", "No more of them",
    )  # fmt: skip
    # What the earlier search found still counts, should the run end early.
    assert desk.last_found


async def test_a_call_with_something_wrong_in_it(desk: Desk) -> None:
    said = await call(desk, "search_jobs", work="backend", places=7)

    assert said.startswith("That call has something wrong in it.")
    assert not desk.steps.all
    assert len(desk.wrong_calls) == 1


async def test_one_employer_does_not_fill_the_table(app: FastAPI, user_id: uuid.UUID) -> None:
    many = [Opening(f"Data Engineer, team {n}", ("Python", "SQL"), "Helsinki, Finland")
            for n in range(1, 6)]  # fmt: skip
    ids = await set_up(app, user_id, *many, SAUNAS)
    desk = await desk_of(app, user_id)

    said = await call(desk, "search_jobs")
    assert said.startswith("6 jobs")
    assert len(rows(said)) == 4 and ids[SAUNAS] in desk.last_found
    assert "Acme has 2 more. To see those, search with employers Acme." in said
    # Someone who asks for that employer wants to see them all.
    assert len(rows(await call(desk, "search_jobs", employers=["acme"]))) == 5


async def test_a_search_says_when_nothing_in_it_is_new(desk: Desk) -> None:
    said = await call(desk, "search_jobs", work="backend", places=["Tampere"])
    assert "None of these is new" not in said
    said = await call(desk, "search_jobs", skills=["Go"], places=["Tampere"])
    assert "None of these is new: the last 30 days brought nothing like this." in said


async def test_hidden_employers_and_jobs_that_were_turned_down(
    app: FastAPI, user_id: uuid.UUID
) -> None:
    ids = await set_up(app, user_id, excluded_companies=["Cargo"])
    desk = await desk_of(app, user_id)
    await call(desk, "search_jobs", work="backend", places=["Tampere"])
    assert set(desk.last_found) == {ids[FERRIES], ids[SAUNAS]}
    # Unless they ask for that employer by name.
    await call(desk, "search_jobs", employers=["Cargo"], places=["Tampere"])
    assert set(desk.last_found) == {ids[FINNISH], ids[OLD]}


async def test_the_last_day_to_apply(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    await last_day(app, ids[SAUNAS], 1)
    await last_day(app, ids[FERRIES], -1)
    desk = await desk_of(app, user_id)
    said = await call(desk, "search_jobs", work="backend", places=["Tampere"])

    # Nobody can apply to that one any more, even though the ad is still up.
    assert ids[FERRIES] not in desk.last_found
    assert rows(said)[0].endswith(" | applications close tomorrow")
    said = await call(desk, "read_jobs", ids=[ids[SAUNAS], ids[FERRIES]])
    assert "Listed 3 days ago. Applications close tomorrow." in said
    assert "Listed 5 days ago. Applications closed on " in said


# Reading


async def test_reading_ads(desk: Desk, ids: dict[Opening, int]) -> None:
    said = await call(desk, "read_jobs", ids=[ids[SAUNAS], ids[PIPELINES], 999_999, ids[SAUNAS]])

    first, second, reminder = said.split("\n\n")
    assert first.splitlines()[0] == (
        f"#{ids[SAUNAS]} Backend Engineer at Borealis. Finland (remote). Listed 3 days ago."
    )
    assert "Fit 75 (strong): skills 20/35" in first
    assert "+ Python [you: Python: Built pipelines in Python and Spark" in first
    assert "~ Kubernetes [you: Kubernetes: not on your profile, but you know Docker]" in first
    assert "The work: Keep the booking service of a ferry line running" in first
    assert second.startswith(f"#{ids[PIPELINES]} Data Engineer at Acme.")
    assert reminder.startswith("(In your answer, first one to three sentences")
    assert desk.read == [ids[SAUNAS], ids[PIPELINES]] and set(desk.seen) == set(desk.read)
    assert desk.told == [f"{first}\n\n{second}"]
    [step] = desk.steps.all
    assert (step.title, step.jobs) == ("Read 3 ads", desk.read)


async def test_what_holds_a_job_down(desk: Desk, ids: dict[Opening, int]) -> None:
    said = await call(desk, "read_jobs", ids=[ids[FINNISH]])
    assert "Held down: Blocked by language (Finnish)" in said
    assert "- Fluent Finnish" in said


async def test_too_many_ads_at_once_and_ads_that_are_gone(
    app: FastAPI, desk: Desk, ids: dict[Opening, int]
) -> None:
    assert len(OPENINGS) == 7
    said = await call(desk, "read_jobs", ids=list(ids.values()))
    assert "\n\n2 more not read: at most 5 at once.\n\n" in said
    assert len(desk.read) == 5

    async with app.state.sessionmaker() as session:
        await session.execute(update(Job).values(closed_at=datetime.now(UTC)))
        await session.commit()
    said = await call(desk, "read_jobs", ids=[ids[FERRIES]])
    assert said == "None of these are open jobs. Use ids from search_jobs."
    assert desk.steps.all[-1].found == "Not open any more"


async def test_reading_the_profile(desk: Desk) -> None:
    said = await call(desk, "read_profile")
    assert said.splitlines()[:2] == [
        "Data Engineer, Some Company (since January 2023)",
        "Data Engineer, Some Company: Built pipelines in Python and Spark",
    ]
    assert "Languages: English C1, Finnish A2" in said
    # Nothing that says who it is.
    assert "Test Person" not in said
    assert not any(line.endswith(": ") for line in said.splitlines())


async def test_what_they_told_about_themselves(
    app: FastAPI, desk: Desk, user_id: uuid.UUID
) -> None:
    story = "I like it when a report opens before the coffee is done. I'd like 4,200 euros a month."
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(Profile)
            .where(Profile.user_id == user_id)
            .values(stories=[{"topic": "enjoys", "text": story}])
        )
        await session.commit()
    said = await call(desk, "read_profile")
    likes = "Likes about the work: I like it when a report opens before the coffee is done."
    assert said.splitlines()[-1] == likes
    # Pay is nothing for a model.
    assert "4,200" not in said
    # Its answer may say so.
    assert likes in desk.told


async def test_skills_worth_learning(app: FastAPI, user_id: uuid.UUID) -> None:
    streams = Opening("Data Engineer", ("Kafka", "Scala", "Python"), "Helsinki, Finland")
    more = Opening("Data Engineer, streaming", ("Kafka", "Python", "SQL"), "Helsinki, Finland")
    await set_up(app, user_id, streams, more, SALES)
    desk = await desk_of(app, user_id)

    said = await call(desk, "skill_gaps", work="data")
    lines = said.splitlines()
    assert lines[1] == (
        "Apache Kafka would bring the most: 1 more strong match. "
        "It's also asked for most, by 2 jobs."
    )
    assert lines[2] == "skill | jobs that ask for it | more strong matches if they knew it"
    # Only one of the ads asks for Scala.
    assert lines[3:] == ["Apache Kafka | 2 | 1"]
    assert lines[0] == "2 jobs, 1 of them a strong match now."
    assert desk.steps.all[0].found == lines[0].rstrip(".")
    assert (await call(desk, "skill_gaps", places=["Atlantis"])).startswith(
        "I don't know the place"
    )
    # An empty shelf of ads says so.
    assert (await call(desk, "skill_gaps", work="chef")).startswith("No open jobs match.")
    assert desk.steps.all[-1].found == "No jobs to compare with"


async def test_a_line_of_work_is_no_skill_to_learn(app: FastAPI, user_id: uuid.UUID) -> None:
    asks = ("Data engineering", "Data science", "Kafka", "Python")
    await set_up(app, user_id, Opening("Data Engineer", asks, "Helsinki, Finland"))
    said = await call(await desk_of(app, user_id), "skill_gaps", work="data")

    assert "Apache Kafka | 1 | " in said
    assert "Data science" not in said and "Data engineering" not in said


async def test_someone_without_a_profile(app: FastAPI, user_id: uuid.UUID) -> None:
    await set_up(app, uuid.uuid4())
    async with app.state.sessionmaker() as session:
        await add_empty_person(session, user_id)
    desk = await desk_of(app, user_id)

    said = await call(desk, "search_jobs", work="data engineer", at_least="strong")
    assert "| ? |" in rows(said)[0]
    assert "nothing to compare" in await call(desk, "skill_gaps")
    assert "They can upload a CV" in await call(desk, "read_profile")


# What needs a yes


@pytest.mark.parametrize(
    ("gaps", "said"),
    [
        ((("Rust", 3, 2), ("Go", 9, 1)),
         "Rust would bring the most: 2 more strong matches. Go is asked for most, by 9 jobs."),
        ((("Go", 9, 0), ("Rust", 1, 0)),
         "None of these skills alone would make more jobs a strong match. "
         "Go is asked for most, by 9 jobs."),
    ],
)  # fmt: skip
def test_the_best_skill_to_learn_in_words(gaps: Any, said: str) -> None:
    assert best_to_learn([Gap(*gap) for gap in gaps]) == said


async def test_a_list_of_jobs_to_save(desk: Desk, ids: dict[Opening, int]) -> None:
    await call(desk, "search_jobs", work="backend", places=["Tampere"])
    await call(desk, "read_jobs", ids=[ids[SAUNAS], ids[FERRIES]])
    asked = await propose(
        desk,
        "save_jobs",
        {
            "jobs": [
                {"id": ids[SAUNAS], "note": "You built pipelines in Python and know Docker."},
                # Nothing on the profile says so, so our own rules write this one.
                {"id": ids[FERRIES], "note": "You ran Kubernetes clusters at NASA."},
                # Never came up.
                {"id": ids[BERLIN], "note": "You know dbt."},
            ]
        },
    )

    assert isinstance(asked, Proposal)
    assert (asked.title, asked.jobs) == ("Save 2 jobs", (ids[SAUNAS], ids[FERRIES]))
    first, second = asked.data["jobs"]
    assert first["note"] == "You built pipelines in Python and know Docker."
    assert second["note"] == "You meet all 3 of its skill requirements."


async def test_a_job_is_read_before_it_is_saved(desk: Desk, ids: dict[Opening, int]) -> None:
    async def save(*openings: Opening) -> Proposal | str:
        jobs = [{"id": ids[opening], "note": "You know Python."} for opening in openings]
        return await propose(desk, "save_jobs", {"jobs": jobs})

    await call(desk, "search_jobs", work="backend", places=["Tampere"])
    assert await save(SAUNAS, FERRIES) == (
        f"First read #{ids[SAUNAS]}, #{ids[FERRIES]} with read_jobs, so your notes say what's in "
        "the ads. Then call save_jobs again."
    )
    await call(desk, "read_jobs", ids=[ids[SAUNAS], ids[FERRIES], ids[FINNISH]])
    assert isinstance(await save(SAUNAS, FERRIES), Proposal)
    # One that needs fluent Finnish, for someone who doesn't have it.
    assert await save(SAUNAS, FINNISH) == (
        f"#{ids[FINNISH]} is a weak match. Leave out what they didn't ask for, and look for "
        "something better."
    )
    # They may have asked for exactly that one, so it only says so once.
    asked = await save(SAUNAS, FINNISH)
    assert isinstance(asked, Proposal) and asked.title == "Save 2 jobs"


async def test_a_job_is_saved_only_once(app: FastAPI, desk: Desk, ids: dict[Opening, int]) -> None:
    async with app.state.sessionmaker() as session:
        await board.keep(session, desk.user_id, ids[SAUNAS])
        await session.commit()
    await call(desk, "search_jobs", work="backend", places=["Tampere"])
    await call(desk, "read_jobs", ids=[ids[SAUNAS], ids[FERRIES]])
    jobs = [{"id": ids[opening], "note": "You know Python."} for opening in (SAUNAS, FERRIES)]
    assert await propose(desk, "save_jobs", {"jobs": jobs}) == (
        f"#{ids[SAUNAS]} is on their board already, so leave that out."
    )
    asked = await propose(desk, "save_jobs", {"jobs": jobs[1:]})
    assert isinstance(asked, Proposal) and asked.jobs == (ids[FERRIES],)


async def test_saving_what_makes_no_sense(
    app: FastAPI, desk: Desk, ids: dict[Opening, int]
) -> None:
    said = await propose(desk, "save_jobs", {"jobs": [{"id": ids[BERLIN], "note": "You"}]})
    assert said == "None of these ids came from your tools. Search first."
    assert "something missing" in str(await propose(desk, "save_jobs", {}))
    said = str(await propose(desk, "save_jobs", {"jobs": [{"id": 4}]}))
    assert said.endswith("missing in it. note: Field required.")
    said = str(await propose(desk, "change_preferences", {"what": "name"}))
    assert "wrong or missing in it. what: Input should be 'job_titles'" in said
    # Without a yes neither of them does anything.
    assert await call(desk, "save_jobs", jobs=[{"id": 1, "note": ""}]) == "Nothing was saved."
    assert await call(desk, "change_preferences", what="places") == "Nothing was changed."
    async with app.state.sessionmaker() as session:
        assert not (await session.scalars(select(Application))).all()


@pytest.mark.parametrize(
    ("what", "add", "remove", "says", "done"),
    [
        ("hidden_employers", ["Acme"], [], ["Hide jobs at Acme"], "Hid jobs at Acme"),
        ("hidden_employers", [], ["cargo"],
         ["Show jobs at Cargo again"], "Showed jobs at Cargo again"),
        ("places", ["Tampere"], ["Helsinki"],
         ["Add Tampere to your places", "Take Helsinki off your places"],
         "Changed what you look for"),
        ("places", [], ["Helsinki"],
         ["Take Helsinki off your places"], "Took Helsinki off your places"),
        ("contracts", ["part-time"], [],
         ["Add part-time to your types of contract"], "Added part-time to your types of contract"),
        ("job_titles", ["  **ML**  engineer "], None,
         ["Add ML engineer to the job titles you want"],
         "Added ML engineer to the job titles you want"),
    ],
)  # fmt: skip
async def test_a_change_in_plain_words(
    app: FastAPI, user_id: uuid.UUID, what: str, add: Any, remove: Any, says: list[str], done: str
) -> None:
    await set_up(app, user_id, SALES, excluded_companies=["Cargo"])
    desk = await desk_of(app, user_id)

    asked = await propose(desk, "change_preferences", {"what": what, "add": add, "remove": remove})
    assert isinstance(asked, Proposal), asked
    assert asked.data["says"] == says
    assert asked.title == (says[0] if len(says) == 1 else "Change what you look for")
    assert changed_title(asked.title) == done


async def test_changes_that_change_nothing(desk: Desk) -> None:
    async def heard(**sent: Any) -> str:
        said = await propose(desk, "change_preferences", sent)
        assert isinstance(said, str)
        return said

    assert (await heard(what="places", add=["helsinki"])) == (
        "That changes nothing. Their places now: Helsinki."
    )
    assert "These are: onsite, hybrid, remote." in await heard(what="work_modes", add=["at sea"])
    assert "at most 20" in await heard(what="places", add=[f"Town {n}" for n in range(20)])


def test_the_tools_say_little_to_the_model() -> None:
    """They go along with every question, so nothing in them that a model has no use for."""
    for tool in TOOLS:
        text = str(tool.params_json_schema)
        assert "anyOf" not in text and "'title':" not in text and "'default'" not in text
        assert tool.params_json_schema["required"][0] == "why"
    gated = {tool.name for tool in TOOLS if tool.needs_approval}
    assert gated == {"add_job", "save_jobs", "update_application", "change_preferences"}
