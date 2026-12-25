"""What goes into a letter: which work it opens with, what both sides share, and the gap."""

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from landswell.letters.claims import Entry, Gap, Grounds, check_claims
from landswell.letters.plan import gap_in, plan_for
from landswell.llm.grounding import Line, skills_in
from landswell.reading.skills import find_skills
from tests.letter_helpers import grounds


def entry(title: str, *lines: str, place: str = "Havu", **more: Any) -> Entry:
    name = ", ".join(filter(None, [title, place]))
    told = tuple(map(Line, [title, *lines]))
    return Entry(name, (place,), told, title=title, place=place, **more)


def asking(
    *entries: Entry, must: Sequence[str] = (), plus: Sequence[str] = (), gap: Gap | None = None
) -> Grounds:
    """An ad for a developer that asks for this, and someone who has done that."""
    asks = [Line(text, "Must have") for text in must] + [Line(text, "A plus") for text in plus]
    ad = (Line("Developer at Tulva"), *asks)
    return Grounds(ad, ad, (), (), entries=entries, gap=gap)


def opens(*entries: Entry, must: Sequence[str] = ()) -> str:
    plan = plan_for(asking(*entries, must=must))
    assert plan
    return plan.opens.title


REPORTS = entry("Analyst", "Write the reports in Power BI.", when="since 2023")
SHOP = entry(
    "A shop", "Built a shop in React and TypeScript.", "Its search is in PostgreSQL.",
    place="", kind="project", when="2024", ended=1.5,
)  # fmt: skip


def test_the_plan_that_a_model_gets() -> None:
    plan = plan_for(
        replace(grounds(), gap=Gap(("Snowflake",), "I haven't worked with Snowflake yet."))
    )
    assert str(plan) == (
        "CLOSEST: Run 40 nightly Airflow pipelines that fill the sales reports. "
        "Built a check in Python that stops a pipeline when the numbers look wrong. "
        "(Data engineer, Kuura Retail, since March 2024)\n"
        "IN BOTH: Python, Apache Airflow\n"
        "MORE: Cut the order search from 900 ms to 200 ms with a PostgreSQL index. "
        "(Backend developer, Loimu, June 2021 to February 2024) "
        "Moved the reports from Excel to Power BI. "
        "(Data engineer, Kuura Retail, since March 2024)\n"
        "GAP: I haven't worked with Snowflake yet."
    )
    assert plan and plan.in_words == (
        "It opens with your work at Kuura Retail, which shows the Python and Apache Airflow that "
        "the ad names. It's open about Snowflake, which your profile doesn't show."
    )


def test_what_they_do_now_comes_first() -> None:
    assert opens(REPORTS, SHOP, must=["Good with people"]) == "Analyst"
    # One skill isn't enough to pass it over, however often the ad names it.
    assert opens(REPORTS, SHOP, must=["React", "React again", "More React"]) == "Analyst"
    assert opens(REPORTS, SHOP, must=["React", "TypeScript", "PostgreSQL"]) == "A shop"


def test_work_that_says_little_doesnt_open() -> None:
    courier = entry("Courier", "Deliver 25 orders a shift.", when="since 2024")
    assert opens(courier, SHOP, must=["Good with people"]) == "A shop"
    # A title alone gives a letter nothing to tell.
    title = entry("Web developer", when="since 2024")
    assert opens(title, SHOP, must=["Web development with React"]) == "A shop"
    assert opens(title) == "Web developer"


def test_the_older_of_two_counts_less() -> None:
    first = entry("Trainee", "Wrote tests in Python.", ended=7.0)
    second = entry("Developer", "Wrote services in Python.", ended=2.0)
    assert opens(first, second, must=["Python"]) == "Developer"
    assert opens(first, second, must=["Python and test automation"]) == "Developer"


def test_what_they_keep_off_their_cv_doesnt_open() -> None:
    hidden = replace(REPORTS, on_cv=False)
    assert opens(hidden, SHOP) == "A shop"
    assert opens(hidden) == "Analyst"
    # When only this shows what the ad asks for, the letter can still tell of it.
    plan = plan_for(asking(hidden, SHOP, must=["Power BI"]))
    assert plan and (plan.opens, plan.more[0].entry) == (SHOP, hidden)


def test_the_line_on_top_says_what_the_work_is() -> None:
    work = entry(
        "Developer", "Look after the booking service.", "Cut a search from 2 s to 300 ms.",
        "Wrote pages in React.", "Moved a service to Docker.",
    )  # fmt: skip

    def closest(must: Sequence[str] = (), plus: Sequence[str] = ()) -> list[str]:
        plan = plan_for(asking(work, must=must, plus=plus))
        return [line.text for line in plan.closest] if plan else []

    top, result, pages, docker = (line.text for line in work.lines[1:])
    assert closest() == [top, result]
    # The best result comes along when it names none of the skills.
    assert closest(must=["React", "Docker"]) == [pages, result]
    assert closest(plus=["Docker"], must=["React"]) == [pages, result]
    assert docker not in closest(must=["React", "Docker"])


