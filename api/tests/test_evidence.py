"""What the job page says: which line of a profile answers which line of an ad, and why a
score is what it is."""

from dataclasses import replace

import pytest

from landswell.matching.evidence import MAX_QUOTE, Answer, Evidence, Fact
from landswell.matching.person import Person
from landswell.matching.score import PARTS, Ad, score
from landswell.matching.words import (
    explain_limit,
    explain_part,
    limit_label,
    points_of,
    strength,
)
from landswell.reading.requirements import years_in
from tests.matching_helpers import LANGUAGES, ad, item, parts, person


def answer(line: str, **fields: object) -> Answer:
    """What the made-up person's profile says to one line of requirements."""
    profile_parts = parts(**fields)  # type: ignore[arg-type]
    found = ad(must=[line, "Something else entirely"])
    stored = next(kept for kept in found.must if kept["text"] == line)
    return Evidence(person(profile_parts=profile_parts), profile_parts).answer(stored)


def test_a_skill_is_answered_with_the_persons_own_words() -> None:
    found = answer("Python and Spark in production")

    assert found.met == "yes"
    assert found.facts == (
        Fact(
            "Python and Apache Spark",
            "yes",
            "Built pipelines in Python and Spark",
            "Data Engineer, Some Company",
            quoted=True,
        ),
    )


def test_a_skill_that_is_only_on_the_list_says_so() -> None:
    assert answer("Good knowledge of Airflow").facts == (
        Fact("Apache Airflow", "yes", "in your skills"),
    )
    # Knowing Docker is knowing containers.
    assert answer("Experience with containers").facts == (
        Fact("Containers", "yes", "you know Docker"),
    )


def test_half_of_a_line_and_a_related_skill() -> None:
    found = answer("Python and Kubernetes")

    assert found.met == "partly"
    assert [(fact.label, fact.met) for fact in found.facts] == [
        ("Python", "yes"),
        ("Kubernetes", "partly"),
    ]
    assert found.facts[1].text == "not on your profile, but you know Docker"


def test_a_skill_in_detail() -> None:
    found = answer("AWS (EC2, S3, RDS)")

    assert found.met == "partly"
    assert found.facts == (
        Fact("AWS", "yes", "in your skills"),
        Fact("Amazon EC2 and Amazon S3", "yes", "you know AWS"),
        Fact("Amazon RDS", "partly", "not on your profile, but you know AWS"),
    )
    # They wrote two of them down themselves.
    [listed, _] = answer("AWS (EC2, S3, RDS)", skills=["AWS (S3, EC2)"]).facts
    assert listed == Fact("AWS, Amazon EC2 and Amazon S3", "yes", "in your skills")


def test_examples_of_what_someone_may_know() -> None:
    line = "CI/CD tools such as Jenkins or CircleCI"
    assert answer(line, skills=["GitHub Actions"]).facts == (
        Fact("CI/CD", "yes", "you know GitHub Actions"),
    )


def test_what_is_missing_is_named_in_one_place() -> None:
    found = answer("Kotlin, Swift, Unreal Engine, COBOL and Salesforce")

    assert found.met == "no"
    assert found.facts[-1].text == "not on your profile"
    assert found.facts[-1].label.endswith("and others")


def test_one_of_several_is_enough_when_the_line_says_so() -> None:
    found = answer("Python, Go or a similar language")

    assert found.met == "yes"
    assert [fact.label for fact in found.facts] == ["Python"]


@pytest.mark.parametrize(
    ("line", "met", "text"),
    [
        ("3+ years of professional experience", "yes", "6 years of related work"),
        ("At least 7 years of experience in the field", "partly", "6 years of related work"),
        ("10+ years of experience", "no", "6 years of related work"),
    ],
)
def test_years(line: str, met: str, text: str) -> None:
    found = answer(line)

    assert (found.met, found.facts[0].label, found.facts[0].text) == (met, "Experience", text)


def test_degrees() -> None:
    found = answer("A bachelor's or master's degree in computer science")
    assert found.facts == (
        Fact("Degree", "yes", "MSc in Computer Science", "Some Company", quoted=True),
    )
    assert answer("PhD in machine learning").met == "no"
    assert answer("Master's degree in any field", more=[]).facts == (
        Fact("Degree", "no", "none on your profile"),
    )


