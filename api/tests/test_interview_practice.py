"""What someone hears about an answer they've practised: from the rules, and from a model."""

from dataclasses import replace

import pytest

from landswell.interviews.coach import Coached, Feedback, put_together
from landswell.interviews.practice import Remark, look_over, time_label
from landswell.interviews.speech import NothingHeard, hint_for, what_was_said
from landswell.interviews.topics import Asked, likely_questions, outline_of
from landswell.letters.claims import said_aloud
from landswell.llm.providers import Heard, Passage
from tests.letter_helpers import grounds
from tests.tailor_helpers import SEARCH, mira_parts, sides

BOTH = sides()
QUESTIONS = {each.topic: each for each in reversed(likely_questions(BOTH))}
LOIMU = (
    "At Loimu the order search was slow, and support got calls about it every day. I looked at "
    "what the database did and saw that it read the whole table each time. So I added an index "
    "and tested it on a copy of our data first. After that the search went from 900 ms to "
    "200 ms, and the calls stopped. I'd look at the slow queries sooner next time, because the "
    "log had them for months."
)


def everything(answer: str, topic: str = "story", seconds: int | None = None) -> list[Remark]:
    asked = QUESTIONS[topic]
    return look_over(answer, asked, outline_of(asked, BOTH), BOTH.grounds, seconds)


def remarks(answer: str, topic: str = "story", seconds: int | None = None) -> list[Remark]:
    """All but what to keep."""
    return [each for each in everything(answer, topic, seconds) if each.kind != "works"]


def told(answer: str, topic: str = "story", seconds: int | None = None) -> list[str]:
    return [f"{each.kind}: {each.text}" for each in remarks(answer, topic, seconds)]


# How long it is


@pytest.mark.parametrize(
    ("seconds", "said"),
    [
        (1, "1 second"),
        (45, "45 seconds"),
        (60, "1 minute"),
        (80, "1 minute 20 seconds"),
        (121, "2 minutes 1 second"),
    ],
)
def test_a_time_in_words(seconds: int, said: str) -> None:
    assert time_label(seconds) == said


def test_a_good_answer_gets_little_to_read() -> None:
    [only] = remarks(LOIMU)
    assert (only.kind, only.text) == (
        "time",
        "Said aloud, that's 35 seconds, which is a good length.",
    )
    [only] = remarks(LOIMU, seconds=41)
    assert only.text == "That took 41 seconds, which is a good length."


def test_too_short_and_too_long() -> None:
    short, *_ = told("I know it well, and people come to me when something is wrong.")
    assert "Add an example: where it was" in short
    # There is one, and it could say more.
    short, *_ = told("We had an outage once and I fixed it.")
    assert "what made it hard, and what came of it?" in short
    short, *_ = told(
        "We had an outage once and I cut the time to fix it from 2 hours to 10 minutes."
    )
    assert "how did you find the way?" in short
    long, *_ = told(" ".join([LOIMU] * 6))
    assert "Which part could go?" in long
    # An honest no with what comes closest may be short.
    gap, *_ = told(
        "No, I haven't worked with Kafka yet. At Loimu I read events from RabbitMQ, which works "
        "in a similar way, and I'd start with the Kafka docs and a small topic of my own.",
        "gap",
    )
    assert "a good length" in gap


# How it ended, and who did it


def test_an_answer_without_an_end() -> None:
    said = LOIMU.replace("After that the search went from 900 ms to 200 ms", "I did that then")
    said = said.replace(", and the calls stopped", "").replace("for months", "")
    [_, change] = told(said)
    assert change.startswith("change: It doesn't say how it ended.")


