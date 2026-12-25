"""What we make of a person, and how the score of a job comes about."""

from datetime import date

import pytest

from landswell.matching.person import DEFAULT_WEIGHTS, level_after
from landswell.matching.related import nearest
from landswell.matching.score import POSSIBLE, STRONG, score
from tests.matching_helpers import TODAY, ad, item, parts, person

# The person


def test_skills_come_from_the_whole_profile() -> None:
    found = person(
        profile_parts=parts(
            skills=["Python", "FastAPI", "React"],
            jobs=[("Web Developer", "2024-01", None, ["Moved the services to Kubernetes"])],
        )
    ).skills
    # Listed, mentioned in a job, and what those bring along.
    assert {"python", "kubernetes", "containers"} <= found
    assert {"back-end-development", "front-end-development", "full-stack-development"} <= found
    assert "apache-spark" not in found


def test_years_count_related_work_once() -> None:
    jobs = [
        ("Data Engineer", "2024-12", None, []),
        ("Backend Developer", "2023-12", "2024-11", []),
        # At the same time as the one above.
        ("Freelance Data Engineer", "2024-01", "2024-06", []),
        ("Data Engineering Intern", "2023-06", "2023-11", []),
        ("Barista", "2020-01", "2021-12", []),
        ("Waiter", "2019-01", "2019-12", []),
    ]
    # Two years and two halves: the internship and three years of titles we can't place.
    found = person(profile_parts=parts(jobs=jobs), today=date(2025, 12, 5)).years
    assert found == pytest.approx(1 + 1 + 0.25 + 1.5, abs=0.1)


def test_the_level_follows_the_years_unless_it_is_given() -> None:
    assert level_after(0) == 1
    assert level_after(4) == pytest.approx(2.5)
    assert level_after(30) == 4
    assert person().level_given is False
    assert person(seniority="lead").level == 4


def test_what_someone_wants_can_come_from_their_headline_or_their_jobs() -> None:
    assert person(job_titles=["Backend Developer", "ML Engineer"]).wanted == ("backend", "ml")
    assert person(job_titles=[]).wanted == ("data_engineering",)


def test_a_degree_that_is_nearly_done_counts() -> None:
    def degree(*more: tuple[str, str | None, str | None]) -> str | None:
        items = [item("education", *entry) for entry in more]
        return person(profile_parts=parts(more=items)).degree

    assert degree(("BSc in Physics", "2015", "2018")) == "bachelor"
    assert (
        degree(("BSc", "2015", "2018"), ("MSc in Data Science", "2025-09", "2027-06")) == "master"
    )
    assert degree(("BSc", "2015", "2018"), ("MSc in Data Science", "2026-09", None)) == "bachelor"
    assert degree(("Studies in Physics", "2015", "2018")) == "any"
    assert degree() is None


# Related skills


def test_related_skills_are_worth_a_part() -> None:
    assert nearest("azure", {"aws", "python"}) == ("aws", 0.4)
    assert nearest("google-cloud", {"python"}) is None
    # Someone who writes C++ knows objects. Someone who knows objects may not write C++.
    assert nearest("object-oriented-programming", {"cpp"}) == ("cpp", 0.7)
    assert nearest("cpp", {"object-oriented-programming"}) is None


# The score


def test_a_job_that_fits_is_a_strong_match() -> None:
    fit = score(person(), ad())
    assert fit.total >= STRONG
    assert fit.total == fit.points
    assert fit.limits == ()
    assert [ask.met_by for ask in fit.skills.asks if ask.must] == [
        ("python",), ("sql",), ("apache-spark",), ("aws",),
    ]  # fmt: skip


def test_one_of_a_choice_is_enough_and_related_skills_count_a_little() -> None:
    fit = score(person(), ad(must=["Java, Python or Go", "Google Cloud", "Kafka", "Terraform"]))
    by_first = {ask.skills[0]: ask for ask in fit.skills.asks if ask.must}
    assert by_first["java"].credit == 1
    assert by_first["java"].met_by == ("python",)
    assert by_first["google-cloud"].met_by == ("aws",)
    assert 0 < by_first["google-cloud"].credit < 0.5
    assert by_first["terraform"].credit == 0


