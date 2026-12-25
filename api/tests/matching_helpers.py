"""A made-up person and made-up ads for the matching tests."""

import json
import uuid
from collections.abc import Iterable
from dataclasses import asdict
from datetime import date
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import (
    Job,
    Preferences,
    Profile,
    ProfileItem,
    ProfileLanguage,
    ProfileSkill,
)
from landswell.jobs.ingest import ingest_board
from landswell.jobs.reading import read_ads
from landswell.matching.person import Person, describe_person
from landswell.matching.score import Ad
from landswell.profile.store import ProfileParts
from landswell.reading.requirements import read_requirements
from landswell.reading.skills import meant_by, skill_named, slugify
from landswell.sources.locations import place
from tests.jobs_helpers import add_company, posting

TODAY = date(2026, 12, 22)
SKILLS = ("Python", "SQL", "Apache Spark", "Apache Airflow", "AWS", "Docker", "dbt")
LANGUAGES = {"en": "c1", "fi": "a2"}
JOBS = (
    ("Data Engineer", "2023-01", None, ["Built pipelines in Python and Spark"]),
    ("Junior Data Engineer", "2021-01", "2022-12", ["Wrote dbt models"]),
)


def item(kind: str, title: str, start: str | None, end: str | None, **more: Any) -> ProfileItem:
    values: dict[str, Any] = {
        "kind": kind,
        "title": title,
        "start_date": start,
        "end_date": end,
        "is_current": end is None and start is not None,
        "highlights": [],
        "organization": "Some Company",
    }
    return ProfileItem(**(values | more))


def parts(
    *,
    skills: Iterable[str] = SKILLS,
    languages: dict[str, str] = LANGUAGES,
    jobs: Iterable[tuple[str, str | None, str | None, list[str]]] = JOBS,
    more: Iterable[ProfileItem] | None = None,
) -> ProfileParts:
    degree = item("education", "MSc in Computer Science", "2018", "2020")
    return ProfileParts(
        items=[
            *(item("experience", title, *when, highlights=done) for title, *when, done in jobs),
            *([degree] if more is None else more),
        ],
        skills=[ProfileSkill(slug=_slug(name), name=name) for name in skills],
        languages=[ProfileLanguage(code=code, level=level) for code, level in languages.items()],
    )


def _slug(name: str) -> str:
    """The one it's stored under. "Java 17" stands for Java and has a slug of its own."""
    assert meant_by(name), name
    found = skill_named(name)
    return found.slug if found else slugify(name)


def preferences(**fields: Any) -> Preferences:
    values: dict[str, Any] = {
        "job_titles": ["Data Engineer"],
        "locations": ["Helsinki"],
        "work_modes": [],
        "employment_types": [],
        "seniority": None,
        "weights": {},
        "limit_language": True,
        "limit_level": True,
        "limit_role": True,
        "limit_skills": True,
    }
    return Preferences(**(values | fields))


def profile(**fields: Any) -> Profile:
    values: dict[str, Any] = {
        "user_id": uuid.uuid4(),
        "full_name": "Test Person",
        "headline": "Data engineer",
        "city": "Helsinki",
        "country": "Finland",
    }
    return Profile(**(values | fields))


def person(
    *, profile_parts: ProfileParts | None = None, today: date = TODAY, **fields: Any
) -> Person:
    return describe_person(profile(), profile_parts or parts(), preferences(**fields), today)


def ad(
    title: str = "Data Engineer",
    must: Iterable[str] = ("3+ years of experience with Python", "SQL", "Spark or Flink", "AWS"),
    nice: Iterable[str] = (),
    *,
    location: str = "Helsinki, Finland",
    language: str = "en",
    **fields: Any,
) -> Ad:
    """An ad with these lines, read by the same rules as the real ones."""

    def section(heading: str, lines: Iterable[str]) -> str:
        return f"<h3>{heading}</h3><ul>{''.join(f'<li>{line}</li>' for line in lines)}</ul>"

    html = section("Requirements", must) + section("Nice to have", nice)
    found = read_requirements(title, html, language)
    where = place([location] if location else [])
    values: dict[str, Any] = {
        "title": title,
        "language": language,
        "roles": found.roles,
        "seniority": found.seniority,
        "years": found.years,
        "must": [asdict(line) for line in found.must],
        "nice": [asdict(line) for line in found.nice],
        "languages": [asdict(need) for need in found.languages],
        "degree": asdict(found.degree) if found.degree else None,
        "countries": where.countries,
        "cities": where.cities,
        "location_scope": where.scope(fields.get("work_mode") == "remote"),
    }
    return Ad(**(values | fields))


# In the database


async def add_empty_person(session: AsyncSession, user_id: uuid.UUID) -> None:
    session.add(Profile(user_id=user_id))
    await session.flush()
    session.add(Preferences(user_id=user_id))
    await session.commit()


async def add_person(session: AsyncSession, user_id: uuid.UUID, **fields: Any) -> None:
    """The same person as above, saved."""
    session.add(profile(user_id=user_id))
    await session.flush()
    session.add(preferences(user_id=user_id, **fields))
    found = parts()
    for position, row in enumerate([*found.items, *found.skills, *found.languages]):
        row.user_id = user_id
        row.position = position
        session.add(row)
    await session.commit()


async def add_ads(session: AsyncSession, *ads: tuple[str, list[str], str]) -> list[int]:
    """Jobs with these titles, requirements and places, read by the rules. Returns their IDs."""
    company = await add_company(session, "acme")
    jobs = [
        posting(
            str(number),
            title=title,
            locations=[location],
            url=f"https://job-boards.greenhouse.io/acme/jobs/{number}",
            description_html=f"<p>{title} at Acme in {location}, number {number}.</p>"
            f"<h3>Requirements</h3><ul>{''.join(f'<li>{line}</li>' for line in lines)}</ul>",
        )
        for number, (title, lines, location) in enumerate(ads, start=1)
    ]
    await ingest_board(session, company, jobs)
    await read_ads(session)
    await session.commit()
    found = {title: job_id for job_id, title in await session.execute(select(Job.id, Job.title))}
    return [found[title] for title, _, _ in ads]


EMBEDDINGS = "https://api.cloudflare.com/client/v4/accounts/test-account/ai/run/"


def vectors_reply(request: httpx.Request) -> httpx.Response:
    """Cloudflare's answer. A text points to the data side as far as it's about data."""
    body = json.loads(request.content)
    texts: list[str] = body.get("input") or body["text"]
    rows = [[text.lower().count("data") + 0.1, 3.0, 0.5] for text in texts]
    if "input" not in body:
        return httpx.Response(200, json={"result": {"data": rows}, "success": True})
    data = [{"object": "embedding", "embedding": row, "index": n} for n, row in enumerate(rows)]
    return httpx.Response(
        200,
        json={"result": {"data": data, "usage": {"prompt_tokens": 9 * len(texts)}}, "errors": []},
    )
