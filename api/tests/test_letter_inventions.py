"""What a model makes up when the plan runs out: a tool with an everyday name, a childhood, years
with the employer's app, a prize the employer won."""

from dataclasses import replace

import pytest

from careerpilot.letters.claims import Grounds, check_claims
from careerpilot.letters.sides import parts_of
from careerpilot.llm.grounding import Line
from tests.letter_helpers import AD, LOIMU, MAP, PROFILE, grounds


def asks_for(*lines: str, company: str = "Tulva Payments Oy") -> Grounds:
    """The same ad and person, with more in the ad."""
    ad = (*AD, *(Line(line, "Must have") for line in lines))
    return replace(grounds(company=company), ad=ad, whole_ad=ad)


def has_done(line: str, where: str, known: Grounds) -> Grounds:
    mine = (*PROFILE, Line(line, where))
    return replace(known, profile=mine, whole_profile=mine)


# Tools with everyday names


@pytest.mark.parametrize(
    ("sentence", "name"),
    [
        ("I've built services in Go.", "Go"),
        ("With Go and an index I made the order search faster.", "Go"),
        ("At Loimu I wrote the order search in C.", "C"),
        ("I've checked the sales numbers in R too.", "R"),
    ],
)
def test_a_tool_the_ad_asks_for_is_a_tool_in_the_letter_too(sentence: str, name: str) -> None:
    known = asks_for("Strong Python and Go", "You know C, C++ or R")
    assert f"Your profile doesn't mention {name}." in check_claims(sentence, known).doubts
    knows = replace(known, skills=known.skills | {"go", "c", "r"})
    assert check_claims(sentence, knows).doubts == ()


@pytest.mark.parametrize(
    "sentence",
    [
        "Go is new to me, so I'd read your code first.",
        "I haven't used Go yet, only Kotlin.",
        "Go ahead and ask me about the index.",
        "I can go through the numbers with anyone.",
    ],
)
def test_a_tool_they_havent_used_and_a_word_like_it(sentence: str) -> None:
    assert check_claims(sentence, asks_for("Strong Python and Go")).doubts == ()


def test_a_tool_that_only_the_title_has() -> None:
    """There it's no more than a word, and whoever read the ad for us knew what it is."""
    ad = (Line("Backend Engineer (Go), Payments at Tulva Payments Oy"), *AD[1:])
    known = replace(grounds(), ad=ad, whole_ad=ad, asked=frozenset({"go"}))
    said = "I've built services in Go."
    assert check_claims(said, known).doubts == ("Your profile doesn't mention Go.",)


def test_an_employer_with_the_name_of_its_tool() -> None:
    known = asks_for("Grafana Labs makes Grafana, and the app for it", company="Grafana Labs")
    for said in ("I've used Grafana at work.", "I know Grafana well."):
        [part] = parts_of(said, "Grafana Labs")
        assert part.side == "person"
        assert check_claims(said, known).doubts == ("Your profile doesn't mention Grafana.",)
    for said in ("I'd like to work on Grafana itself.", "Grafana Labs makes the app for it."):
        assert check_claims(said, known).doubts == ()
    knows = replace(known, skills=known.skills | {"grafana"})
    assert check_claims("I know Grafana well.", knows).doubts == ()


# What only the person can know


@pytest.mark.parametrize(
    ("sentence", "quoted"),
    [
        ("My father was a nurse, so I know what a late shift does.", "My father"),
        ("I have two children, and my kids pay with cards already.", "my kids"),
        ("A friend of mine works in finance.", "friend of mine"),
        ("As a child I took radios apart.", "As a child"),
        ("When I was twelve I wrote my first page.", "When I was twelve"),
        ("I grew up near the sea.", "grew up"),
        ("I'm dyslexic, so I read numbers twice.", "I'm dyslexic"),
        ("I've used your app for years.", "I've used your app"),
        ("I'm already a customer of yours.", "I'm already a customer of yours"),
        ("I visited your office last spring.", "I visited your office"),
        ("I've met two of your engineers.", "I've met two of your engineers"),
        ("I pay for Tulva every month.", "I pay for Tulva"),
        ("I cycle past your office every morning.", "cycle past your office"),
        ("A colleague told me about your team.", "told me about your team"),
    ],
)
def test_a_life_that_nobody_told_us_about(sentence: str, quoted: str) -> None:
    doubts = check_claims(sentence, grounds()).doubts
    assert f"Only you can know this (\u201c{quoted}\u201d)." in doubts


