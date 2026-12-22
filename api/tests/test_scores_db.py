"""Vectors and scores in the database, and keeping them up to date."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.core.config import Settings
from careerpilot.db.models import (
    Job,
    JobRequirements,
    JobVector,
    Match,
    MatchProfile,
    ModelCall,
    Preferences,
    ProfileItem,
    ProfileSkill,
)
from careerpilot.db.vectors import similarity
from careerpilot.llm.providers import BGE_M3, EMBEDDINGGEMMA, ModelError, embed
from careerpilot.matching.meaning import about_ad, about_person
from careerpilot.matching.service import ad_of, read_person, refresh_matches
from careerpilot.matching.upkeep import Upkeep, keep_scores_fresh
from careerpilot.profile.store import replace_skills
from tests.matching_helpers import (
    EMBEDDINGS,
    add_ads,
    add_empty_person,
    add_person,
    parts,
    preferences,
    profile,
    vectors_reply,
)

DATA = ("Data Engineer", ["Python", "SQL", "Spark", "Airflow"], "Helsinki, Finland")
BACKEND = ("Backend Developer", ["Java", "Kotlin", "Docker"], "Tampere, Finland")
SALES = ("Account Executive", ["Fluent Finnish", "Salesforce"], "Helsinki, Finland")


@pytest.fixture
async def session(db: None, app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


def later() -> datetime:
    """Past the minute in which a change still counts as new."""
    return datetime.now(UTC) + timedelta(minutes=5)


async def upkeep(session: AsyncSession, settings: Settings) -> Upkeep:
    return await keep_scores_fresh(session, settings, lambda: True)


async def scores(session: AsyncSession) -> dict[int, int]:
    rows = await session.execute(select(Match.job_id, Match.score))
    return {job_id: score for job_id, score in rows}


async def times(session: AsyncSession) -> dict[int, datetime]:
    rows = await session.execute(select(Match.job_id, Match.made_at))
    return {job_id: made_at for job_id, made_at in rows}


# The texts that go to the model


def test_an_ad_goes_out_without_the_parts_about_the_company() -> None:
    html = (
        "<h2>About us</h2><p>Acme has 900 people and a sauna.</p>"
        "<h2>What you'll do</h2><p>Build data pipelines for our delivery network. " + "x" * 400
        + "</p><h2>What you bring</h2><ul><li>Python</li></ul>"
        "<h2>Benefits</h2><p>Free lunch.</p>"
    )  # fmt: skip
    text = about_ad(html, "everything")
    assert "data pipelines" in text
    assert "Python" in text
    assert "sauna" not in text
    assert "lunch" not in text
    # An ad without headings goes out whole.
    assert about_ad("<p>We need someone.</p>", "We need someone.") == "We need someone."


def test_a_profile_goes_out_without_names() -> None:
    someone = profile(summary="I build data platforms. Write to me at test@example.com.")
    text = about_person(someone, parts(), preferences(job_titles=["Data Engineer"]))
    assert "I build data platforms." in text
    assert "example.com" not in text
    assert "Looking for a job as Data Engineer." in text
    assert "Built pipelines in Python and Spark" in text
    assert "MSc in Computer Science" in text
    assert "Test Person" not in text
    assert "Some Company" not in text


# Asking for vectors


@respx.mock
async def test_both_models_get_the_texts_their_own_way(settings: Settings) -> None:
    route = respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    async with httpx.AsyncClient() as client:
        one = await embed(client, settings, EMBEDDINGGEMMA, ["data data", "sales"])
        other = await embed(client, settings, BGE_M3, ["data data", "sales"])
    assert one.vectors == other.vectors == [[2.1, 3.0, 0.5], [0.1, 3.0, 0.5]]
    assert (one.input_tokens, other.input_tokens) == (18, 0)
    urls = [str(call.request.url).removeprefix(EMBEDDINGS) for call in route.calls]
    assert urls == ["@cf/google/embeddinggemma-2", "@cf/baai/bge-m3"]


@respx.mock
@pytest.mark.parametrize(
    "answer",
    [
        {"result": {"data": [{"embedding": [1, 2]}]}},
        {"result": {"data": [[0, 0], [0, 0]]}},
        {"result": {"data": None}},
        {"result": {}},
        {"errors": []},
    ],
)
async def test_answers_without_the_right_vectors(settings: Settings, answer: object) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(return_value=httpx.Response(200, json=answer))
    async with httpx.AsyncClient() as client:
        with pytest.raises(ModelError) as wrong:
            await embed(client, settings, BGE_M3, ["one", "two"])
    assert wrong.value.status == "bad_answer"


# Keeping scores up to date


@pytest.mark.db
@respx.mock
async def test_new_ads_and_people_get_vectors_and_scores(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    data, backend, sales = await add_ads(session, DATA, BACKEND, SALES)
    await add_person(session, user_id)

    done = await upkeep(session, settings)

    # Three ads for each of the two models that we compare.
    assert (done.ads_embedded, done.people_scored) == (6, 1)
    found = await scores(session)
    assert found[data] > 80 > found[backend] > found[sales]
    rows = {row.job_id: row for row in await session.scalars(select(Match))}
    assert rows[sales].limited_by == "role"
    assert (rows[data].in_my_places, rows[backend].in_my_places) == (True, False)
    assert set(rows[data].parts) == {
        "skills", "experience", "role", "languages", "place", "education",
    }  # fmt: skip
    # The closest ad in meaning is the one about data.
    close = similarity(JobVector.embedding, MatchProfile.embedding)
    order = await session.scalars(
        select(JobVector.job_id)
        .join(MatchProfile, MatchProfile.user_id == user_id)
        .where(JobVector.model == EMBEDDINGGEMMA.name)
        .order_by(close.desc())
        .limit(1)
    )
    assert order.one() == data
    assert rows[data].similarity is not None
    calls = await session.execute(
        select(ModelCall.purpose, ModelCall.model, ModelCall.status, ModelCall.user_id)
    )
    assert {tuple(row) for row in calls} == {
        ("embed_profile", EMBEDDINGGEMMA.name, "ok", user_id),
        ("embed_ads", EMBEDDINGGEMMA.name, "ok", None),
        ("embed_ads", BGE_M3.name, "ok", None),
    }


@pytest.mark.db
@respx.mock
async def test_nothing_is_done_twice(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    route = respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    await add_ads(session, DATA, BACKEND)
    await add_person(session, user_id)
    await upkeep(session, settings)
    asked = route.call_count
    await session.execute(update(MatchProfile).values(checked_at=later(), embedded_at=later()))
    await session.execute(update(MatchProfile).values(checked_at=later() + timedelta(minutes=5)))
    await session.commit()

    done = await upkeep(session, settings)

    assert (done.ads_embedded, done.people_scored) == (0, 0)
    assert route.call_count == asked


@pytest.mark.db
@respx.mock
async def test_a_changed_ad_is_measured_and_scored_again(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    route = respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    data, backend = await add_ads(session, DATA, BACKEND)
    await add_person(session, user_id)
    await upkeep(session, settings)
    before = await scores(session)
    asked = route.call_count

    # Read again without a change: the vectors stay, and no model is asked.
    await session.execute(update(JobRequirements).values(read_at=later()))
    await session.commit()
    assert (await upkeep(session, settings)).ads_embedded == 4
    assert route.call_count == asked
    assert await scores(session) == before

    await session.execute(
        update(Job).where(Job.id == backend).values(title="Data Engineer (Kotlin)")
    )
    await session.execute(
        update(JobRequirements)
        .where(JobRequirements.job_id == backend)
        .values(read_at=later() + timedelta(minutes=5), roles=["data_engineering"])
    )
    await session.commit()
    await upkeep(session, settings)
    after = await scores(session)
    assert route.call_count == asked + 2
    assert after[backend] > before[backend]
    assert after[data] == before[data]


@pytest.mark.db
async def test_scores_follow_the_profile_and_the_preferences(
    session: AsyncSession, user_id: uuid.UUID
) -> None:
    data, backend = await add_ads(session, DATA, BACKEND)
    await add_person(session, user_id)
    assert await refresh_matches(session, user_id) is not None
    first = await scores(session)

    await replace_skills(session, user_id, ["Java", "Kotlin", "Docker", "Spring Boot"])
    await refresh_matches(session, user_id)
    second = await scores(session)
    assert second[backend] > first[backend]

    await session.execute(update(Preferences).values(job_titles=["Backend Developer"]))
    session.expire_all()
    await refresh_matches(session, user_id)
    third = await scores(session)
    assert third[backend] > second[backend]
    assert third[data] < first[data]


@pytest.mark.db
async def test_only_what_changed_is_scored_again(session: AsyncSession, user_id: uuid.UUID) -> None:
    data, backend = await add_ads(session, DATA, BACKEND)
    await add_person(session, user_id)
    await refresh_matches(session, user_id)
    await session.commit()
    before = await times(session)

    await refresh_matches(session, user_id)
    await session.commit()
    same = await times(session)
    assert same == before

    await session.execute(
        update(JobRequirements)
        .where(JobRequirements.job_id == backend)
        .values(read_at=func.now() + timedelta(minutes=1))
    )
    await refresh_matches(session, user_id)
    after = await times(session)
    assert after[data] == before[data]
    assert after[backend] > before[backend]


@pytest.mark.db
@respx.mock
async def test_without_a_cv_there_is_nothing_to_score(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    await add_ads(session, DATA)
    await add_empty_person(session, user_id)
    assert await read_person(session, user_id) is None
    assert await refresh_matches(session, user_id) is None
    assert (await upkeep(session, settings)).people_scored == 0
    assert await scores(session) == {}


@pytest.mark.db
async def test_scores_go_when_the_profile_is_emptied(
    session: AsyncSession, user_id: uuid.UUID
) -> None:
    await add_ads(session, DATA)
    await add_person(session, user_id)
    await refresh_matches(session, user_id)
    assert len(await scores(session)) == 1
    await session.execute(delete(ProfileItem))
    await session.execute(delete(ProfileSkill))
    await refresh_matches(session, user_id)
    assert await scores(session) == {}


@pytest.mark.db
@respx.mock
async def test_scores_work_while_no_model_does(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    route = respx.post(url__startswith=EMBEDDINGS).mock(
        return_value=httpx.Response(400, json={"errors": [{"code": 5006, "message": "odd"}]})
    )
    (data,) = await add_ads(session, DATA)
    await add_person(session, user_id)

    assert (await upkeep(session, settings)).people_scored == 1
    assert (await scores(session))[data] > 80
    # The same texts would be refused again a minute later, so the model gets a rest.
    await upkeep(session, settings)
    assert route.call_count == 1
    rest = await session.scalar(select(func.max(ModelCall.retry_at)))
    assert rest is not None
    assert rest > datetime.now(UTC) + timedelta(minutes=10)


@pytest.mark.db
@respx.mock
async def test_the_job_page_explains_the_same_score(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    jobs = await add_ads(session, DATA, BACKEND, SALES)
    await add_person(session, user_id)
    await upkeep(session, settings)
    matcher = await refresh_matches(session, user_id)
    assert matcher is not None
    for job_id in jobs:
        job = await session.get_one(Job, job_id)
        found = await session.get_one(JobRequirements, job_id)
        stored = await session.get_one(Match, (user_id, job_id))
        fit = matcher.fit(ad_of(job, found), stored.similarity)
        assert fit.total == stored.score
        assert fit.role.meaning is not None
