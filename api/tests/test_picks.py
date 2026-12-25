"""What stands next to a picked job: a model's words about the work, and ours about the rest."""

import uuid

import pytest
import respx
from fastapi import FastAPI

from landswell.agent.answer import JobNote
from landswell.agent.jobs import read_jobs
from landswell.scout.notes import finish
from landswell.scout.pick import pick
from tests.agent_helpers import PIPELINES, SAUNAS, Opening, desk_of, set_up
from tests.cv_helpers import GROQ, model_reply

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

HELSINKI = "Helsinki, Finland"
WORK = "They keep the bookings of a ferry line running."
DEMANDING = Opening(
    "Senior Data Engineer",
    ("8+ years of experience with Python", "Kafka or RabbitMQ", "Terraform", "Scala", "Rust"),
    HELSINKI,
    "borealis",
)
IN_FINNISH = Opening("Data Engineer (Tampere)", ("Python", "SQL", "Fluent Finnish"), HELSINKI)
NO_SKILLS = Opening("Data Engineer, Internal Tools", ("A friendly way with people",), HELSINKI)


async def finished(app: FastAPI, opening: Opening, text: str, *, by_model: bool = True) -> JobNote:
    user_id = uuid.uuid4()
    ids = await set_up(app, user_id, opening)
    desk = await desk_of(app, user_id)
    async with desk.sessions() as session:
        [row] = await read_jobs(session, desk.viewer, [ids[opening]])
    return finish(JobNote(row.job.id, text, by_model), row, desk, [row.job.id])


@pytest.mark.parametrize(
    ("said", "reads"),
    [
        # What they lack is ours to say, and a model's list of skills is no news.
        (
            "You lack explicit Kubernetes experience but have a cloud-aware background.",
            "You have Python and Docker, which they ask for. Kubernetes isn't on your profile.",
        ),
        (
            "You have Python experience, SQL expertise, and pipeline work.",
            "You have Python and Docker, which they ask for. Kubernetes isn't on your profile.",
        ),
        ("", "You have Python and Docker, which they ask for. Kubernetes isn't on your profile."),
        (
            "You built pipelines in Python and Spark. Kubernetes isn't on your profile.",
            "You built pipelines in Python and Spark. Kubernetes isn't on your profile.",
        ),
        (
            "You have four years of pipeline experience at Some Company.",
            "You have four years of pipeline experience at Some Company. "
            "Kubernetes isn't on your profile.",
        ),
    ],
)
async def test_our_words_where_they_are_better(app: FastAPI, said: str, reads: str) -> None:
    note = await finished(app, SAUNAS, f"{WORK} {said}".strip())
    assert note.text == f"{WORK} {reads}"
    assert note.by_model and note.new


async def test_years_and_several_missing_skills(app: FastAPI) -> None:
    note = await finished(app, DEMANDING, f"{WORK} They ask for 8 years, and you have five.")
    assert note.text.startswith(
        f"{WORK} You have Python, which they ask for. "
        "They ask for 8 years of experience, and you have "
    )
    # Three at most, because more of them is a list of reasons not to apply.
    assert note.text.endswith("Terraform, Scala and Rust aren't on your profile.")


@pytest.mark.parametrize(
    ("asked", "reads"),
    [
        (
            "Kafka or RabbitMQ",
            "They want Apache Kafka or RabbitMQ, and neither is on your profile.",
        ),
        (
            "Scala, Rust, Machine learning or Kotlin",
            "They want Scala, Rust, machine learning or something similar, "
            "and none of them is on your profile.",
        ),
    ],
)
async def test_one_of_several_skills_would_do(app: FastAPI, asked: str, reads: str) -> None:
    opening = Opening("Data Engineer, Ferries", ("Python", asked), HELSINKI)
    note = await finished(app, opening, WORK)
    assert note.text == f"{WORK} You have Python, which they ask for. {reads}"


async def test_one_missing_skill_that_is_a_plural(app: FastAPI) -> None:
    opening = Opening("Integrator, Ferries", ("Python", "System integrations"), HELSINKI)
    note = await finished(app, opening, WORK)
    assert note.text.endswith("System integrations aren't on your profile.")


async def test_one_skill_that_answers_two(app: FastAPI) -> None:
    opening = Opening("Data Engineer, Ferries", ("Python", "EC2", "S3"), HELSINKI)
    note = await finished(app, opening, WORK)
    assert note.text == f"{WORK} You have Python and AWS, which they ask for."


async def test_nothing_is_missing(app: FastAPI) -> None:
    note = await finished(app, PIPELINES, "Our own rules said something else.", by_model=False)
    assert note.text == "You have all 4 skills they ask for, such as Python, SQL and Apache Spark."
    assert not note.by_model


async def test_a_language_comes_first(app: FastAPI) -> None:
    note = await finished(app, IN_FINNISH, WORK)
    assert (
        note.text == f"{WORK} You have Python and SQL, which they ask for. The job needs Finnish."
    )


async def test_an_ad_that_names_no_skills(app: FastAPI) -> None:
    note = await finished(app, NO_SKILLS, "Our rules.", by_model=False)
    assert note.text == "Our rules."


@respx.mock
async def test_new_ones_first_and_plain_hyphens(app: FastAPI) -> None:
    user_id = uuid.uuid4()
    ids = await set_up(app, user_id, SAUNAS, PIPELINES)
    desk = await desk_of(app, user_id)
    async with desk.sessions() as session:
        rows = await read_jobs(session, desk.viewer, ids.values())
    desk.saw(rows)
    why = "They run a booking service for ferries. You built data\u2011pipelines \u2014 in Python."
    chosen = [{"job": ids[SAUNAS], "why": why}, {"job": ids[PIPELINES], "why": why}]
    respx.post(GROQ).mock(return_value=model_reply({"plan": "Python", "picks": chosen}))
    async with desk.sessions() as session:
        picked = await pick(session, desk, rows, new=[ids[PIPELINES]])
    assert [(note.job_id, note.new) for note in picked.notes] == [
        (ids[PIPELINES], True),
        (ids[SAUNAS], False),
    ]
    assert "You built data-pipelines, in Python." in picked.notes[0].text


@respx.mock
async def test_a_pick_without_a_reason_is_none(app: FastAPI) -> None:
    hardware = Opening("System Engineer", ("Firmware", "VMware or Kubernetes"), HELSINKI)
    user_id = uuid.uuid4()
    ids = await set_up(app, user_id, SAUNAS, hardware)
    desk = await desk_of(app, user_id)
    async with desk.sessions() as session:
        rows = await read_jobs(session, desk.viewer, ids.values())
    desk.saw(rows)
    # Nothing they have is in the second ad, and the model can't name anything that's true.
    why = "They assemble hardware for ground stations. You ran VMware at Some Company."
    chosen = [{"job": ids[hardware], "why": why}, {"job": ids[SAUNAS], "why": WORK}]
    respx.post(GROQ).mock(return_value=model_reply({"plan": "New", "picks": chosen}))
    async with desk.sessions() as session:
        picked = await pick(session, desk, rows, new=ids.values())
    assert [note.job_id for note in picked.notes] == [ids[SAUNAS]]