@pytest.mark.parametrize(
    "sentence",
    [
        "Your ad is the third I've read about payments, and the first that names finance.",
        "I read your ad twice.",
        "I've worked with your kind of data at Kuura Retail.",
        "Each check runs as a child process of the pipeline.",
        "I'd like to meet your finance team.",
    ],
)
def test_what_anyone_can_say_after_reading_the_ad(sentence: str) -> None:
    doubts = check_claims(sentence, grounds()).doubts
    assert not [doubt for doubt in doubts if doubt.startswith("Only you")]


def test_a_life_they_have_told_us_about() -> None:
    said = "I've used your app since 2022."
    assert check_claims(said, grounds()).doubts
    assert check_claims(said, grounds("I've used the app since 2022.")).doubts == ()
    # A project can have friends in it.
    said = "My friends still check their bus with it."
    assert check_claims(said, grounds(), "person").doubts
    known = has_done("Five friends check their bus with it every day.", MAP, grounds())
    assert check_claims(said, known, "person").doubts == ()


@pytest.mark.parametrize(
    ("sentence", "quoted"),
    [
        ("I still remember the first pipeline that failed.", "I still remember"),
        ("I'll never forget the night a pipeline stopped.", "I'll never forget"),
        ("I once fixed a report on a train.", "I once"),
        ("One night a pipeline stopped, and I fixed it by the morning.", "One night a"),
        ("On my first day at Kuura I read all of the pipelines.", "On my first day"),
        ("The map started when I missed a bus.", "started when I"),
        ("I got the idea for the map on a bus.", "got the idea"),
        ("A courier told me that the search was slow.", "told me"),
        ("My manager asked me to look at the search.", "asked me"),
        ("One courier said that the app was slow.", "said"),
        ("I still use the map every morning.", "I still use"),
    ],
)
def test_a_scene_that_nobody_told_us_about(sentence: str, quoted: str) -> None:
    doubts = check_claims(sentence, grounds()).doubts
    assert f"Only you can know this (\u201c{quoted}\u201d)." in doubts
    assert not any("led or managed" in doubt for doubt in doubts)


@pytest.mark.parametrize(
    "sentence",
    [
        "Your ad said that you use Airflow.",
        "One day I'd like to know payments as well as I know reports.",
        "Could you tell me which report comes in late?",
        "On my first day I'd ask which number they check twice.",
        "The reports have to be there in the morning, one day after another.",
        "I once helped two new developers get started.",
    ],
)
def test_what_only_sounds_like_a_scene(sentence: str) -> None:
    assert check_claims(sentence, grounds()).doubts == ()


def test_a_scene_they_have_told_us_about() -> None:
    said = "One night a pipeline stopped, and I fixed it before the reports went out."
    assert check_claims(said, grounds()).doubts
    assert check_claims(said, grounds("A pipeline stopped at night, and I fixed it.")).doubts == ()


# What an ad doesn't say


@pytest.mark.parametrize(
    ("sentence", "doubt"),
    [
        ("You won an award last year.", "The ad doesn't say this (\u201caward\u201d)."),
        ("You're the largest payments company in Finland.", "(\u201cthe largest\u201d)."),
        ("You're known for your culture.", "The ad doesn't say this (\u201cknown for\u201d)."),
        ("Your founders met at a university.", "The ad doesn't mention"),
        ("You've just opened an office in Berlin.", "Berlin"),
    ],
)
def test_praise_and_news_that_arent_in_the_ad(sentence: str, doubt: str) -> None:
    assert doubt in " ".join(check_claims(sentence, grounds()).doubts)


@pytest.mark.parametrize(
    "sentence",
    [
        "You run card payments for banks in 16 countries.",
        "You run card payments, and a mistake there costs someone money.",
        "Your customers notice a wrong number before you do.",
        "What does a payment look like when it fails?",
        "You want each number to mean the same to everyone.",
    ],
)
def test_what_follows_from_the_ad(sentence: str) -> None:
    assert check_claims(sentence, grounds()).doubts == ()


def test_work_from_nowhere() -> None:
    """Neither the ad nor the profile has a word of it, so nobody would have borrowed it."""
    [doubt] = check_claims("I negotiated contracts with the suppliers.", grounds()).doubts
    assert doubt == "Your profile doesn't mention negotiated, contracts or suppliers."
    known = has_done("Agreed on contracts with three suppliers of couriers.", LOIMU, grounds())
    doubts = check_claims("At Loimu I agreed on contracts with suppliers.", known).doubts
    assert doubts == ()
