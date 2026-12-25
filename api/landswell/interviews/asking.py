"""What to ask them. "Do you have any questions?" comes in every interview, and the good ones are
those that the ad leaves open.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from landswell.interviews.topics import Asked, Focus
from landswell.letters.sources import BothSides
from landswell.llm.grounding import Line
from landswell.reading.roles import roles_in
from landswell.reading.skills import in_a_sentence, is_a_kind_of_work

MOST = 6
# As many as there's time for at the end of a talk.
CHOSEN = 3


@dataclass(frozen=True)
class _Open:
    name: str
    question: str
    # Why it's worth asking.
    why: str
    # The ad has answered it already.
    answered: str = r"(?!)"
    # Only when the ad brings it up.
    when: str = ""
    # In which talks it fits best.
    best_in: tuple[Focus, ...] = ()


_TECH = {
    "software", "backend", "frontend", "fullstack", "mobile", "games", "embedded",
    "data_engineering", "data_science", "ml", "architecture", "cloud", "security", "testing",
}  # fmt: skip
_OPEN = (
    _Open(
        "first_months",
        "What should be done in the first three months?",
        "The ad doesn't say, and the answer tells you what matters most to them.",
        r"first (?:\w+ )?(?:month|week|day|quarter)|onboarding|\b(?:30|60|90)[- ]day",
        best_in=("team", "final"),
    ),
    _Open(
        "hard",
        "What's the hardest part of this job?",
        "No ad says it, and people like to answer it.",
        best_in=("team", "technical"),
    ),
    _Open(
        "team",
        "Who would I work with every day, and who decides what comes next?",
        "The ad doesn't say how big the team is.",
        r"team of (?:\w+ )?(?:\d|two|three|four|five|six|seven|eight|nine|ten)|\d+[- ]person team",
        best_in=("first", "team"),
    ),
    _Open(
        "new",
        "Is this a new position, or did someone leave?",
        "The ad doesn't say why they're looking.",
        r"new (?:position|role)|(?:growing|expanding) (?:\w+ )?team|we(?:'re| are) growing|"
        r"parental leave|substitute|sijaisuus|vikariat",
        best_in=("first",),
    ),
    _Open(
        "to_production",
        "How does a change get from an idea to production here?",
        "It shows how they really work.",
        best_in=("technical",),
    ),
    _Open(
        "on_call",
        "How often is someone on call, and what usually wakes them up?",
        "The ad names running things in production, and not how that's shared.",
        r"on[- ]call",
        when=r"incident|24/7|uptime|in production|operat(?:e|ing) ",
        best_in=("technical", "team"),
    ),
    _Open(
        "office",
        "How often is the team at the office together?",
        "The ad doesn't say how many days.",
        r"\b(?:\d|one|two|three|four|five|once|twice)[\w -]{0,14}(?:days?|times)[\w ]{0,12}"
        r"(?:week|office|month)|fully remote|remote[- ]first",
        when=r"hybrid|remote|office|etätyö|hybridi",
        best_in=("first",),
    ),
    _Open(
        "learning",
        "How do people here learn new things during the work week?",
        "Every ad promises learning. Ask how it's done.",
        r"training budget|learning budget|conference",
        when=r"learn|grow|develop yourself|oppi",
        best_in=("team", "first"),
    ),
    _Open(
        "pays_off",
        "How will you know in a year that you picked the right person?",
        "The answer is what they'll measure you by.",
        best_in=("final",),
    ),
    _Open(
        "where_to",
        "What do you want to be able to do in two years that you can't do now?",
        "It shows where the company is going.",
        best_in=("final",),
    ),
)
_NEXT = Asked(
    "for_them",
    "What happens after this, and when will I hear from you?",
    about="next",
    why=Line("Then you know when to write to them, if they stay silent."),
)


def questions_for_them(sides: BothSides, focus: Focus | None = None) -> list[Asked]:
    """Those that the ad leaves open, the best for this kind of talk first. The last one belongs
    in every talk."""
    ad = "\n".join(line.text for line in sides.grounds.whole_ad)
    fit = [
        each
        for each in _OPEN
        if not re.search(each.answered, ad, re.IGNORECASE)
        and (not each.when or re.search(each.when, ad, re.IGNORECASE))
        and (each.name != "to_production" or not _TECH.isdisjoint(roles_in(sides.job.title)))
    ]
    fit.sort(key=lambda each: focus not in each.best_in if focus else False)
    asked = [*_about_a_gap(sides), *(_as_asked(each) for each in fit)]
    return [*asked[: MOST - 1], _NEXT]


def _as_asked(each: _Open) -> Asked:
    return Asked("for_them", each.question, about=each.name, why=Line(each.why))


def _about_a_gap(sides: BothSides) -> Iterator[Asked]:
    """What they're missing makes a good question too."""
    if gap := sides.grounds.gap:
        name = in_a_sentence(gap.names[0])
        how_much = (
            f"How much of the work is {name}"
            if is_a_kind_of_work(gap.names[0])
            else f"How much do you use {name}"
        )
        yield Asked(
            "for_them",
            f"{how_much}, and who knows it well?",
            about="gap",
            why=Line(f"You haven't worked with {name}, so find out how much it matters."),
        )
