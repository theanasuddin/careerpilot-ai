"""What the check of someone's CV finds, and what it leaves alone."""

import itertools
import re
from collections.abc import Iterable
from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from careerpilot.cv.noticed import MANY_TYPOS, Notice, notices
from careerpilot.db.models import Profile, ProfileItem
from careerpilot.profile.store import ProfileParts
from careerpilot.reading.skills import catalog
from careerpilot.typeset.design import STYLES, Design
from tests.matching_helpers import item, parts, profile

TODAY = date(2026, 12, 24)
CLASSIC = STYLES["classic"]
POINTS = [
    "Built the booking service in Python.",
    "Cut the search from 2 s to 300 ms.",
    "Moved four services to Docker.",
    "Wrote the page where residents change a booking.",
]
NOW = item("experience", "Developer", "2024-08", None, organization="Saunavuoro", highlights=POINTS)
BEFORE = item(
    "experience", "Trainee", "2022-06", "2024-05", organization="Suopursu", highlights=POINTS[:1]
)
MASTERS = item("education", "MSc Computer Science", "2020", "2022", organization="Tartu")
PLACES = re.compile(
    r"about-(?:full_name|phone|headline|city|links|summary)|skills|languages(?:-fi)?|experience|"
    r"education|design|"
    r"(?:experience|education|project)-\d-(?:points|start_date|title|organization)"
)


def person(**fields: Any) -> Profile:
    values: dict[str, Any] = {
        "full_name": "Mira Lind",
        "headline": "Backend developer",
        "summary": "I build backend services, and I like the part where a slow page gets fast.",
        "phone": "+358 40 555 0101",
        "city": "Tampere",
        "country": "Finland",
        "links": ["https://github.com/mira"],
    }
    return profile(**(values | fields))


def cv(
    *items: ProfileItem,
    skills: Iterable[str] = ("Python", "Docker"),
    languages: dict[str, str] | None = None,
) -> ProfileParts:
    spoken = {"en": "c1", "fi": "a2"} if languages is None else languages
    return parts(skills=skills, languages=spoken, jobs=(), more=items or (NOW, BEFORE, MASTERS))


def found(
    of: ProfileParts | None = None, design: Design = CLASSIC, **about: Any
) -> dict[str, Notice]:
    """The findings by their key, for a CV that's fine but for what a test changes."""
    each = notices(person(**about), of or cv(), design, TODAY)
    keys = {notice.key: notice for notice in each}
    assert len(keys) == len(each)
    assert all(PLACES.fullmatch(notice.where) for notice in each)
    return keys


def whats(of: ProfileParts | None = None, **about: Any) -> list[str]:
    return [notice.what for notice in found(of, **about).values()]


def job(start: str | None, end: str | None, *points: str, title: str = "Developer") -> ProfileItem:
    return item("experience", title, start, end, organization="Kelopuu", highlights=list(points))


def test_nothing_stands_out_in_a_good_one() -> None:
    assert found() == {}


def test_the_top_of_it() -> None:
    missing = found(
        full_name=None, phone=None, headline=None, summary=None, links=[], city=None, country=None
    )
    assert {key: notice.where for key, notice in missing.items()} == {
        "name": "about-full_name",
        "phone": "about-phone",
        "headline": "about-headline",
        "links": "about-links",
        "city": "about-city",
    }
    # Either of them says what someone does, and a country is enough of a place.
    assert found(headline=None) == found(summary=None) == found(city=None) == {}


def test_skills_and_languages() -> None:
    assert whats(cv(skills=(), languages={})) == [
        "It names no skills.",
        "It doesn't say which languages you speak.",
    ]
    english = cv(languages={"en": "c1"})
    assert list(found(english)) == ["finnish"]
    # A town is enough to know the country.
    assert list(found(english, country=None)) == ["finnish"]
    assert found(english, city="Berlin", country="Germany") == {}