def test_the_number_that_their_profile_has() -> None:
    """Best of all is the one they've written down themselves."""
    sql = next(each for each in likely_questions(BOTH) if each.about == "sql")
    said = (
        "I've used SQL at Loimu, for the order search. It was slow, so I looked at the query and "
        "added an index in PostgreSQL. I tested it on a copy of the data and then put it live "
        "with the next release, and everyone was happy with it."
    )
    found = look_over(said, sql, outline_of(sql, BOTH), BOTH.grounds, None)
    assert Remark("change", "Your profile has a number that belongs in this answer.", SEARCH) in (
        found
    )
    # Another number doesn't make up for it, and in another story it has no place.
    said = said.replace("copy of the data", "copy of the last 3 months")
    found = look_over(said, sql, outline_of(sql, BOTH), BOTH.grounds, None)
    assert SEARCH in [each.quote for each in found]
    other = (
        "At Loimu I wrote the reports for the finance team in SQL. They came to me every month, "
        "and in the end I made a page where they could look at them without me. It took 2 weeks, "
        "and they've used it since, so nobody has to ask me any more."
    )
    found = look_over(other, sql, outline_of(sql, BOTH), BOTH.grounds, None)
    assert SEARCH not in [each.quote for each in found]
    with_it = said.replace("everyone was happy with it", "it went from 900 ms to 200 ms")
    found = look_over(with_it, sql, outline_of(sql, BOTH), BOTH.grounds, None)
    assert [each.kind for each in found] == ["time", "works"]


def test_we_and_i() -> None:
    said = (
        "We had a slow search. We looked at our logs and we saw what our database did. We added "
        "an index together and we tested it for a while, and in the end our search was faster. "
        "My part was small but we all learned a lot."
    )
    [_, who] = told(said)
    assert "\u201cwe\u201d 9 times and \u201cI\u201d once" in who


def test_words_that_fill_a_silence() -> None:
    said = LOIMU + " So basically it was, basically, a missing index. Basically that, basically."
    [_, filler] = told(said, seconds=60)
    assert "\u201cbasically\u201d 4 times" in filler
    # Nobody types them without meaning to.
    assert len(told(said)) == 1


def test_a_like_that_says_something_isnt_filler() -> None:
    said = LOIMU + " I like databases, I'd like more of it, and it works like a book's index. Like."
    assert len(told(said, seconds=60)) == 1


def test_making_oneself_smaller() -> None:
    [_, small] = remarks(LOIMU + " It was just a small change, really.")
    assert small.text == "This makes it sound smaller than it is."
    assert small.quote == "just a small change"


def test_what_nobody_has_to_tell() -> None:
    [_, life] = remarks(LOIMU + " I had to leave early for my kids that day.")
    assert life.quote == "my kids"
    assert "they may not ask about it" in life.text


def test_bitter_words() -> None:
    [_, bitter] = remarks(LOIMU + " My manager was honestly incompetent.")
    assert bitter.quote and bitter.quote.endswith("incompetent")


# The opening, the motive and a gap


def test_the_opening_comes_to_the_point() -> None:
    said = (
        "I'm a data engineer in Tampere. For almost three years I've run the pipelines at Kuura "
        "Retail, forty of them a night, and before that I built the courier app at Loimu. I "
        "studied computer science in Tampere, and in my time off I put its buses on a map."
    )
    [_, end] = told(said, "opening")
    assert "End with why you're here" in end
    good = said + " Tulva moves payments for banks, and I want to work on data where that counts."
    assert len(told(good, "opening")) == 1
    # A sentence or two may come after it.
    good = (
        said + " I stopped at your ad because of the banks. They can't wait. Data has to be right."
    )
    assert len(told(good, "opening")) == 1


def test_a_motive_that_fits_anyone() -> None:
    said = (
        "I'm looking for new challenges in a friendly team where I can grow and learn from "
        "others. I like modern tools and a good atmosphere, and I've heard good things about "
        "how people treat each other at your office, so that would be very nice for me."
    )
    [_, motive] = told(said, "motive")
    assert "Name one thing that only Tulva Payments does" in motive
    good = (
        said + " And you run card payments for banks in 16 countries, which is hard to get right."
    )
    assert len(told(good, "motive")) == 1