def test_what_else_they_have_done() -> None:
    plan = plan_for(asking(REPORTS, SHOP, must=["TypeScript"], plus=["PostgreSQL"]))
    assert plan and [told.line.text for told in plan.more] == [line.text for line in SHOP.lines[1:]]
    licence = entry("Certified Kubernetes Administrator", place="CNCF", kind="certificate")
    plan = plan_for(asking(REPORTS, licence, must=["Kubernetes"]))
    assert "MORE: Certified Kubernetes Administrator (CNCF)" in str(plan)


def test_nobody_says_that_they_work_at_havu_oy() -> None:
    reports = entry("Analyst", "Write the reports in Power BI.", place="Havu Oy", when="since 2023")
    plan = plan_for(asking(reports))
    assert str(plan) == "CLOSEST: Write the reports in Power BI. (Analyst, Havu, since 2023)"
    assert plan and plan.in_words == "It opens with your work at Havu."


def test_what_every_office_has_is_nothing_to_share() -> None:
    reports = entry("Analyst", "Write reports in Excel and Tableau.")
    plan = plan_for(asking(reports, must=["Excel", "Excel and Tableau"]))
    assert plan and plan.in_both == ("Tableau",)
    plan = plan_for(asking(reports, must=["Excel"]))
    assert plan and plan.in_both == ()
    assert plan.in_words == "It opens with your work at Havu."


@pytest.mark.parametrize(
    ("work", "said"),
    [
        (entry("Developer", "Python", place=""), "work as Developer"),
        (entry("BSc Physics", "Python", place="LUT", kind="education"), "studies at LUT"),
        (entry("BSc Physics", "Python", place="", kind="education"), "BSc Physics"),
        (entry("Bus map", "Python", place="", kind="project"), "project Bus map"),
        (entry("Coach", "Python", place="Coding club", kind="volunteering"), "work at Coding club"),
    ],
)
def test_the_person_hears_what_it_opens_with(work: Entry, said: str) -> None:
    plan = plan_for(asking(work))
    assert plan and plan.in_words == f"It opens with your {said}."


def test_long_names_stay_readable() -> None:
    work = entry("Student", "Courses in machine learning, algorithms and data structures.")
    plan = plan_for(
        asking(work, must=["Algorithms and data structures", "Machine learning", "Algorithms"])
    )
    assert plan and len(plan.in_both) == 2
    assert plan.in_words.count(" and ") == 1


def test_two_gaps_in_a_sentence() -> None:
    plan = plan_for(asking(REPORTS, gap=Gap(("Go", "Rust"), "I haven't worked with either.")))
    assert plan and plan.in_words == (
        "It opens with your work at Havu. "
        "It's open about Go and Rust, which your profile doesn't show."
    )


def test_a_gap_they_have_told_about_isnt_told_twice() -> None:
    there = asking(REPORTS, gap=Gap(("Kubernetes",), "I haven't worked with Kubernetes yet."))
    plan = plan_for(there.with_own_words("I like the product."))
    assert plan and plan.gap
    plan = plan_for(there.with_own_words("I run Kubernetes at home."))
    assert plan and plan.gap is None


def test_a_short_letter_has_a_short_plan() -> None:
    there = asking(REPORTS, SHOP, gap=Gap(("Go",), "I haven't worked with Go yet."))
    whole, short = plan_for(there), plan_for(there, short=True)
    assert whole and short and (short.opens, short.closest) == (whole.opens, whole.closest)
    assert (len(whole.more), len(short.more)) == (2, 1)
    assert whole.gap and short.gap is None


@pytest.mark.parametrize(
    ("sentence", "is_its_own"),
    [
        ("I haven't used AI to improve my work yet.", True),
        ("Kafka is new to me.", True),
        ("I haven't trained large models yet.", False),
        ("I haven't run an LLM in production.", False),
        ("I've never used Go, and I'm still learning Rust.", True),
        ("I haven't had the chance to try it.", True),
        # Nobody confesses anything here.
        ("No two people have the same seat, which I made sure of.", False),
        ("I'd ask first what you haven't tried.", False),
        ("I don't know yet how you test it, so I'd ask that first.", False),
        ("I've never had an outage since, and I don't have to restart it.", False),
    ],
)
def test_a_model_confesses_only_what_the_plan_says(sentence: str, is_its_own: bool) -> None:
    gap = Gap(("large language models",), "I haven't worked with large language models yet.")
    plan = plan_for(asking(REPORTS, gap=gap))
    assert plan and plan.has_no_such_gap(sentence) is is_its_own


