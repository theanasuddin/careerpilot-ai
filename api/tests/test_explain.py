"""What a model may say about a match, and what gets thrown away."""

import pytest

from careerpilot.db.models import Job, JobRequirements, ProfileItem
from careerpilot.matching.explain import (
    MAX_LINE,
    Explained,
    Line,
    Point,
    Review,
    Sources,
    read_sources,
    review,
    time_of,
)
from careerpilot.reading.skills import catalog
from tests.matching_helpers import item, parts, person

SOURCES = Sources(
    ad=(
        Line("Data Engineer at Acme in Helsinki"),
        Line("Python and Spark in production", "Must have"),
        Line("5 years of experience", "Must have"),
        Line("Kubernetes", "A plus"),
        Line("Build the pipelines that our analysts trust", "The work"),
    ),
    profile=(
        Line("Data Engineer, Some Company (since 2023-01)"),
        Line("Built pipelines in Python and Spark", "Data Engineer, Some Company"),
        Line("Moved 72M+ rows a day", "Data Engineer, Some Company"),
    ),
    met=(None, "yes", "partly", "no", None),
)
SKILLS = frozenset({"python", "apache-spark"})
THEY, YOU = "They want Python and Spark", "You built pipelines in Python and Spark"


def ask(
    kind: str,
    they: str = THEY,
    you: str = YOU,
    *,
    ad: tuple[int, ...] = (2,),
    profile: tuple[int, ...] = (2,),
) -> Review:
    point = Point(ad=[*ad], they=they, profile=[*profile], you=you)
    lists: dict[str, list[Point]] = {"fits": [], "gaps": [], "lead_with": []}
    lists[kind].append(point)
    return review(Explained(**lists), SOURCES, SKILLS)


def why(found: Review) -> str | None:
    return found.dropped[0].why if found.dropped else None


def test_a_point_keeps_the_lines_it_rests_on() -> None:
    assert ask("fits").points == [
        {
            "kind": "fit",
            "they": "They want Python and Spark.",
            "you": "You built pipelines in Python and Spark.",
            "ad": [{"text": "Python and Spark in production", "where": "Must have"}],
            "profile": [
                {
                    "text": "Built pipelines in Python and Spark",
                    "where": "Data Engineer, Some Company",
                }
            ],
        }
    ]


def test_points_that_do_not_hold_up() -> None:
    production = ask("fits", you="You run Python in production")
    assert why(production) == "not on the profile: production"
    assert why(ask("fits", you="You built pipelines in Scala")) == "not on the profile: Scala"
    assert why(ask("lead_with", you="You moved 90M rows a day")) == "not on the profile: 90M"
    assert why(ask("fits", they="They want Kafka")) == "not in the ad: Apache Kafka"
    assert (
        why(ask("fits", you="You wrote Python at Example Oy")) == "not on the profile: Example, Oy"
    )
    assert why(ask("fits", they="They sell Python to Nokia")) == "not in the ad: Nokia"
    assert why(ask("fits", they="They move many rows a day")) == "not in the ad: move, rows"
    assert why(ask("fits", you="")) == "half of it is missing"
    assert why(ask("fits", you="You build things. " * 20)) == "too long"


def test_points_without_a_line() -> None:
    # Numbers that don't exist, for sentences with nothing in them to look up.
    you = ask("fits", you="You like to learn", profile=(9,))
    assert why(you) == "not on the profile: names no line"
    assert why(ask("fits", they="They want to grow", ad=(0,))) == "not in the ad: names no line"


def test_a_gap_must_be_missing() -> None:
    kubernetes = ask("gaps", they="They'd like Kubernetes", you="", ad=(4,), profile=())
    assert kubernetes.points[0]["you"] == ""
    assert kubernetes.points[0]["profile"] == []
    # What the page calls met can't be missing, and neither can what the profile says too.
    met = "it's on the profile"
    assert why(ask("gaps", they="They run it in production", you="", ad=(2,))) == met
    assert why(ask("gaps", they="They build Python pipelines", you="", ad=(5,))) == met


def test_a_gap_can_be_about_a_skill_someone_has() -> None:
    sources = Sources(
        ad=(
            Line("Strong Python", "Must have"),
            Line("2+ years of deploying machine learning models to production", "Must have"),
        ),
        profile=(Line("Trained a PyTorch model in Python", "Course project"),),
    )
    skills = frozenset({"python", "pytorch", "machine-learning"})
    they = ("They want strong Python", "They want machine learning models in production")
    gaps = [Point(ad=[1, 2], they=half, profile=[], you="") for half in they]
    found = review(Explained(fits=[], gaps=gaps, lead_with=[]), sources, skills)

    assert [point["they"] for point in found.points] == [f"{they[1]}."]
    assert why(found) == "it's on the profile"