def test_languages() -> None:
    assert answer("Fluent English").facts == (Fact("English", "yes", "your level is C1"),)
    assert answer("Fluent Finnish").facts == (Fact("Finnish", "no", "your level is A2"),)
    assert answer("Fluent Swedish").facts == (Fact("Swedish", "no", "not on your profile"),)


def test_a_missing_plus_does_not_spoil_a_line_of_must_haves() -> None:
    found = answer("Fluent English. Finnish is an advantage.")

    assert found.met == "yes"
    assert [(fact.label, fact.met) for fact in found.facts] == [
        ("English", "yes"),
        ("Finnish", "no"),
    ]


def test_certificates_need_a_certificate() -> None:
    line = "AWS certification such as Solutions Architect"
    assert answer(line).facts == (Fact("Certificate", "no", "none of these on your profile"),)

    certificate = item(
        "certificate", "AWS Certified Solutions Architect", "2024", None, organization="Amazon"
    )
    assert answer(line, more=[certificate]).facts == (
        Fact("Certificate", "yes", "AWS Certified Solutions Architect", "Amazon", quoted=True),
    )


def test_lines_that_cannot_be_compared_say_nothing() -> None:
    assert answer("A curious mind and a kind heart") == Answer(None, ())


def test_long_points_are_cut_to_the_part_that_matters() -> None:
    before = "Worked with a team of nine on reports for the finance department every month. "
    long = f"{before * 3}Moved nightly jobs to Airflow, which cut the wait by half. {before * 2}"
    jobs = [("Data Engineer", "2022-01", None, [long.strip()])]
    quote = answer("Airflow", jobs=jobs).facts[0]

    assert quote.quoted
    assert quote.text == "Moved nightly jobs to Airflow, which cut the wait by half."

    endless = f"{'and more words ' * 20}with Airflow {'and more words ' * 20}".strip()
    quote = answer("Airflow", jobs=[("Data Engineer", "2022-01", None, [endless])]).facts[0]
    assert "Airflow" in quote.text
    assert quote.text.startswith("\u2026")
    assert quote.text.endswith("\u2026")
    assert len(quote.text) <= MAX_QUOTE + 2


@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("5+ years of experience with Python", 5),
        ("Vähintään 3 vuoden kokemus ohjelmistokehityksestä", 3),
        ("Python and SQL", None),
    ],
)
def test_years_in_a_line(text: str, years: int | None) -> None:
    assert years_in(text) == years


# The score in sentences


def sentences(someone: Person, one: Ad, meaning: float | None = None) -> dict[str, str]:
    fit = score(someone, one, meaning)
    return {part: explain_part(part, fit, one, someone) for part in PARTS}


def test_every_part_says_what_it_rests_on() -> None:
    one = ad(
        must=["5+ years with Python", "SQL", "Kafka", "Bachelor's degree", "Fluent English"],
        nice=["Terraform"],
    )
    said = sentences(person(), one, meaning=0.9)

    assert said == {
        "skills": "You meet 2 of its 3 skill requirements.",
        "experience": "It asks for 5 years, and you have 6 years.",
        "role": "It's data engineering work, which is what you look for. "
        "The text of the ad is close to your profile.",
        "languages": "It needs English, and your level is C1.",
        "place": "Helsinki is on your list of places.",
        "education": "It asks for a bachelor's degree, and you have a master's degree.",
    }


@pytest.mark.parametrize(
    ("must", "nice", "text"),
    [
        (["Python"], [], "It asks for Python, and you have it."),
        (["Kotlin"], [], "It asks for Kotlin, which you don't have."),
        (["Python", "SQL"], [], "You meet both of its skill requirements."),
        (
            ["Python", "SQL", "AWS"],
            ["Kotlin", "Docker"],
            "You meet all 3 of its skill requirements. Of the 2 other skills it mentions, "
            "you have 1.",
        ),
        (["Kotlin", "COBOL"], [], "You meet none of its 2 skill requirements."),
        (["Azure", "COBOL"], [], "You meet none of its 2 skill requirements, but come close on 1."),
        (
            ["Python", "Azure"],
            [],
            "You meet 1 of its 2 skill requirements, and come close on 1 more.",
        ),
        ([], ["Python", "SQL"], "You have both skills it mentions."),
        ([], ["Python", "Kotlin"], "You have 1 of the 2 skills it mentions."),
    ],
)
def test_the_sentence_about_skills(must: list[str], nice: list[str], text: str) -> None:
    assert sentences(person(), ad("Engineer", must, nice))["skills"] == text