def test_a_gap_with_an_everyday_name() -> None:
    plan = plan_for(asking(REPORTS, gap=Gap(("Go",), "I haven't worked with Go yet.")))
    assert plan and not plan.has_no_such_gap("I haven't used Go yet, so I'd learn it first.")
    assert plan.has_no_such_gap("I haven't used Kafka yet, so I'd learn it first.")


@pytest.mark.parametrize(
    ("said", "is_its_own"),
    [
        ("I run Kafka at home.", False),
        ("I've never worked with payments, and I'd like to.", False),
        ("I bought my first bike with Tulva.", True),
    ],
)
def test_what_they_say_themselves_can_be_told(said: str, is_its_own: bool) -> None:
    plan = plan_for(asking(REPORTS))
    own = [Line(said, "Said about this job")]
    assert plan and plan.has_no_such_gap("I haven't used Kafka at work.", own) is is_its_own


def test_there_is_no_plan_without_work() -> None:
    assert plan_for(asking()) is None


# The gap


def gap(*must: str, knows: str = "", any_of: bool = False, ad: tuple[str, ...] = ()) -> str | None:
    lines = [
        {"skills": [match.skill.slug for match in find_skills(text)], "any_of": any_of}
        for text in must
    ]
    found = gap_in(lines, skills_in(knows), [Line(text) for text in (*must, *ad)])
    return found and found.said


def test_a_gap_is_what_the_ad_insists_on() -> None:
    assert gap("Kubernetes") == "I haven't worked with Kubernetes yet."
    assert gap("Kubernetes", knows="Docker") == (
        "I haven't worked with Kubernetes yet, only with Docker."
    )
    assert gap("Kubernetes", knows="Kubernetes") is None
    # One tool in detail, and one that hardly differs from another.
    assert gap("AWS (EC2, S3, RDS)") == "I haven't worked with AWS yet."
    assert gap("AWS (EC2, S3, RDS)", knows="AWS") is None
    assert gap("Vitest", knows="Jest") is None
    # The ad comes back to Terraform.
    assert gap("Kubernetes", "Terraform", ad=("Our Terraform modules",)) == (
        "I haven't worked with Terraform yet."
    )


def test_what_it_says_about_a_gap_gets_no_mark() -> None:
    """The checks once told people that they do know BigQuery, and that nobody asked about Go."""
    for asked, knows in (
        ("Snowflake", "BigQuery"),
        ("Go or Rust", "Python"),
        ("You've worked with C or Rust", "Python"),
        ("Machine learning", "Python and SQL"),
        ("Azure or Google Cloud", "AWS"),
    ):
        said = gap(asked, knows=knows, any_of=" or " in asked)
        assert said
        ad = (Line("Developer at Tulva"), Line(asked, "Must have"))
        mine = (Line(knows, "Skills"),)
        known = Grounds(ad, ad, mine, mine, skills=skills_in(knows))
        assert check_claims(said, known).doubts == ()


def test_one_of_several_is_enough() -> None:
    assert gap("Java or Go", knows="Java", any_of=True) is None
    assert gap("Azure or Google Cloud", any_of=True) == (
        "I haven't worked with Azure or Google Cloud yet."
    )
    # One of three in a list is a small gap, unless the ad comes back to it.
    tools = "Python, Docker and Terraform"
    assert gap(tools, knows="Python and Docker") is None
    assert gap(tools, knows="Python and Docker", ad=("Our Terraform modules",)) == (
        "I haven't worked with Terraform yet."
    )


@pytest.mark.parametrize("known", ["Git", "SQL", "Linux and Bash", "Excel", "Jira"])
def test_nobody_says_they_havent_used_what_many_leave_out(known: str) -> None:
    assert gap(known) is None


@pytest.mark.parametrize(
    ("asked", "said"),
    [
        ("Machine learning", "I haven't done any machine learning yet."),
        ("A/B testing", "I haven't done any A/B testing yet."),
        ("RAG", "I haven't worked with RAG yet."),
        ("AI agents", "I haven't worked with AI agents yet."),
        ("The Linux kernel", "I haven't worked with the Linux kernel yet."),
        # Everyone has done a little of these, or can't say it in a word.
        ("Distributed systems", None),
        ("Code reviews", None),
    ],
)
def test_kinds_of_work_sound_right(asked: str, said: str | None) -> None:
    assert gap(asked) == said