def test_a_job_without_a_word_about_it() -> None:
    empty = job("2025-01", "2026-01")
    [notice] = found(cv(NOW, empty, BEFORE)).values()
    assert notice.what == "It doesn't say what you did as Developer at Kelopuu."
    assert (notice.where, notice.do) == ("experience-1-points", "Add it")
    # Nobody asks about what's long ago, or needs the same sentence three times.
    long_ago = job("2016", "2020", "Ran the shop."), job("2012", "2016-01")
    assert found(cv(NOW, BEFORE, MASTERS, *long_ago)) == {}
    [several] = found(cv(NOW, empty, job("2023", "2024-02"), job("2022-07", "2023-01"))).values()
    assert several.what == "3 of your jobs have nothing under them."


def test_dates() -> None:
    [undated] = found(cv(NOW, BEFORE, item("education", "BSc", None, None))).values()
    assert undated.what == "There's no date for BSc at Some Company."
    assert undated.where == "education-0-start_date"
    [years] = found(cv(NOW, job("2023", "2024", "Ran the shop."), BEFORE)).values()
    assert years.what == "Developer at Kelopuu has only years for dates."
    # Three years are three years, and nobody asks for the months of 2020.
    assert found(cv(NOW, BEFORE, job("2019", "2022", "Ran the shop."))) == {}
    assert found(cv(NOW, BEFORE, MASTERS, job("2019", "2020", "Ran the shop."))) == {}


@pytest.mark.parametrize(
    ("points", "said"),
    [
        (["Responsible for the help desk."], "One of your points begins with"),
        (["Was in charge of the shop.", "In charge of 3 people."], "2 of your points begin with"),
    ],
)
def test_duties_instead_of_work(points: list[str], said: str) -> None:
    [notice] = found(cv(NOW, job("2023-01", "2024-07", *points))).values()
    assert notice.what.startswith(said)
    assert notice.where == "experience-1-points"


@pytest.mark.parametrize(
    ("point", "counts"),
    [
        ("Ran forty pipelines a night.", True),
        ("Served 12k users.", True),
        ("Cut the costs by a third.", False),
        # These are names, and a year says when.
        ("Moved the files to S3 and Python 3 in 2023.", False),
        ("Sold it to B2B customers.", False),
    ],
)
def test_numbers(point: str, counts: bool) -> None:
    others = ["Built the shop.", "Wrote the tests.", "Kept the servers running."]
    assert ("numbers" in found(cv(job("2024-01", None, point, *others)))) is not counts
    # With only a few points, nobody misses one.
    assert found(cv(job("2024-01", None, point))) == {}


def test_the_same_word_first() -> None:
    same = ["Developed the shop.", "Developed 3 reports.", "Developed tests.", "Developed the API."]
    others = ["Fixed bugs.", "Ran the servers.", "Wrote the guide.", "Kept it fast."]
    now = job("2024-01", None, *same)
    [notice] = found(cv(now)).values()
    assert notice.what == "4 of your 4 points begin with \u201cDeveloped\u201d."
    assert list(found(cv(job("2024-01", None, *same, *others)))) == ["verb:developed"]
    # Less than a third of them.
    before = job("2022-01", "2023-12", *others, "Sold it."), job("2020-01", "2021-12", *others)
    assert found(cv(now, *before)) == {}


def test_the_summary() -> None:
    phrase = "I'm a highly motivated developer."
    [notice] = found(summary=phrase).values()
    assert notice.what == "Your summary says \u201chighly motivated\u201d."
    assert notice.where == "about-summary"
    assert whats(summary="I like fast pages. " * 25) == ["Your summary has 100 words."]


@pytest.mark.parametrize(
    ("items", "said"),
    [
        ([NOW, job("2020-01", "2023-01", "Ran it.")], "Between Jan 2023 and Aug 2024"),
        ([job("2020-01", "2025-06", "Ran it.")], "Nothing on it is newer than Jun 2025."),
        # Less than a year needs no words.
        ([NOW, job("2020-01", "2023-09", "Ran it.")], None),
        # With only years, it can be a month.
        ([NOW, job("2020", "2022", "Ran it."), job("2023", "2024-07", "Ran it.")], None),
        # Studies, time as a volunteer and projects are something, too.
        ([NOW, item("education", "MSc", "2022", None), job("2020-01", "2022-02", "Ran it.")], None),
        ([NOW, item("volunteering", "Coach", "2023-01", "2024-08"),
          job("2020-01", "2023-01", "Ran it.")], None),
        # Long ago.
        ([job("2014-01", None, "Ran it."), job("2009-01", "2011-01", "Ran it.")], None),
    ],
)  # fmt: skip
def test_gaps(items: list[ProfileItem], said: str | None) -> None:
    gaps = [notice for key, notice in found(cv(*items)).items() if key.startswith("gap")]
    assert [notice.what.startswith(said or "") for notice in gaps] == ([True] if said else [])