def test_an_honest_answer_to_a_gap() -> None:
    vague = (
        "Kafka is something that I find very interesting, and I've read a lot about it. I think "
        "streaming is where things are going, and a good engineer can work with any tool."
    )
    found = remarks(vague, "gap")
    assert found[1].quote == "I haven't worked with Apache Kafka yet."
    assert "Say it plainly first" in found[1].text


def test_claiming_what_the_profile_doesnt_have() -> None:
    said = (
        "Yes, I've used Kafka for two years at Loimu. We read the orders of the web shop from "
        "it, and I set up the topics and the consumers together with another developer there."
    )
    assert [each.kind for each in remarks(said, "gap")][:2] == ["time", "fact"]
    assert "You named Apache Kafka" in remarks(said, "gap")[1].text


# What to keep


@pytest.mark.parametrize(
    ("answer", "topic", "quote"),
    [
        (LOIMU, "story", "After that the search went from 900 ms to 200 ms"),
        ("I moved the reports to Airflow. The build now takes 4 minutes.", "work",
         "The build now takes 4 minutes"),
        ("I added a cache, and since then we get 30 calls a month, not 300.", "skill",
         "since then we get 30 calls a month"),
        ("We cut the bill by 40%, and nobody noticed.", "story", "We cut the bill by 40%"),
        ("In the end it was three times faster.", "story", "In the end it was three times faster"),
        ("Costs went down by 12.5 percent.", "story", "Costs went down by 12.5 percent"),
        ("I was 100% sure, a hundred percent.", "story", None),
        ("They came to me twice a week, for 3 years.", "story", None),
        ("I started there in 2021 with 4 other people.", "story", None),
        ("Now I'm in Tampere, and I turn 30 soon.", "story", None),
        ("You run card payments for banks, and I've always worked near money.", "motive",
         "You run card payments for banks"),
        ("I'd like to work with nice people.", "motive", None),
        ("No, I haven't used Kafka yet. I'd start with a small topic of my own and learn from it.",
         "gap", "I haven't used Kafka yet"),
        ("I haven't used Kafka yet.", "gap", None),
    ],
)  # fmt: skip
def test_what_to_keep(answer: str, topic: str, quote: str | None) -> None:
    found = [each for each in everything(answer, topic) if each.kind == "works"]
    assert [each.quote for each in found] == ([quote] if quote else [])


# What isn't on the profile


def test_a_tool_that_isnt_on_the_profile() -> None:
    said = LOIMU + " I set all of that up with Terraform."
    [_, fact] = remarks(said)
    assert fact.kind == "fact"
    assert fact.text.startswith("You named Terraform, which isn't on your profile.")


@pytest.mark.parametrize(
    "fine",
    [
        "I haven't used Terraform yet.",
        "I'd like to learn Terraform.",
        "You use Terraform for that, as your ad says.",
        "I wrote it in Python.",
        "We worked in an agile way.",
    ],
)
def test_naming_a_tool_isnt_claiming_it(fine: str) -> None:
    assert said_aloud([fine], grounds()).tools == ()


def test_more_years_than_the_profile_has() -> None:
    [_, fact] = remarks(LOIMU + " I have twelve years of experience as a data engineer.")
    assert fact.kind == "fact"
    assert fact.text.startswith("Your profile has ")
    assert fact.text.endswith("Say the same number as your CV.")


def test_other_languages_only_get_a_time() -> None:
    said = (
        "Loimussa tilausten haku oli hidas, ja tuki sai siit\u00e4 puheluita joka viikko. Katsoin "
        "mit\u00e4 tietokanta teki ja huomasin ett\u00e4 se luki koko taulun joka kerta. "
        "Lis\u00e4sin indeksin ja testasin sen ensin kopiolla. Sitten haku nopeutui "
        "selv\u00e4sti."
    )
    assert [each.kind for each in remarks(said)] == ["time"]


# What a model adds


GOOD = Coached(
    quote="the calls stopped",
    works="It shows what your work meant to the people who had to answer the phone.",
    change="Say at the start how slow the search was, so that the end means more.",
    next="How did you know it was the index?",
)