def test_an_ad_that_says_little() -> None:
    one = ad("Wizard", must=["A curious mind"], location="")
    said = sentences(person(), one)

    assert said["skills"] == "The ad names no skills we know."
    assert said["experience"] == "The ad doesn't say how much experience it needs."
    assert said["role"] == "The title doesn't name a kind of work we know."
    assert said["place"] == "The ad doesn't say where the job is."
    assert said["education"] == "It doesn't ask for a degree."


def test_places_in_words() -> None:
    def place(location: str, **fields: object) -> str:
        return sentences(
            person(locations=["Helsinki", "Tampere", "Sweden"], work_modes=["hybrid"]),
            ad(location=location, **fields),  # type: ignore[arg-type]
        )["place"]

    assert place("Espoo, Finland") == "Espoo is close to Helsinki."
    assert place("Stockholm, Sweden") == "It's in Stockholm, which fits your places."
    assert place("Berlin, Germany") == "It's outside the places you picked."
    assert place("Helsinki, Finland", work_mode="onsite") == (
        "Helsinki is on your list of places. It's on-site, which you didn't pick."
    )
    both = Ad("Data Engineer", cities=["Helsinki", "Tampere"], countries=["FI"])
    said = sentences(person(locations=["Helsinki", "Tampere"]), both)["place"]
    assert said == "Helsinki and Tampere are on your list of places."


def test_limits_in_words() -> None:
    def limits(one: Ad, someone: Person | None = None) -> list[tuple[str, str]]:
        fit = score(someone or person(), one)
        return [(limit_label(limit, fit), explain_limit(limit, fit)) for limit in fit.limits]

    assert limits(ad(must=["Fluent Finnish", "Python"])) == [
        ("Blocked by language (Finnish)", "The job needs Finnish.")
    ]
    assert limits(ad("Data Engineer", must=["Python"], language="de")) == [
        ("Probably needs German", "The job probably needs German.")
    ]
    assert limits(ad("Head of Data Engineering", must=["Python"], years=12))[0] == (
        "Far above your level",
        "The job is far above your level.",
    )
    assert limits(ad("Account Executive", must=["Closing deals"]))[0] == (
        "Another line of work",
        "This is another line of work than the one you look for.",
    )
    few = limits(ad(must=["Kotlin", "COBOL", "C++", "Ruby on Rails"]))
    assert few[0] == ("You have few of its skills", "You have few of its must-have skills.")


def test_points_add_up_to_the_score() -> None:
    one = ad(must=["5+ years with Python", "Kafka", "Kotlin", "Fluent Finnish"], nice=["Terraform"])
    for weights in (
        {"skills": 35, "experience": 20, "role": 15, "languages": 15, "place": 10, "education": 5},
        dict.fromkeys(PARTS, 10),
        {"skills": 50, "place": 45, "education": 5},
    ):
        someone = replace(person(), weights=weights)
        for meaning in (None, 0.0, 0.37, 1.0):
            fit = score(someone, one, meaning)
            points = points_of(someone, fit)

            assert sum(brings for brings, _ in points.values()) == fit.points
            assert sum(most for _, most in points.values()) == 100
            assert all(0 <= brings <= most for brings, most in points.values())


def test_strength_words() -> None:
    assert [strength(value) for value in (100, 75, 74, 55, 54, 0)] == [
        "strong",
        "strong",
        "possible",
        "possible",
        "weak",
        "weak",
    ]


def test_someone_without_languages_on_their_profile() -> None:
    profile_parts = parts(languages={})
    said = sentences(person(profile_parts=profile_parts), ad(must=["Fluent English", "Python"]))

    assert "en" in LANGUAGES
    assert said["languages"].startswith("It needs English")
