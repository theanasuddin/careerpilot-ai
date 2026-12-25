"""What an interview is likely to come to, what helps with it, and what nobody may ask."""

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from landswell.db.models import Interview
from landswell.interviews.asking import questions_for_them
from landswell.interviews.rights import good_to_know, is_private
from landswell.interviews.topics import (
    STORIES,
    YEARS,
    Asked,
    Point,
    focus_of,
    likely_questions,
    order_for,
    outline_of,
)
from landswell.interviews.wording import Questions, Worded, taken
from landswell.letters.sources import BothSides
from landswell.llm.grounding import Line
from tests.matching_helpers import preferences
from tests.tailor_helpers import (
    NIGHTLY,
    PIPELINES,
    SEARCH,
    SKILLS,
    TODAY,
    describe_person,
    mira_parts,
    sides,
)


def about(both: BothSides, topic: str) -> list[Asked]:
    return [each for each in likely_questions(both) if each.topic == topic]


def helps(both: BothSides, topic: str, at: int = 0) -> list[Point]:
    return outline_of(about(both, topic)[at], both)


# The questions


def test_what_a_first_talk_brings() -> None:
    both = sides()
    found = likely_questions(both)
    topics = list(dict.fromkeys(each.topic for each in found))
    assert topics == ["opening", "motive", "work", "skill", "gap", "story", "practical"]
    assert [each.question for each in found if each.topic in ("opening", "motive", "gap")] == [
        "Tell us about yourself.",
        "Why do you want to work at Tulva Payments?",
        "Have you worked with Apache Kafka?",
    ]
    assert [each.about for each in found if each.topic == "skill"] == ["python", "sql"]
    # Every one of them says why it may come up, and has something that helps.
    for each in found:
        assert each.why and each.why.text, each.question
        assert outline_of(each, both), each.question


def test_a_duty_and_what_comes_close_to_it() -> None:
    first, second = about(sides(), "work")
    assert first.question == (
        "Here you'd own our data platform on AWS, with Snowflake, dbt and Airflow. "
        "What have you done that comes closest?"
    )
    assert first.why == Line(
        "Own our data platform on AWS, with Snowflake, dbt and Airflow", "The work"
    )
    [point] = outline_of(first, sides())
    assert (point.kind, point.text) == ("profile", PIPELINES)
    assert point.where == "Data engineer, Kuura Retail, since March 2024"
    # Nothing on the profile is about agreeing on numbers, so it says that this is the closest.
    closest, yours = outline_of(second, sides())
    assert closest.label == "The closest you have"
    assert yours.kind == "you"


def in_an_ad(html: str, **fields: Any) -> BothSides:
    both = sides()
    both.job.description_html = html
    for name, value in fields.items():
        setattr(both.job, name, value)
    return both


def test_an_ad_that_lists_nothing() -> None:
    both = in_an_ad(
        "<h3>About the role</h3><p>This role sits where data and finance meet. You'll build the "
        "pipelines that feed our reports. We like coffee a lot. In this role, you will also help "
        "finance trust the numbers.</p><h3>Requirements</h3><ul><li>Strong Python</li></ul>"
    )
    assert [each.why.text for each in about(both, "work") if each.why] == [
        "You'll build the pipelines that feed our reports.",
        "In this role, you will also help finance trust the numbers.",
    ]


def test_a_long_duty_is_cut_where_a_thought_ends() -> None:
    long = (
        "Design, build and maintain the pipelines that bring payments from sixteen countries "
        "into one place, and explain to finance and compliance what each number means there"
    )
    both = in_an_ad(f"<h3>What you will do</h3><ul><li>{long}</li><li>{long} too</li></ul>")
    question = about(both, "work")[0].question
    assert "from sixteen countries into one place. What have you done" in question
    [*_, why] = [each.why for each in about(both, "work")]
    assert why and why.text.startswith("Design, build and maintain")


def test_skills_that_bring_each_other_along() -> None:
    both = sides(must=("PostgreSQL", "SQL", "Docker", "Git and Jira"))
    assert [each.about for each in about(both, "skill")] == ["postgresql", "docker"]


