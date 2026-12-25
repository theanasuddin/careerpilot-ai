"""What a CV could do without when it's too long, and how much of that has to go."""

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from careerpilot.cv.changes import key_of, key_of_own
from careerpilot.cv.document import compose, without
from careerpilot.cv.shorter import spare
from careerpilot.db.models import ProfileItem
from careerpilot.profile.store import ProfileParts
from careerpilot.reading.skills import skill_named
from careerpilot.typeset.design import STYLES, StyleName
from careerpilot.typeset.fit import enough, fit
from careerpilot.typeset.paper import CvPaper, sender_of
from tests.matching_helpers import item, parts, profile

TODAY = date(2026, 12, 25)
ASKED = [found.slug for name in ("Python", "SQL", "Docker") if (found := skill_named(name))]
RARELY = "Jobs within your reach rarely ask for this."
OLD = "Ended more than ten years ago."


def job(title: str, start: str, end: str | None, *does: str) -> ProfileItem:
    return item("experience", title, start, end, highlights=list(does))


def other(kind: str, title: str, year: str | None, *does: str, **more: Any) -> ProfileItem:
    return item(kind, title, year, None, highlights=list(does), is_current=False, **more)


NOW = job("Backend Developer", "2021", None, "Builds services in Python and SQL")
BEFORE = job("Developer", "2016-02", "2020-12", "Kept a web shop going")
DEGREE = other("education", "MSc Computer Science", "2013")


def could_go(*items: ProfileItem, own: dict[str, list[str]] | None = None) -> dict[str, str]:
    """What could go from a CV with these, in order, each with the reason."""
    sections = [{"heading": heading, "lines": lines} for heading, lines in (own or {}).items()]
    names = {key_of(each): each.title for each in items}
    names |= {key_of_own(heading): heading for heading in own or {}}
    person = profile(own_sections=sections)
    everything = ProfileParts(items=list(items), skills=[], languages=[])
    return {names[each.key]: each.why for each in spare(person, everything, ASKED, TODAY)}


def test_what_goes_first() -> None:
    found = could_go(
        NOW,
        BEFORE,
        job("Waiter", "2009-05", "2010-08", "Served 80 guests a night"),
        other("project", "Bus map", "2024", "Shows live buses, in Docker"),
        other("project", "Choir website", "2023", "Tells singers where to be"),
        other("project", "Recipe finder", "2014", "Searches 3,000 recipes with Python and SQL"),
        other("project", "Weather station", "2012", "Measures the wind on a balcony"),
        other("certificate", "First aid", "2015"),
        other("volunteering", "Football coach", "2011", "Coached 20 children"),
        DEGREE,
        other("education", "High school diploma", "2007"),
        own={"References": ["Available on request"], "Interests": ["Choir singing"]},
    )
    assert list(found.items()) == [
        ("References", "Employers ask for them anyway."),
        # The oldest first.
        ("Waiter", OLD),
        ("Football coach", RARELY),
        ("Weather station", RARELY),
        ("First aid", RARELY),
        ("Interests", "They only help when they have to do with the job."),
        ("High school diploma", "Your degree says more."),
        ("Recipe finder", "Other parts of your CV show Python and SQL, too."),
    ]


def test_no_job_goes_from_between_two_others() -> None:
    waiter = job("Waiter", "2012-05", "2013-08", "Served 80 guests a night")
    first = job("Trainee", "2009-01", "2010-01", "Set up servers with Docker")
    assert could_go(NOW, BEFORE, waiter, first) == {}
    # Without what only the first one shows, both can go.
    again = job("Trainee", "2009-01", "2010-01", "Wrote reports with SQL")
    assert could_go(NOW, BEFORE, waiter, again) == {
        "Trainee": f"{OLD[:-1]}, and other parts of your CV show SQL, too.",
        "Waiter": OLD,
    }
    # Six years in one place say something, however long ago.
    nurse = job("Nurse", "2005-01", "2011-01", "Looked after 12 patients")
    assert could_go(NOW, BEFORE, waiter, nurse) == {}
    # After a long break the last two are all there is.
    assert could_go(waiter, again) == {}


def test_what_stays() -> None:
    assert not could_go(
        NOW,
        # A test of a language isn't about skills, and says a lot to an employer in Finland.
        other("certificate", "YKI, Finnish, level 4", "2017"),
        other("certificate", "Docker Certified Associate", "2015"),
        # The two latest projects, and what only an older one shows.
        other("project", "Choir website", "2023", "Tells singers where to be"),
        other("project", "Weather station", "2012", "Measures the wind on a balcony"),
        # Without a degree, school says something.
        other("education", "High school diploma", "2007"),
        own={
            "References": ["Anna Virtanen, Kuura Oy, +358 40 555 0101"],
            "Military service": ["Completed in 2008"],
        },
    )
    # What's off the CV already.
    waiter = job("Waiter", "2009-05", "2010-08")
    waiter.on_cv = False
    assert could_go(NOW, BEFORE, waiter) == {}


def test_projects_without_a_date() -> None:
    """The ones at the top of the profile matter most to someone."""
    projects = [other("project", f"Project {place}", None) for place in range(1, 5)]
    assert list(could_go(*projects)) == ["Project 4", "Project 3"]


# How much of it


def long_cv(*more: ProfileItem) -> CvPaper:
    person = profile(links=[])
    points = [f"Moved part {part} of a shop with 40,000 customers to services" for part in range(8)]
    jobs = [("Developer", f"20{year}-01", f"20{year + 1}-12", points) for year in (24, 22, 20, 18)]
    return CvPaper(compose(person, parts(jobs=jobs, more=more)), sender_of(person))


@pytest.mark.parametrize("style", ["classic", "timeline"])
async def test_as_little_as_possible_goes(style: StyleName) -> None:
    small = other("certificate", "First aid", "2015")
    large = [
        other("project", name, "2012", *[f"Did thing number {part} by hand" for part in range(12)])
        for name in ("Weather station", "Recipe finder", "Choir website")
    ]
    paper = long_cv(small, *large)
    design = replace(STYLES[style], pages=1)
    before = await fit(paper, design)
    assert before.crowded
    gone = await enough(paper, design, 1, [key_of(each) for each in (small, *large)])
    # The certificate comes first, but its one line doesn't make up for any of the projects.
    assert gone == [key_of(each) for each in large]
    after = await fit(replace(paper, cv=without(paper.cv, *gone)), design)
    assert after.fits and not after.crowded and after.squeeze.size < before.squeeze.size


async def test_when_it_cannot_be_enough() -> None:
    small = other("certificate", "First aid", "2015")
    paper = long_cv(small)
    longer = replace(paper, cv=replace(paper.cv, sections=paper.cv.sections * 3))
    design = replace(STYLES["classic"], pages=1)
    assert not (await fit(longer, design)).fits
    assert await enough(longer, design, 1, [key_of(small)]) == []
    # Nothing has to go when it fits.
    assert await enough(paper, design, 3, [key_of(small)]) == []
