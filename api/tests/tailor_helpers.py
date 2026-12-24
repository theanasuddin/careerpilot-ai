"""A made-up person, an ad they like, and what a model writes about the two."""

from collections.abc import Iterable, Sequence
from dataclasses import asdict
from typing import Any

import httpx

from careerpilot.cv.changes import Change, ChangeKind, ChangeState, new_id
from careerpilot.db.models import Job, JobRequirements, Profile
from careerpilot.letters.sources import BothSides
from careerpilot.matching.person import describe_person
from careerpilot.profile.store import ProfileParts
from careerpilot.reading.requirements import read_requirements
from tests.cv_helpers import model_reply
from tests.matching_helpers import TODAY, item, parts, preferences, profile

PIPELINES = "Run 40 nightly Airflow pipelines that fill the sales reports."
REPORTS = "Moved the reports from Excel to Power BI."
NIGHTLY = "Built a check in Python that stops a pipeline when the numbers look wrong."
COURIERS = "Built REST APIs in Kotlin and Spring Boot for the courier app."
SEARCH = "Cut the order search from 900 ms to 200 ms with a PostgreSQL index."
TESTS = "Set up tests that run in GitHub Actions on every change."
BUSES = "Shows where the buses of Tampere are, with React, TypeScript and Leaflet."
KUURA = item(
    "experience", "Data engineer", "2024-03", None,
    organization="Kuura Retail", location="Tampere", highlights=[PIPELINES, REPORTS, NIGHTLY],
)  # fmt: skip
LOIMU = item(
    "experience", "Backend developer", "2021-06", "2024-02",
    organization="Loimu", location="Helsinki", highlights=[COURIERS, SEARCH, TESTS],
)  # fmt: skip
MAP = item("project", "Bus times on a map", "2023", "2023", organization=None, highlights=[BUSES])
# On the profile, and not on the CV.
FEED = item(
    "project", "Order feed", "2018", "2018", organization=None, on_cv=False,
    highlights=["Read the orders of a web shop from Kafka into PostgreSQL."],
)  # fmt: skip
DEGREE = item(
    "education", "MSc Computer Science", "2019", "2021", organization="Tampere University"
)
SKILLS = (
    "Kotlin", "React", "TypeScript", "Power BI", "Python", "SQL", "Apache Airflow", "dbt",
    "PostgreSQL", "Docker",
)  # fmt: skip
MUST = (
    "3+ years of experience with data pipelines in production",
    "Strong Python and SQL",
    "Experience with CI/CD",
    "Kafka or another tool for streaming",
)
NICE = ("Experience with Terraform", "An eye for data quality")
DUTIES = (
    "Own our data platform on AWS, with Snowflake, dbt and Airflow",
    "Work with finance to agree what each number means",
)


def mira(**fields: Any) -> Profile:
    values: dict[str, Any] = {
        "full_name": "Mira Lind",
        "headline": "Data engineer",
        "summary": None,
        "city": "Tampere",
        "email": "mira@example.com",
        "phone": None,
        "links": [],
    }
    return profile(**(values | fields))


def mira_parts(*items: Any, skills: Iterable[str] = SKILLS) -> ProfileParts:
    chosen = items or (KUURA, LOIMU, MAP, DEGREE)
    return parts(skills=skills, languages={"fi": "b1", "en": "c1"}, jobs=(), more=chosen)


def in_finnish() -> ProfileParts:
    """The points of a job, so that the one the ad asks about comes last."""
    points = [
        "Siirsin raportit Excelistä Power BI:hin yhdessä myynnin kanssa.",
        "Opetin kolme työkaveria lukemaan omia lukujaan.",
        "Ajan joka yö 40 putkea, jotka täyttävät myynnin raportit Airflow\u2019lla ja Pythonilla.",
    ]
    job = item("experience", "Data-insinööri", "2024-03", None, highlights=points)
    return mira_parts(job, skills=[*SKILLS, "GitHub Actions"])


def sides(
    *,
    must: Sequence[str] = MUST,
    nice: Sequence[str] = NICE,
    of: ProfileParts | None = None,
    **fields: Any,
) -> BothSides:
    """The ad and the person. `fields` are for the profile."""

    def section(heading: str, lines: Sequence[str]) -> str:
        return f"<h3>{heading}</h3><ul>{''.join(f'<li>{line}</li>' for line in lines)}</ul>"

    html = (
        "<p>Tulva runs card payments for banks and fintechs in 16 countries.</p>"
        + section("What you will do", DUTIES)
        + section("Requirements", must)
        + section("Nice to have", nice)
    )
    title = "Senior Data Engineer"
    read = read_requirements(title, html, "en")
    needs: dict[str, list[str]] = {"must": [], "nice": [], "mentioned": []}
    for slug, need in read.skills.items():
        needs[need].append(slug)
    found = JobRequirements(
        must=[asdict(line) for line in read.must],
        nice=[asdict(line) for line in read.nice],
        must_skills=needs["must"],
        nice_skills=needs["nice"],
        mentioned_skills=needs["mentioned"],
    )
    job = Job(
        title=title, company_name="Tulva Payments Oy", location_text="Espoo, Finland",
        description_html=html, department=None, cities=["Espoo"], countries=["FI"], language="en",
    )  # fmt: skip
    who, what = mira(**fields), of or mira_parts()
    return BothSides(job, found, describe_person(who, what, preferences(), TODAY), who, what)


def change(
    kind: ChangeKind,
    before: str | Sequence[str] = (),
    after: str | Sequence[str] = (),
    *,
    entry: str | None = None,
    state: ChangeState = "accepted",
    **fields: Any,
) -> Change:
    def texts(given: str | Sequence[str]) -> tuple[str, ...]:
        return (given,) if isinstance(given, str) else tuple(given)

    return Change(new_id(), kind, texts(before), texts(after), entry=entry, state=state, **fields)


# What a model says


def tailored(
    headline: str = "", summary: Sequence[str] = (), lines: dict[int, str] | None = None
) -> httpx.Response:
    return model_reply(
        {
            "plan": "They want pipelines that don't break.",
            "headline": headline,
            "summary": [{"ad": [], "cv": [], "text": text} for text in summary],
            "lines": [
                {"number": number, "ad": [], "text": text} for number, text in (lines or {}).items()
            ],
        }
    )


def wordings(**texts: str) -> httpx.Response:
    """wordings(n2="...") is another try at the second one with something wrong."""
    return model_reply(
        {"wordings": [{"number": int(name[1:]), "text": text} for name, text in texts.items()]}
    )
