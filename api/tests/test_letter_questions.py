"""Which questions in a form only the person can answer, and which ask for the same."""

import pytest

from careerpilot.letters.questions import ALIKE, Topic, alike, only_they_know, to_tell_first
from careerpilot.letters.write import words_for

ONLY_THEY: dict[Topic, tuple[str, ...]] = {
    "salary": (
        "What are your salary expectations?",
        "Salary expectation (\u20ac/month)",
        "What is your desired monthly salary in euros?",
        "Please state your salary expectations (gross EUR per month)",
        "What is your expected hourly rate?",
        "What's your current and expected salary?",
        "Expected compensation",
        "Do you have a salary range in mind?",
        "What would you like to earn?",
        "Salary (EUR/month)",
        "Palkkatoive",
        "Mik\u00e4 on palkkatoiveesi?",
    ),
    "start": (
        "When could you start?",
        "When would you be able to start?",
        "How soon could you join us?",
        "What is your notice period / earliest possible start date?",
        "When are you available to start?",
        "Milloin voisit aloittaa?",
        "Irtisanomisaika",
    ),
    "permit": (
        "Do you have a valid work permit for Finland?",
        "Are you legally authorized to work in the EU?",
        "Will you now or in the future require sponsorship for employment visa status?",
        "Do you require a visa to work in Germany?",
        "Are you an EU citizen?",
        "Onko sinulla voimassa oleva ty\u00f6lupa Suomeen?",
    ),
    "place": (
        "Are you willing to relocate to Helsinki?",
        "Are you able to work from our office in Tampere 3 days a week?",
        "Are you comfortable working on-site 2-3 days a week?",
        "This is a hybrid role. Does that work for you?",
        "Are you open to travel up to 20% of the time?",
        "How many hours per week can you work?",
    ),
    "source": (
        "How did you hear about this position?",
        "How did you hear about Wolt?",
        "Where did you find this job?",
        "Were you referred by a current employee?",
        "Mist\u00e4 kuulit meist\u00e4?",
    ),
    "personal": (
        "What are your pronouns?",
        "Gender",
        "Do you have a disability?",
        "Do you have a driver\u2019s license?",
        "Are you bound by a non-compete agreement?",
        "Are you currently in other recruitment processes?",
    ),
}
A_MODEL_CAN = (
    "Why do you want to work at Wolt?",
    "Why do you want to work at Visa?",
    "What motivates you to apply for this position?",
    "Describe your experience with Python.",
    "How many years of experience do you have with data pipelines?",
    "Tell us about a time you disagreed with a colleague.",
    "How would you start a project from nothing?",
    "Do you have experience with salary data?",
    "Describe your experience with high-availability systems.",
    "Do you have experience working in a hybrid cloud environment?",
    "What is your level of Finnish?",
    "Where did you learn to program?",
    "How do you find bugs in production?",
    "Tell us how you found your way into data engineering.",
    "Have you built products for people with disabilities?",
    "How do you handle requests that compete for your time?",
    "Describe a system where you improved the pay flow.",
    "How do you make sure that a service is available around the clock?",
    "What do you expect from your next job?",
)


@pytest.mark.parametrize(
    ("topic", "question"),
    [(topic, question) for topic, questions in ONLY_THEY.items() for question in questions],
)
def test_what_only_the_person_can_answer(topic: Topic, question: str) -> None:
    assert only_they_know(question) == topic


@pytest.mark.parametrize("question", A_MODEL_CAN)
def test_what_a_profile_can_answer(question: str) -> None:
    assert only_they_know(question) is None


TELL_FIRST = {
    "how did it end?": (
        "Tell us about a time you disagreed with a colleague.",
        "Describe a conflict in your team and how you solved it.",
        "How do you deal with difficult customers?",
    ),
    "What went wrong": (
        "Tell us about a time when you failed.",
        "What's the biggest mistake you\u2019ve made at work?",
        "Describe a project that went wrong.",
        "What is your biggest professional failure?",
    ),
    "still find hard": (
        "What are your strengths and weaknesses?",
        "What are your main development areas?",
    ),
    "in a few years": (
        "Where do you see yourself in five years?",
        "What are your long-term career goals?",
    ),
    "said about you": (
        "How would your colleagues describe you?",
        "What would your last manager say about you?",
        "Tell us about feedback you've received.",
    ),
    "a new job": (
        "Why are you leaving your current job?",
        "Why are you looking for a new challenge?",
        "Reason for leaving",
    ),
    "don't work": ("What are your hobbies?", "What do you do in your spare time?"),
}


@pytest.mark.parametrize(
    ("asks", "question"),
    [(asks, question) for asks, questions in TELL_FIRST.items() for question in questions],
)
def test_what_the_person_has_to_tell_first(asks: str, question: str) -> None:
    assert asks in (to_tell_first(question) or "")
    assert only_they_know(question) is None


@pytest.mark.parametrize(
    "question",
    [
        *(each for each in A_MODEL_CAN if "disagreed" not in each),
        "Tell us about a project you are proud of.",
        "How do you design a service that keeps working when a part of it fails?",
        "How do you handle merge conflicts?",
        "How do you find weaknesses in a system?",
        "What are your strengths?",
        "How do you give feedback in code reviews?",
        "What are you looking for in your next team?",
        "How did you get into programming?",
        "What was the hardest bug you ever fixed?",
    ],
)
def test_what_a_model_may_answer_at_once(question: str) -> None:
    assert to_tell_first(question) is None


def test_questions_that_ask_for_the_same() -> None:
    assert alike("Salary request?", "What would you like to earn?") >= ALIKE
    ours, theirs = "Tell us about a project you're proud of.", "A project you are proud of?"
    assert alike(ours, f"Please tell us about {theirs}") >= ALIKE
    # They share most of their words, and one of them is about the person.
    assert alike("What do you expect?", "What salary do you expect?") == 0
    assert alike("Describe your experience with Python.", "What are your strengths?") < ALIKE


@pytest.mark.parametrize(
    ("max_chars", "words"), [(None, 100), (500, 70), (300, 40), (5000, 160), (60, 10)]
)
def test_an_answer_that_fits(max_chars: int | None, words: int) -> None:
    assert words_for(max_chars) == words
