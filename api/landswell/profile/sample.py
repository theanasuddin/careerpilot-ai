"""A made-up person, for trying the models without anyone's own data, and for the demo."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.db.models import ModelCall, Preferences, Profile
from landswell.profile.shapes import ItemKind, ProfileItemIn, SpokenLanguage
from landswell.profile.store import replace_items, replace_languages, replace_skills

SAMPLE_NAME = "Mira Lind"
SAMPLE_PROFILE: dict[str, Any] = {
    "full_name": SAMPLE_NAME,
    "headline": "Backend developer",
    "city": "Tampere",
    "country": "Finland",
    "summary": (
        "I build backend services in Python and PostgreSQL, and I like the part where a slow "
        "page gets fast. I've written enough React to finish a feature on my own. My Finnish "
        "gets me through a lunch table, and I'm taking a course to get it through a meeting."
    ),
    "stories": [
        {
            "topic": "path",
            "text": (
                "I grew up next to a small harbour. In the summers I took the mooring fees and "
                "wrote in a notebook which boat lay where. My first program was supposed to "
                "replace the notebook. It lost two boats in its first week, so the notebook "
                "stayed until I'd fixed it."
            ),
        },
        {
            "topic": "enjoys",
            "text": (
                "I like to see people use what I've built. One afternoon a month I answer the "
                "residents' messages myself, and what I fix next often comes from there."
            ),
        },
        {
            "topic": "mistake",
            "text": (
                "I changed the rule for double bookings on a Friday afternoon, and on Saturday "
                "two families had the same sauna at six. I rang both of them, put the old rule "
                "back and wrote the test that was missing. Since then we don't release on Fridays."
            ),
        },
    ],
}
SAMPLE_WISHES: dict[str, Any] = {
    "job_titles": ["Backend Developer", "Software Engineer"],
    "locations": ["Tampere", "Helsinki"],
}
SAMPLE_ITEMS: dict[ItemKind, tuple[ProfileItemIn, ...]] = {
    "experience": (
        ProfileItemIn(
            title="Software Developer", organization="Saunavuoro Oy", location="Tampere",
            start_date="2024-08", is_current=True,
            highlights=[
                "Built the booking service for shared saunas and laundry rooms in Python and "
                "FastAPI, with a PostgreSQL database.",
                "Moved four services to Docker and set up tests that run on every pull request.",
                "Cut the search for free times from 2 s to 300 ms with a better index.",
                "Wrote the page where residents change their own bookings, in React and "
                "TypeScript.",
            ],
        ),
        ProfileItemIn(
            title="Teaching Assistant", organization="Tampere University", location="Tampere",
            start_date="2023-09", end_date="2024-05",
            highlights=[
                "Helped 80 students with their first Java course.",
                "Wrote the exercises for its weeks on recursion and testing.",
            ],
        ),
    ),
    "project": (
        ProfileItemIn(
            title="Bus times on a map", start_date="2024",
            highlights=[
                "Shows where the buses of Tampere are, with React, TypeScript and Leaflet.",
                "Reads their positions from the city's open API every ten seconds.",
            ],
        ),
    ),
    "education": (
        ProfileItemIn(
            title="MSc Computer Science", organization="Tampere University",
            start_date="2022", end_date="2024",
            highlights=["Thesis on finding errors in sensor data with Python."],
        ),
        ProfileItemIn(
            title="BSc Computer Science", organization="University of Tartu",
            start_date="2019", end_date="2022",
        ),
    ),
}  # fmt: skip
SAMPLE_SKILLS = [
    "Python", "FastAPI", "PostgreSQL", "SQL", "Docker", "Git", "Java", "TypeScript", "React",
    "REST APIs", "GitHub Actions", "Linux",
]  # fmt: skip
SAMPLE_LANGUAGES = (
    SpokenLanguage(code="en", level="c1"),
    SpokenLanguage(code="fi", level="a2"),
)


@asynccontextmanager
async def made_up_person(sessions: async_sessionmaker[AsyncSession]) -> AsyncIterator[uuid.UUID]:
    """They're stored for as long as the check runs, and gone with all they did after that."""
    user_id = uuid.uuid4()
    async with sessions() as session:
        await write_sample(session, user_id)
        await session.commit()
    try:
        yield user_id
    finally:
        async with sessions() as session:
            await session.execute(delete(Profile).where(Profile.user_id == user_id))
            await session.commit()


async def calls_of(
    sessions: async_sessionmaker[AsyncSession], user_id: uuid.UUID
) -> list[ModelCall]:
    """Every question to a model that was asked for them, before they're gone."""
    async with sessions() as session:
        calls = await session.scalars(
            select(ModelCall).where(ModelCall.user_id == user_id).order_by(ModelCall.id)
        )
        return list(calls)


def unanswered(calls: list[ModelCall]) -> list[str]:
    return [f"{call.model} {call.status}: {call.error}" for call in calls if call.status != "ok"]


async def write_sample(session: AsyncSession, user_id: uuid.UUID, **wishes: Any) -> None:
    """Make this person the made-up one. `wishes` are preferences that differ from the usual
    ones."""
    wishes = SAMPLE_WISHES | wishes
    for table, values in ((Profile, SAMPLE_PROFILE), (Preferences, wishes)):
        await session.execute(
            insert(table)
            .values(user_id=user_id, **values)
            .on_conflict_do_update(index_elements=["user_id"], set_=values)
        )
    for kind, items in SAMPLE_ITEMS.items():
        await replace_items(session, user_id, kind, items)
    await replace_skills(session, user_id, SAMPLE_SKILLS)
    await replace_languages(session, user_id, SAMPLE_LANGUAGES)