def coached(said: Coached = GOOD, answer: str = LOIMU, topic: str = "story") -> Feedback:
    asked = QUESTIONS[topic]
    already = look_over(answer, asked, outline_of(asked, BOTH), BOTH.grounds, None)
    return put_together(said, answer, asked, BOTH.grounds, already, "a model")


def test_what_a_model_adds() -> None:
    # Its words for what to keep go before ours.
    found = coached()
    assert [each.kind for each in found.remarks] == ["time", "works", "change"]
    assert found.remarks[1].quote == "the calls stopped"
    assert found.next_question == "How did you know it was the index?"
    assert found.made_by == "a model"
    assert not found.turned_down


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"quote": "we saved a million euros"}, "they didn't say that"),
        ({"works": "Great example, this is a strong answer to the question."}, "praise"),
        ({"works": "It shows that you know Kubernetes well."}, "nobody has mentioned Kubernetes"),
        ({"change": "Mention that you've cut the costs by 45 percent."}, "nobody has mentioned 45"),
        ({"change": "Tell them about your work with Snowflake."}, "they don't know Snowflake"),
        ({"change": "Tell them that your family comes first."}, "nothing to say here"),
        ({"change": "Shorter."}, "too short"),
        ({"next": "What salary would you like to earn?"}, "nothing to ask about here"),
        ({"next": "How did you use Snowflake for that?"}, "their profile doesn't mention"),
    ],
)
def test_what_a_model_may_not_say(change: dict[str, str], problem: str) -> None:
    found = coached(GOOD.model_copy(update=change))
    assert len(found.turned_down) == 1
    assert problem in found.turned_down[0]
    # The rest of it stays, and what the rules found takes the place of its praise.
    assert found.made_by == "a model"
    assert [each.kind for each in found.remarks[:2]] == ["time", "works"]


def test_the_rules_come_first() -> None:
    """At most two things to change, and what a rule has found is certain."""
    said = LOIMU + " It was just a small change, I'm not an expert. My manager was useless."
    changes = [each for each in coached(answer=said).remarks if each.kind == "change"]
    assert [bool(each.quote) for each in changes] == [True, False]
    assert changes[1].text == GOOD.change


def test_an_answer_that_names_a_new_tool_can_be_asked_about() -> None:
    said = LOIMU + " I set all of that up with Terraform."
    next_one = GOOD.model_copy(update={"next": "What did you set up with Terraform first?"})
    assert coached(next_one, said).next_question == "What did you set up with Terraform first?"


# What a model hears


def heard(*passages: tuple[str, float, float]) -> Heard:
    return Heard(tuple(Passage(*each) for each in passages), 12.4)


def test_what_was_said() -> None:
    found = heard(
        ("At Loimu the search was slow.", 0.01, -0.2),
        ("Thank you.", 0.93, -1.2),
        ("So I  added an index.", 0.02, -0.3),
    )
    assert what_was_said(found) == "At Loimu the search was slow. So I added an index."


@pytest.mark.parametrize(
    "passages",
    [
        [],
        [("Thank you for watching!", 0.2, -0.4)],
        [("Thank you.", 0.0, 0.0)],
        [("The search was slow.", 0.9, -1.4)],
        [("...", 0.1, -0.1)],
    ],
)
def test_nobody_said_anything(passages: list[tuple[str, float, float]]) -> None:
    with pytest.raises(NothingHeard):
        what_was_said(heard(*passages))


def test_the_names_that_may_come_up() -> None:
    hint = hint_for(Asked("gap", "Have you worked with Apache Kafka?"), BOTH.grounds)
    assert "Tulva Payments, Kuura Retail, Loimu" in hint
    # What the question is about comes first, and nothing in it is private.
    assert hint.index("Apache Kafka") < hint.index("Docker")
    assert "Mira" not in hint and "Lind" not in hint
    assert len(hint) < 700
    nobody = replace(sides(of=mira_parts(skills=[])).grounds, entries=(), skills=frozenset())
    assert "Tulva Payments" in hint_for(Asked("opening", "Tell us about yourself."), nobody)
