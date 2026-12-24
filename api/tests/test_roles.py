"""Kinds of work in job titles, and the degrees that ads ask for."""

import pytest

from careerpilot.reading.degrees import degrees_in, read_degree
from careerpilot.reading.requirements import read_requirements
from careerpilot.reading.roles import KINDS, ROLES, closeness, roles_in


@pytest.mark.parametrize(
    ("title", "roles"),
    [
        ("Data Engineer", ["data_engineering"]),
        ("Senior Data Engineer, Frederiksberg", ["data_engineering"]),
        ("Software Engineer", ["software"]),
        ("Senior Software Engineer (Backend)", ["backend"]),
        ("Software Engineer - Data Infrastructure", ["software", "data_engineering", "cloud"]),
        ("Full-stack Developer", ["fullstack"]),
        ("Machine Learning Engineer", ["ml"]),
        ("AI/ML Engineer", ["ml"]),
        ("Analytics Engineer", ["data_engineering", "analytics"]),
        ("Backend / Data Engineer", ["data_engineering", "backend"]),
        ("Technical Recruiter, Data Engineering", ["people"]),
        ("Head of Engineering", ["tech_lead"]),
        ("QA Engineer", ["testing"]),
        # Research into what people need is design work, not research next to machine learning.
        ("Senior Design Researcher - User Science", ["design"]),
        ("UX Researcher", ["design"]),
        ("AI Research Engineer", ["ml", "research"]),
        ("Research Scientist, Reinforcement Learning", ["research", "ml"]),
        ("Integration Developer", ["software"]),
        ("Technology Consultant", ["solutions"]),
        ("Software Engineer, Platform (Developer Experience)", ["software", "cloud"]),
        ("Staff Software Engineer - Platform Team", ["software", "cloud"]),
        ("Senior Data Consultant", ["solutions", "data_engineering"]),
        ("Account Executive, Nordics", ["sales"]),
        # An engineer of something our rules have no word for.
        ("Mission Delivery Engineer", ["engineering"]),
        # Finnish and Swedish
        ("Data-analyytikko", ["analytics"]),
        ("AI-kehittäjä", ["ml"]),
        ("Ohjelmistokehittäjä", ["software"]),
        ("Systemutvecklare", ["software"]),
        ("Dataingeniør", ["data_engineering"]),
        ("Barista", []),
    ],
)
def test_the_kinds_of_work_in_a_title(title: str, roles: list[str]) -> None:
    assert set(roles_in(title)) == set(roles)


def test_every_kind_of_work_is_in_one_group_of_the_filter() -> None:
    grouped = [role for _, roles in KINDS.values() for role in roles]
    assert sorted(grouped) == sorted(ROLES)


def test_how_close_two_kinds_of_work_are() -> None:
    assert closeness(["data_engineering"], ["data_engineering"]) == 1
    backend = closeness(["data_engineering"], ["backend"]) or 0
    assert 0.5 < backend < 1
    assert closeness(["backend"], ["data_engineering"]) == backend
    assert closeness(["data_engineering"], ["sales"]) == 0
    # A title that also stands for work further away is a little less close.
    mixed = closeness(["data_engineering"], ["data_engineering", "sales"]) or 0
    assert 0.5 < mixed < 1
    # Without a kind of work on both sides there's nothing to compare.
    assert closeness([], ["backend"]) is None
    assert closeness(["backend"], []) is None


@pytest.mark.parametrize(
    ("text", "degrees"),
    [
        ("BSc or MSc in Computer Science", ["bachelor", "master"]),
        ("A Master's degree in engineering", ["master"]),
        ("PhD in physics", ["doctor"]),
        ("A degree in a technical field", ["any"]),
        ("Soveltuva tutkinto, esimerkiksi DI tai diplomi-insinööri", ["master"]),
        ("Tietotekniikan kandidaatin tutkinto", ["bachelor"]),
        ("Relevant högskoleutbildning", ["any"]),
        ("You take a high degree of ownership", []),
        ("Mastery of Python", []),
    ],
)
def test_degrees_in_a_line(text: str, degrees: list[str]) -> None:
    assert degrees_in(text) == degrees


def test_the_lowest_degree_an_ad_accepts() -> None:
    need = read_degree(["Python", "BSc or MSc in Computer Science, or similar experience"], [])
    assert need is not None
    assert (need.level, need.required, need.or_experience) == ("bachelor", True, True)
    plus = read_degree(["Python"], ["A PhD"])
    assert plus is not None
    assert (plus.level, plus.required, plus.or_experience) == ("doctor", False, False)
    assert read_degree(["Python"], []) is None


def test_an_ad_keeps_its_kinds_of_work_and_its_degree() -> None:
    found = read_requirements(
        "Data Engineer",
        "<h3>What you bring</h3><ul><li>A Master's degree in computer science</li>"
        "<li>Python and SQL</li></ul>",
        "en",
    )
    assert found.roles == ("data_engineering",)
    assert found.degree is not None
    assert found.degree.level == "master"