def test_a_gap_can_name_the_closest_thing() -> None:
    moved = "You moved 72M+ rows a day"
    closest = ask("gaps", they="They ask for 5 years", you=moved, ad=(3,), profile=(3,))
    assert [line["text"] for line in closest.points[0]["profile"]] == ["Moved 72M+ rows a day"]

    # Without the half that doesn't hold up, the gap itself still stands.
    made_up = ask("gaps", they="They ask for 5 years", you="You run Kubernetes", ad=(3,))
    assert (made_up.points[0]["you"], made_up.dropped) == ("", [])


def test_a_reason_needs_more_than_a_line_that_is_missing() -> None:
    kubernetes = ask("fits", they="They'd like Kubernetes", ad=(4,))
    assert why(kubernetes) == "the profile has nothing for it"


def test_dashes_and_loose_ends_are_tidied() -> None:
    found = ask("fits", you="you built pipelines \u2014 in Python - and Spark")

    assert found.points[0]["you"] == "You built pipelines, in Python, and Spark."


def test_line_numbers_are_taken_out_of_sentences() -> None:
    found = ask("fits", they=f"{THEY} (ad 2).", you="You use Python [lines 2, 3] and Spark (2, 3)")

    assert found.points[0]["they"] == f"{THEY}."
    assert found.points[0]["you"] == "You use Python and Spark."


def test_only_so_many_points_and_none_twice() -> None:
    fits = [
        Point(ad=[2], they=THEY, profile=[2], you=f"You built pipelines in Python {word}")
        for word in ("well", "once", "again", "often", "once")
    ]
    lead = Point(ad=[2], they=THEY, profile=[2], you=YOU)
    found = review(Explained(fits=fits, gaps=[], lead_with=[lead, lead]), SOURCES, SKILLS)

    assert [point["kind"] for point in found.points] == ["fit"] * 3 + ["lead"]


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
        must=[
            {"text": "Hyv\u00e4  suomen kielen taito", **line},
            {"text": "x " * 400, **line},
            {"text": "3 years of experience", **line},
        ],
        nice=[{"text": "Kafka", **line, "skills": ["apache-kafka"]}],
        english={"lines": {"Hyv\u00e4  suomen kielen taito": "Good Finnish"}},
    )
    profile_parts = parts(
        jobs=[("Data Engineer", "2023-01", None, ["Ask me at me@example.com or +358 40 1234567"])],
        more=[item("project", "Chess bot", None, None, organization=None)],
    )
    sources = read_sources(job, found, person(profile_parts=profile_parts), profile_parts)

    assert [str(line) for line in sources.ad][:2] == [
        "Data Engineer at Acme in Helsinki",
        "Must have: Good Finnish",
    ]
    assert sources.ad[-1] == Line("Build pipelines", "The work")
    assert max(len(line.text) for line in sources.ad) <= MAX_LINE
    # What the rules say about each line: the profile has Finnish at A2 and nothing on Kafka.
    assert sources.met == (None, "no", None, "yes", "no", None)
    theirs = "\n".join(str(line) for line in sources.profile)
    assert "Data Engineer, Some Company (since January 2023)" in theirs
    assert "example.com" not in theirs
    assert "1234567" not in theirs
    assert "Languages: English C1, Finnish A2" in theirs


def test_long_lists_of_skills_are_not_cut() -> None:
    names = [skill.name for skill in list(catalog().skills.values())[:30]]
    profile_parts = parts(skills=names)
    job = Job(title="Data Engineer", company_name="Acme", description_html="")
    found = JobRequirements(must=[], nice=[])
    sources = read_sources(job, found, person(profile_parts=profile_parts), profile_parts)

    lines = [line.text for line in sources.profile if line.where == "Skills"]
    assert len(lines) == 3
    assert ", ".join(lines).split(", ") == names


def test_the_hash_follows_the_lines() -> None:
    changed = Sources(ad=SOURCES.ad, profile=SOURCES.profile[:-1])

    assert SOURCES.hash == Sources(ad=SOURCES.ad, profile=SOURCES.profile).hash
    assert SOURCES.hash != changed.hash


@pytest.mark.parametrize(
    ("start", "end", "now", "said"),
    [
        ("2024-08", None, True, "since August 2024"),
        ("2022-09", "2024-05", False, "September 2022 to May 2024"),
        ("2019", "2021", False, "2019 to 2021"),
        ("2023", "2023", False, "2023"),
        (None, None, True, "now"),
        (None, "2020-01", False, "January 2020"),
        (None, None, False, ""),
    ],
)
def test_dates_are_in_words(start: str | None, end: str | None, now: bool, said: str) -> None:
    """Models copy a date as it stands, and nobody writes 2024-08 in a letter."""
    assert time_of(ProfileItem(start_date=start, end_date=end, is_current=now)) == said
