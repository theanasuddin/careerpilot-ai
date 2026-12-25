"""Typing mistakes in a CV: which parts get looked at, and how a place is called."""

from collections.abc import Iterable
from dataclasses import replace
from typing import Any

import pytest

from landswell.cv.typos import Misspelt, misspelt
from landswell.db.models import ProfileItem, ProfileSkill
from landswell.profile.store import ProfileParts
from landswell.reading.skills import catalog, slugify
from tests.matching_helpers import item, parts, profile

SUMMARY = "I build backend services, and I like the part where a slow page gets fast."
JOB = ("Backend developer", "2024-08", None)


def cv(*items: ProfileItem, skills: Iterable[str] = ()) -> ProfileParts:
    named = [ProfileSkill(slug=slugify(name), name=name) for name in skills]
    return replace(parts(skills=(), jobs=(), more=items), skills=named)


def found(of: ProfileParts | None = None, **about: Any) -> list[Misspelt]:
    values: dict[str, Any] = {"full_name": "Mira Lind", "headline": None, "summary": SUMMARY}
    return misspelt(profile(**(values | {"links": []} | about)), of or cv())


@pytest.mark.parametrize(
    ("entry", "where", "why"),
    [
        (
            item("experience", "Senior Sofware Engineer", "2024", None),
            "experience-0-title",
            "It's in a job title: \u201cSenior Sofware Engineer\u201d",
        ),
        (
            item(
                "experience", *JOB, organization="Havu", highlights=["Built it.", "Kept teh rest."]
            ),
            "experience-0-points",
            "It's under Backend developer at Havu: \u201cKept teh rest.\u201d",
        ),
        (
            item("education", "MSc in Computer Sceince", "2020", "2022"),
            "education-0-title",
            "It's in the name of a degree: \u201cMSc in Computer Sceince\u201d",
        ),
        (
            item("education", "MSc", "2020", "2022", organization="Univeristy of Tartu"),
            "education-0-organization",
            "It's in the name of a school: \u201cUniveristy of Tartu\u201d",
        ),
        (
            item("project", "Timetable managment system", "2023", None),
            "project-0-title",
            "It's in the name of a project: \u201cTimetable managment system\u201d",
        ),
        (
            item("certificate", "Certified Data Enginer", "2023", None),
            "certificate-0-title",
            "It's in the name of a certificate: \u201cCertified Data Enginer\u201d",
        ),
        (
            item("publication", "On the managment of trams", "2023", None),
            "publication-0-title",
            "It's in the title of a publication: \u201cOn the managment of trams\u201d",
        ),
        (
            item("volunteering", "Tresurer of a sports club", "2023", None),
            "volunteering-0-title",
            "It's in the name of a volunteer role: \u201cTresurer of a sports club\u201d",
        ),
    ],
)
def test_every_part_of_an_entry(entry: ProfileItem, where: str, why: str) -> None:
    [typo] = found(cv(entry))
    assert (typo.where, typo.why) == (where, why)


def test_the_top_and_the_skills() -> None:
    of = cv(skills=("Python", "Kuberntes", "Team leadrship", "Choir leadrship", "Linkerd"))
    names = [(typo.word, typo.where, typo.meant) for typo in found(of, headline="Data enginer")]
    assert names == [
        ("enginer", "about-headline", ("engineer",)),
        ("Kuberntes", "skills", ("Kubernetes",)),
        ("Team leadrship", "skills", ("Team leadership",)),
        ("leadrship", "skills", ("leadership",)),
    ]
    # Jobs ask for the first two, so there it's more than a blemish.
    _, known, by_another_name, other = found(of, headline="Data enginer")
    assert known.why == "It's among your skills, so jobs that ask for Kubernetes don't count it."
    assert "jobs that ask for People management don't" in by_another_name.why
    assert other.why == "It's among your skills: \u201cChoir leadrship\u201d"
    [part] = found(cv(skills=["Front-end developement"]))
    assert (part.word, part.meant) == ("developement", ("development",))
    assert "jobs that ask for Front-end development don't" in part.why


def test_every_skill_we_know_is_fine() -> None:
    names = {skill.name for skill in catalog().skills.values()}
    names |= {form.written for forms in catalog().forms.values() for form in forms}
    # A digit or a short word can make another name, and so can the end of one.
    others = ["JUnit5", "Amazon SES", "Protocol Buffer", "Google Colab", "Directus", "Axios"]
    assert found(cv(skills=[*sorted(names), *others])) == []


def test_one_finding_for_all_places() -> None:
    entry = item("experience", *JOB, highlights=["Recieved orders.", "And recieved them again."])
    long = f"{SUMMARY} Last year I recieved a prize for the page where people book a sauna."
    [typo] = found(cv(entry), summary=long)
    assert (typo.word, typo.meant, typo.where) == ("recieved", ("received",), "about-summary")
    assert typo.why == (
        "It's there 3 times, first in your summary: \u201c\u2026 a slow page gets fast. Last year"
        " I recieved a prize for the page where people book \u2026\u201d"
    )


def test_a_word_that_stands_there_twice() -> None:
    [typo] = found(summary="The the page is fast, and people like it.")
    assert typo.what == "\u201cthe\u201d stands there twice in a row."
    assert typo.meant == ("The",)


def test_sections_of_their_own() -> None:
    own = [
        {"heading": "References", "lines": ["Anna Virtanen, Sofware Enginer, Kuura Oy"]},
        {"heading": "Interests", "lines": ["Old radios", "Long walks by teh sea"]},
    ]
    # Other people's names and titles aren't ours to look at.
    assert [(typo.word, typo.where, typo.why) for typo in found(own_sections=own)] == [
        ("teh", "own-1-points", "It's under Interests: \u201cLong walks by teh sea\u201d")
    ]


def test_names_of_theirs() -> None:
    """Whatever an employer, a town or a project is called is right."""
    entry = item(
        "experience", *JOB, organization="Recieve", highlights=["Built recieve for Tampre."]
    )
    tool = item("project", "Tramtraker", "2023", None, highlights=["The tramtraker is on a map."])
    assert found(cv(entry, tool), city="Tampre") == []
    # Companies of our own list are known, too.
    assert found(summary=f"{SUMMARY} Trustly and Wolt use it.") == []


@pytest.mark.parametrize(
    "summary",
    [
        "Rakennan taustapalveluja Pythonilla ja pid\u00e4n nopeista sivuista.",
        "Ich baue Backend-Dienste mit Python und mag es, wenn eine Seite schnell wird.",
    ],
)
def test_only_english_ones(summary: str) -> None:
    entry = item("experience", "Senior Sofware Engineer", "2024", None)
    assert found(cv(entry, skills=["Kuberntes"]), summary=summary) == []