def test_a_skill_in_detail_is_asked_for_once() -> None:
    def asked(*must: str, nice: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
        found = ad("Developer", must, nice)
        return [ask.skills for ask in score(person(), found).skills.asks if ask.must]

    assert asked("AWS (EC2, S3, RDS)", "Python", "Kotlin") == [("aws",), ("python",), ("kotlin",)]
    assert asked("Good at Jest", "Vitest") == [("jest",)]
    assert asked("CI/CD tools such as Jenkins or CircleCI") == [("ci-cd",)]
    assert asked("Azure or Google Cloud") == [("azure", "google-cloud")]
    # It's as firm as the firmest line about it.
    assert asked("Ubuntu servers", nice=("Linux",)) == [("linux",)]


def test_details_come_with_the_whole() -> None:
    fit = score(person(), ad(must=["EC2 and S3", "AWS Lambda", "Azure Functions"]))
    credit = {ask.skills[0]: ask.credit for ask in fit.skills.asks if ask.must}
    assert credit["amazon-ec2"] == credit["amazon-s3"] == 1
    assert 0.8 < credit["aws-lambda"] < 1
    assert credit["azure-functions"] == 0


def test_skills_in_the_persons_own_words() -> None:
    own = parts(skills=["Java 17", "AWS (S3, EC2)", "Python"])
    assert {"java", "aws", "amazon-s3", "python"} <= person(profile_parts=own).skills


def test_missing_most_of_the_skills_holds_a_job_down() -> None:
    few = score(person(), ad(must=["Java", "Oracle Database", "Kubernetes", "Angular"]))
    assert [limit.name for limit in few.limits] == ["skills"]
    assert few.total <= 50
    assert few.points > few.total
    # Someone who switches the limit off sees the plain points.
    without = score(person(limit_skills=False), ad(must=["Java", "Oracle Database", "Angular"]))
    assert without.limits == ()


@pytest.mark.parametrize(
    ("line", "name", "cap"),
    [
        ("Fluent Finnish", "language", 40),
        ("Finnish is a plus", None, 100),
        ("Fluent English", None, 100),
    ],
)
def test_a_language_someone_does_not_speak(line: str, name: str | None, cap: int) -> None:
    fit = score(person(), ad(must=["Python", "SQL", "Spark", line]))
    assert fit.total <= cap
    assert [limit.name for limit in fit.limits] == ([name] if name else [])


def test_an_ad_in_finnish_may_need_finnish() -> None:
    fit = score(person(), ad(must=["Python", "SQL", "Spark"], language="fi"))
    assert [(limit.name, limit.certain) for limit in fit.limits] == [("language", False)]
    assert fit.total < POSSIBLE + 6


def test_a_job_far_above_someones_level() -> None:
    fit = score(person(), ad("Principal Data Engineer", ["10+ years of experience", "Python"]))
    assert fit.limits[0].name == "level"
    assert fit.total <= 50
    assert fit.experience.years_asked == 10
    senior = score(person(seniority="mid"), ad("Senior Data Engineer", ["Python", "SQL", "Spark"]))
    assert senior.limits == ()


def test_another_line_of_work_is_never_a_match() -> None:
    fit = score(person(), ad("Account Executive", ["Fluent English"]))
    assert fit.limits[0].name == "role"
    assert fit.total <= 35
    # Whether the text sounds close or not.
    assert score(person(), ad("Account Executive", ["Fluent English"]), 1.0).total <= 35


def test_the_meaning_of_the_text_moves_the_role_part() -> None:
    far, close = (score(person(), ad("Backend Engineer"), meaning) for meaning in (0.0, 1.0))
    assert far.role.value < score(person(), ad("Backend Engineer")).role.value < close.role.value
    unknown = score(person(), ad("Barista"), 0.9)
    assert unknown.role.closeness is None
    assert unknown.role.value == 0.9


@pytest.mark.parametrize(
    ("meaning", "certain", "most"), [(None, False, 65), (0.4, False, 65), (0.1, True, 35)]
)
def test_the_text_settles_what_an_unknown_title_leaves_open(
    meaning: float | None, certain: bool, most: int
) -> None:
    fit = score(person(), ad("Licensed Therapist", ["Fluent English"]), meaning)
    assert [(limit.name, limit.certain) for limit in fit.limits] == [("role", certain)]
    assert fit.total <= most


@pytest.mark.parametrize(
    ("wanted", "location", "fields", "reason"),
    [
        (["Helsinki"], "Helsinki, Finland", {}, "city"),
        (["Helsinki"], "Espoo, Finland", {}, "nearby"),
        (["Finland"], "Tampere, Finland", {}, "country"),
        (["Helsinki"], "Berlin, Germany", {}, "elsewhere"),
        (["Helsinki"], "Finland", {}, "country"),
        (["Helsinki"], "", {"work_mode": "remote", "location_scope": "europe"}, "remote"),
        (["Helsinki"], "Germany", {"work_mode": "remote"}, "elsewhere"),
        (["Europe"], "Berlin, Germany", {}, "country"),
        ([], "Tampere, Finland", {}, "home"),
        ([], "Berlin, Germany", {}, "anywhere"),
        (["Helsinki"], "", {}, "unknown"),
    ],
)
def test_places(wanted: list[str], location: str, fields: dict[str, str], reason: str) -> None:
    fit = score(person(locations=wanted), ad(location=location, **fields))  # type: ignore[arg-type]
    assert fit.place.reason == reason
    assert fit.place.in_my_places == (reason != "elsewhere")


def test_the_wrong_kind_of_contract_counts_against_a_job() -> None:
    someone = person(work_modes=["remote"], employment_types=["full_time"])
    fit = score(someone, ad(work_mode="onsite", employment_type="internship"))
    assert (fit.place.mode_fits, fit.place.type_fits) == (False, False)
    assert fit.place.value < 0.3


def test_degrees() -> None:
    def value(line: str) -> float:
        return score(person(), ad(must=["Python", line])).education.value

    assert value("SQL") == 1
    assert value("BSc in Computer Science") == 1
    assert value("PhD in Computer Science") < 0.5
    assert value("PhD in Computer Science or equivalent experience") == 0.8


def test_weights_and_limits_are_the_persons_own() -> None:
    far_away = ad(location="Berlin, Germany")
    usual = score(person(), far_away)
    careless = score(person(weights={"place": 0}), far_away)
    assert careless.total > usual.total
    assert person(weights={"place": 0}).weights == DEFAULT_WEIGHTS | {"place": 0}
    # Nothing counts: no division by zero.
    assert score(person(weights=dict.fromkeys(DEFAULT_WEIGHTS, 0)), far_away).total == 0


def test_the_same_job_always_gets_the_same_score() -> None:
    assert score(person(today=TODAY), ad()) == score(person(today=TODAY), ad())