def test_a_skill_that_no_job_shows() -> None:
    # Python comes second, because the duties bring it up already.
    [docker, _] = about(sides(must=("Strong Python", "Docker")), "skill")
    [point] = outline_of(docker, sides())
    assert point.kind == "you"
    assert point.text.startswith("Docker is on your profile, but no job or project there shows it")


# What's missing


def test_a_gap_and_an_honest_answer() -> None:
    both = sides()
    say, learn = helps(both, "gap")
    assert (say.kind, say.text) == ("say", "I haven't worked with Apache Kafka yet.")
    assert learn.kind == "you"
    [gap] = about(both, "gap")
    # Once it's on the profile, the same question gets another answer.
    known = sides(of=mira_parts(skills=[*SKILLS, "Apache Kafka"]))
    assert not about(known, "gap")
    [point] = outline_of(gap, known)
    assert point.text.startswith("Apache Kafka is on your profile, but")


def test_the_closest_thing_comes_with_a_gap() -> None:
    both = sides(must=("Strong Python", "Experience with Prefect"))
    say, closest, _ = helps(both, "gap")
    assert say.text == "I haven't worked with Prefect yet, only with Apache Airflow."
    assert (closest.label, closest.text) == ("What comes closest", PIPELINES)


def test_too_few_years() -> None:
    both = sides(must=("10+ years of experience with data pipelines", "Python"))
    both.found.years = 10
    [years] = about(both, "gap")
    assert years.about == YEARS
    assert years.why and years.why.text == (
        "The ad asks for 10 years, and your profile has about 5.5 years of related work."
    )
    say, *_ = outline_of(years, both)
    assert say.text == "I have about 5.5 years of related work."


# Stories


def test_stories_that_the_ad_brings_up() -> None:
    both = sides(must=("Python", "You take ownership", "You mentor junior engineers"))
    assert [each.about for each in about(both, "story")] == ["own", "help"]
    # When it says nothing about how they work, two that come up everywhere.
    quiet = sides(must=("Python",), nice=())
    quiet.job.description_html = "<h3>Requirements</h3><ul><li>Python</li></ul>"
    assert [each.about for each in about(quiet, "story")] == ["disagree", "mistake"]


def test_only_the_person_knows_a_story() -> None:
    points = helps(sides(must=("Python", "You like performance work and quality")), "story")
    assert [point.kind for point in points][-3:] == ["you", "you", "you"]


def test_every_story_has_what_it_needs() -> None:
    for name, story in STORIES.items():
        assert story.question.endswith((".", "?")), name
        assert story.then_ask.endswith("?"), name
        assert not is_private(story.question), name


# Languages and practical matters


def test_a_language_is_asked_for_in_that_language() -> None:
    both = sides()
    both.found.languages = [{"codes": ["fi", "sv"], "need": "must", "evidence": "Fluent Finnish"}]
    [asked] = about(both, "language")
    assert asked.question == "Voisimmeko jatkaa hetken suomeksi?"
    assert asked.then_ask == "How do you use Finnish at work?"
    level, start = outline_of(asked, both)
    assert (level.kind, level.text) == ("profile", "Finnish at B1")
    assert start.kind == "you"
    # The ad's own language needs no question, and neither does one that isn't needed.
    both.found.languages = [
        {"codes": ["en"], "need": "must", "evidence": "Fluent English"},
        {"codes": ["fi"], "need": "not_required", "evidence": "No Finnish needed"},
    ]
    assert not about(both, "language")


def test_practical_matters() -> None:
    both = sides(city="Espoo")
    both.job.work_mode = "hybrid"
    both.found.salary = {
        "low": 4000, "high": 5000, "currency": "EUR", "per": "month",
        "text": "4,000 to 5,000 euros a month",
    }  # fmt: skip
    pay, start, office = about(both, "practical")
    assert pay.why == Line("4,000 to 5,000 euros a month", "The pay")
    assert [point.kind for point in outline_of(pay, both)] == ["ad", "you"]
    assert start.about == "start"
    assert office.question == "How many days a week would you like to be at the office?"
    away = sides(city="Oulu")
    assert about(away, "practical")[-1].question == "Would you move to Espoo, or travel there?"
    away.job.work_mode = "remote"
    assert [each.about for each in about(away, "practical")] == ["salary", "start"]