def test_the_newest_first() -> None:
    [notice] = found(cv(BEFORE, NOW)).values()
    assert notice.what == "Your jobs aren't in order, with the newest first."
    assert notice.where == "experience"
    bachelors = item("education", "BSc", "2017", "2020", organization="Tartu")
    assert list(found(cv(NOW, BEFORE, bachelors, MASTERS))) == ["order:studies"]
    # Two at the same time can stand either way.
    beside = job("2023-01", None, "Ran it.")
    assert found(cv(beside, NOW, BEFORE)) == found(cv(NOW, beside, BEFORE)) == {}


def test_too_much() -> None:
    long = "Moved the archive of the old system " * 8
    [notice] = found(cv(NOW, job("2023-01", "2024-07", long))).values()
    assert notice.what == "A point under Developer at Kelopuu has 56 words."
    [notice] = found(cv(NOW, job("2023-01", "2024-07", long, f"{long} too"))).values()
    assert notice.what == "2 of your points have more than 45 words."
    verbs = ["Built", "Cut", "Ran", "Wrote", "Fixed", "Moved", "Sold", "Kept", "Led"]
    many = [f"{verb} it." for verb in verbs]
    [notice] = found(cv(NOW, job("2023-01", "2024-07", *many))).values()
    assert notice.what == "There are 9 points under Developer at Kelopuu."


def test_more_skills_than_anyone_reads() -> None:
    many = cv(skills=[skill.name for skill in itertools.islice(catalog().skills.values(), 64)])
    [notice] = found(many).values()
    assert (notice.what, notice.where) == ("It names 64 skills.", "design")
    assert found(many, replace(CLASSIC, most_skills=30)) == {}


def test_typos_come_right_after_what_is_missing() -> None:
    keys = found(phone=None, headline="Backend develper", links=[])
    assert list(keys) == ["phone", "typo:develper", "links"]
    typo = keys["typo:develper"]
    assert (typo.word, typo.meant) == ("develper", ("developer",))
    assert typo.what == "\u201cdevelper\u201d looks like a typo."
    assert typo.why == "It's in the line under your name: \u201cBackend develper\u201d"
    assert (typo.where, typo.do) == ("about-headline", "Go there")
    # The next ones show once these are gone.
    wrong = (
        "recieved seperate managment developement documentaion succesful begginers tought sytem"
        " enviroment occured untill"
    )
    many = " ".join(f"It said {word}, and I put that right in the text." for word in wrong.split())
    assert sum(key.startswith("typo:") for key in found(summary=many)) == MANY_TYPOS


def test_a_project_without_a_word() -> None:
    [notice] = found(cv(NOW, BEFORE, item("project", "Bus map", "2024", "2024"))).values()
    assert (notice.what, notice.where) == ("Nothing says what Bus map is.", "project-0-points")


def test_what_is_not_on_it_is_nobodys_business() -> None:
    empty = job("2022-06", "2024-05", title="Develper")
    assert found(cv(NOW, empty, MASTERS)).keys() > {"typo:develper"}
    empty.on_cv = False
    # But the time it took is missing now.
    [notice] = found(cv(NOW, empty, MASTERS)).values()
    assert notice.what == "Between Dec 2022 and Aug 2024 there's nothing on it."
    # The places on the profile page count every entry.
    [notice] = found(cv(NOW, empty, job("2022-12", "2024-08"), MASTERS)).values()
    assert notice.where == "experience-2-points"
    sections = [{"heading": "Interests", "lines": ["Baroque musik"], "on_cv": False}]
    assert found(own_sections=sections) == {}


def test_what_someone_leaves_stays_left() -> None:
    """The keys don't depend on where something stands."""
    empty = job("2025-01", "2026-01")
    assert found(cv(NOW, empty, BEFORE)).keys() == found(cv(empty, NOW, BEFORE)).keys()
