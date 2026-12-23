"""A made-up person, for trying the models as they are today without anyone's own data."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.db.models import (
    ModelCall,
    Preferences,
    Profile,
    ProfileItem,
    ProfileLanguage,
    ProfileSkill,
)
from careerpilot.profile.shapes import tidy_skills

SAMPLE_NAME = "Mira Lind"
SAMPLE_ITEMS = (
    ("experience", "Software Developer", "Example Oy", "2024-08", None, (
        "Built a booking service in Python and FastAPI with a PostgreSQL database.",
        "Moved four services to Docker and set up tests that run on every pull request.",
        "Cut the search for free times from 2 s to 300 ms with a better index.",
        "Wrote the page where customers change their own bookings, in React and TypeScript.",
    )),
    ("experience", "Teaching Assistant", "Example University", "2023-09", "2024-05", (
        "Helped 80 students with their first Java course.",
        "Wrote the exercises for its weeks on recursion and testing.",
    )),
    ("project", "Bus times on a map", None, "2024", None, (
        "Shows where the buses of a city are, with React, TypeScript and Leaflet.",
        "Reads their positions from an open API every ten seconds.",
    )),
    ("education", "MSc Computer Science", "Example University", "2022", "2024", (
        "Thesis on finding errors in sensor data with Python.",
    )),
)  # fmt: skip
SAMPLE_SKILLS = [
    "Python", "FastAPI", "PostgreSQL", "SQL", "Docker", "Git", "Java", "TypeScript", "React",
    "REST APIs", "GitHub Actions", "Linux",
]  # fmt: skip


@asynccontextmanager
async def made_up_person(sessions: async_sessionmaker[AsyncSession]) -> AsyncIterator[uuid.UUID]:
    """They're stored for as long as the check runs, and gone with all they did after that."""
    user_id = uuid.uuid4()
    async with sessions() as session:
        await _add(session, user_id)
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


async def _add(session: AsyncSession, user_id: uuid.UUID) -> None:
    session.add(
        Profile(
            user_id=user_id, full_name=SAMPLE_NAME, headline="Software developer",
            country="Finland",
        )
    )  # fmt: skip
    await session.flush()
    session.add(
        Preferences(
            user_id=user_id,
            job_titles=["Backend Developer", "Software Engineer"],
            locations=["Tampere", "Helsinki"],
        )
    )
    for position, (kind, title, place, start, end, lines) in enumerate(SAMPLE_ITEMS):
        session.add(
            ProfileItem(
                user_id=user_id, kind=kind, position=position, title=title,
                organization=place, start_date=start, end_date=end,
                is_current=kind == "experience" and end is None, highlights=list(lines),
            )
        )  # fmt: skip
    session.add_all(
        ProfileSkill(user_id=user_id, slug=slug, name=name, position=position)
        for position, (slug, name) in enumerate(tidy_skills(SAMPLE_SKILLS))
    )
    session.add_all(
        ProfileLanguage(user_id=user_id, code=code, level=level, position=position)
        for position, (code, level) in enumerate((("en", "c1"), ("fi", "a2")))
    )