# What to ask them


def test_what_to_ask_them() -> None:
    asked = questions_for_them(sides())
    assert len(asked) == 6
    assert asked[0].question == "How much do you use Apache Kafka, and who knows it well?"
    assert asked[-1].question == "What happens after this, and when will I hear from you?"
    assert all(each.why for each in asked)


def test_what_the_ad_has_answered_isnt_asked() -> None:
    asked = questions_for_them(
        sides(nice=("In your first three months you'll move two reports", "You join a team of 8"))
    )
    assert {"first_months", "team"}.isdisjoint({each.about for each in asked})


def test_a_technical_talk_brings_other_questions() -> None:
    asked = [each.about for each in questions_for_them(sides(), "technical")]
    assert asked[1:3] == ["hard", "to_production"]


# What kind of talk


@pytest.mark.parametrize(
    ("name", "kind", "focus"),
    [
        ("Technical interview", None, "technical"),
        ("Meet the team", None, "team"),
        ("Final round", None, "final"),
        ("First call", "video", "first"),
        ("Interview", "task", "technical"),
        ("Interview", "video", None),
    ],
)
def test_what_a_talk_is_about(name: str, kind: str | None, focus: str | None) -> None:
    assert focus_of(Interview(name=name, kind=kind)) == focus


def test_the_order_fits_the_talk() -> None:
    assert order_for("technical")[:3] == ("own", "work", "skill")
    assert order_for("first")[1] == "opening"
    for focus in ("first", "technical", "team", "final", None):
        assert set(order_for(focus)) >= {each.topic for each in likely_questions(sides())}
    assert focus_of(None) is None


# What nobody may ask


@pytest.mark.parametrize(
    "question",
    [
        "Do you plan to have children?",
        "Are you married?",
        "How old are you?",
        "What's your religion?",
        "How is your health?",
        "Which party do you vote for?",
        "Where are you originally from?",
        "Have you done your military service?",
    ],
)
def test_questions_that_nobody_may_ask(question: str) -> None:
    assert is_private(question)


@pytest.mark.parametrize(
    "question",
    [
        "How did you find the race condition?",
        "What does a health check tell you?",
        "Tell us about the family of products you worked on.",
        "How would you store data about drug discovery?",
        "How do you work with a partner's API?",
        "What did you learn at Kuura Retail?",
    ],
)
def test_questions_that_are_about_the_work(question: str) -> None:
    assert not is_private(question)


def test_what_is_good_to_know_in_finland() -> None:
    job = sides().job
    [private, pay] = good_to_know(job, date(2027, 1, 14))
    assert "Pregnancy" in private.text
    assert pay.text.startswith("Since 1 January 2027 they have to tell you")
    [_, before] = good_to_know(job, date(2026, 12, 30))
    assert before.text.startswith("From 1 January 2027 employers have to name the pay")
    job.countries = ["SE"]
    assert not list(good_to_know(job, date(2027, 1, 14)))


# In a model's words

KUURA = "You run the nightly pipelines at Kuura Retail. What happens when one of them fails?"


def worded(*said: tuple[int, str, str]) -> Questions:
    return Questions(questions=[Worded(number=at, question=one, next=two) for at, one, two in said])


def number_of(both: BothSides, topic: str, at: int = 0) -> int:
    found = likely_questions(both)
    return found.index(about(both, topic)[at]) + 1


def test_a_question_in_a_models_words() -> None:
    both = sides()
    work, gap = number_of(both, "work"), number_of(both, "gap")
    kept, turned_down = taken(
        worded(
            (work, KUURA, "Who gets the call?"),
            (gap, "How would you find your way into Kafka?", "What would you read first?"),
        ),
        likely_questions(both),
        both,
    )
    assert not turned_down
    assert (kept[work - 1].question, kept[work - 1].then_ask) == (KUURA, "Who gets the call?")
    assert kept[gap - 1].question == "How would you find your way into Kafka?"
    # The rest stays as it was, and so does the reason.
    assert kept[0].question == "Tell us about yourself."
    assert kept[work - 1].why == about(both, "work")[0].why


