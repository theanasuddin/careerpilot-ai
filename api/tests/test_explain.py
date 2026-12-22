"""What a model may say about a match, and what gets thrown away."""

from typing import Any

import pytest

from careerpilot.db.models import Job, JobRequirements
from careerpilot.matching.explain import (
    MAX_LINE,
    Explained,
    Point,
    Source,
    Sources,
    checked_points,
    read_sources,
)
from tests.matching_helpers import item, parts, person

SOURCES = Sources(
    ad=(
        Source("Data Engineer at Acme in Helsinki"),
        Source("Python and Spark in production", "Must have"),
        Source("5 years of experience", "Must have"),
        Source("Kubernetes", "A plus"),
    ),
    profile=(
        Source("Data Engineer, Some Company (since 2023-01)"),
        Source("Built pipelines in Python and Spark", "Data Engineer, Some Company"),
        Source("Moved 72M+ rows a day", "Data Engineer, Some Company"),
    ),
)
SKILLS = frozenset({"python", "apache-spark"})


def check(kind: str, text: str, ad: list[int], profile: list[int]) -> list[dict[str, Any]]:
    lists: dict[str, list[Point]] = {"fits": [], "gaps": [], "lead_with": []}
    lists[kind].append(Point(text=text, ad=ad, profile=profile))
    return checked_points(Explained(**lists), SOURCES, SKILLS)


def test_a_point_keeps_the_lines_it_rests_on() -> None:
    assert check("fits", "You already run Python and Spark pipelines", [2], [2]) == [
        {
            "kind": "fit",
            "text": "You already run Python and Spark pipelines.",
            "ad": [{"text": "Python and Spark in production", "where": "Must have"}],
            "profile": [
                {
                    "text": "Built pipelines in Python and Spark",
                    "where": "Data Engineer, Some Company",
                }
            ],
        }
    ]


@pytest.mark.parametrize(
    ("text", "ad", "profile"),
    [
        # A skill that none of its lines mention.
        ("You built the pipelines in Scala.", [2], [2]),
        # A number that isn't there.
        ("You moved 90M rows a day with Python.", [2], [3]),
        # No line of the profile, or one that doesn't exist.
        ("You know Python.", [2], []),
        ("You know Python.", [2], [9]),
        ("You know Python.", [0], [2]),
        ("", [2], [2]),
        ("word " * 80, [2], [2]),
    ],
)
def test_points_that_do_not_hold_up(text: str, ad: list[int], profile: list[int]) -> None:
    assert check("fits", text, ad, profile) == []


def test_numbers_and_skills_may_come_from_either_side() -> None:
    assert check("fits", "Your 72M+ rows a day are the scale they mean by production.", [2], [3])
    assert check("gaps", "They ask for 5 years, more than your profile shows.", [3], [])


def test_a_gap_must_be_missing() -> None:
    assert check("gaps", "They'd like Kubernetes, which your profile doesn't show.", [4], [])
    assert check("gaps", "Your profile doesn't show Python.", [2], []) == []


def test_dashes_and_loose_ends_are_tidied() -> None:
    found = check("fits", "you use Python \u2014 and Spark - every day", [2], [2])

    assert found[0]["text"] == "You use Python, and Spark, every day."


def test_only_so_many_points() -> None:
    point = Point(text="You use Python.", ad=[2], profile=[2])
    found = checked_points(
        Explained(fits=[point] * 6, gaps=[], lead_with=[point] * 4), SOURCES, SKILLS
    )

    assert [kept["kind"] for kept in found] == ["fit"] * 3 + ["lead"] * 2


def test_the_model_gets_no_contact_details_and_no_endless_lines() -> None:
    job = Job(
        title="Data Engineer",
        company_name="Acme",
        location_text="Helsinki",
        description_html="<h3>What you'll do</h3><ul><li>Build pipelines</li></ul>"
        "<h3>Benefits</h3><ul><li>Free lunch</li></ul>",
    )
    line = {"skills": [], "optional": [], "any_of": False}
    found = JobRequirements(
        must=[{"text": "Hyv\u00e4 suomi", **line}, {"text": "x " * 400, **line}],
        nice=[{"text": "Kafka", **line}],
        english={"lines": {"Hyv\u00e4 suomi": "Good Finnish"}},
    )
    profile_parts = parts(
        jobs=[("Data Engineer", "2023-01", None, ["Ask me at me@example.com or +358 40 1234567"])],
        more=[item("project", "Chess bot", None, None, organization=None)],
    )
    sources = read_sources(job, found, person(profile_parts=profile_parts), profile_parts)

    assert [line.as_line() for line in sources.ad][:2] == [
        "Data Engineer at Acme in Helsinki",
        "Must have: Good Finnish",
    ]
    assert sources.ad[-1] == Source("Build pipelines", "The work")
    assert max(len(line.text) for line in sources.ad) <= MAX_LINE
    theirs = "\n".join(line.as_line() for line in sources.profile)
    assert "Data Engineer, Some Company (since 2023-01)" in theirs
    assert "example.com" not in theirs
    assert "1234567" not in theirs
    assert "Languages: English C1, Finnish A2" in theirs


def test_the_hash_follows_the_lines() -> None:
    changed = Sources(ad=SOURCES.ad, profile=SOURCES.profile[:-1])

    assert SOURCES.hash == Sources(ad=SOURCES.ad, profile=SOURCES.profile).hash
    assert SOURCES.hash != changed.hash