@pytest.mark.parametrize(
    ("question", "problem"),
    [
        ("Why that?", "too short"),
        ("What went wrong with the pipelines? And what did you do?", "more than one question"),
        ("You run pipelines at Kuura Retail.", "no question"),
        ("You run pipelines at Kuura. What salary would you like to earn?", "nothing to ask"),
        ("How do your children like it when a pipeline fails?", "nothing to ask"),
        ("Great work on the pipelines! What went wrong with them?", "not how one says it"),
        ("How did you use Databricks for the pipelines at Kuura?", "nobody has mentioned Dat"),
        ("How do you keep 90 pipelines running at Kuura Retail?", "nobody has mentioned 90"),
        ("What did you learn from Pekka about data platforms?", "nobody has mentioned Pekka"),
        ("You own a data platform on AWS. What breaks first?", "their profile doesn't mention"),
        ("What do you like to read about on a quiet day?", "it isn't about that part"),
    ],
)
def test_questions_that_dont_hold_up(question: str, problem: str) -> None:
    found = turned_down(sides(), "work", question)
    assert found and problem in found


def turned_down(both: BothSides, topic: str, question: str) -> str | None:
    """Why the first question of a topic can't be asked in these words."""
    at = number_of(both, topic)
    kept, why = taken(worded((at, question, "What happened then?")), likely_questions(both), both)
    assert (kept[at - 1].question == question) == (not why)
    return why[0] if why else None


def test_a_question_stays_with_its_topic() -> None:
    both = sides()
    checked = "You built a check in Python at Kuura. What made you write it?"
    assert turned_down(both, "skill", checked) is None
    left_out = turned_down(both, "skill", "What did you build a check for at Kuura?")
    assert left_out and "it leaves the skill out" in left_out
    left_out = turned_down(both, "gap", "How do you learn things that are new to you?")
    assert left_out and "it leaves out what's missing" in left_out


def test_what_they_havent_done_isnt_taken_for_granted() -> None:
    both = sides()
    for fine in (
        "How would you find your way into Kafka?",
        "Have you ever read from a Kafka topic, even at home?",
        "We use Kafka for our payments. How would you get going with it?",
        "What do you know about Kafka?",
    ):
        assert turned_down(both, "gap", fine) is None, fine
    for wrong in (
        "How did you use Kafka at Kuura Retail?",
        "You run Kafka at Kuura Retail. What breaks first?",
        "What was hard about your Kafka pipelines?",
    ):
        found = turned_down(both, "gap", wrong)
        assert found and "their profile doesn't mention Apache Kafka" in found, wrong


def test_the_same_question_isnt_asked_twice() -> None:
    both = sides()
    same = "You run the nightly pipelines that fill the sales reports. Who agrees on the numbers?"
    first, second = number_of(both, "work"), number_of(both, "work", 1)
    kept, why = taken(
        worded((first, same, "Who decides?"), (second, same, "Who decides?")),
        likely_questions(both),
        both,
    )
    assert len(why) == 1 and "too close to" in why[0]
    assert kept[first - 1].question == same != kept[second - 1].question


def test_someone_without_any_work() -> None:
    """A student with a degree and a few skills still gets questions, and never an empty page."""
    both = sides(of=mira_parts(skills=["Python"]))
    bare = replace(
        both,
        parts=replace(both.parts, items=[]),
        person=describe_person(both.profile, replace(both.parts, items=[]), preferences(), TODAY),
    )
    for each in likely_questions(bare):
        assert outline_of(each, bare), each.question
        assert all(point.text for point in outline_of(each, bare))
    assert SEARCH not in str(likely_questions(bare)) and NIGHTLY not in str(likely_questions(bare))
