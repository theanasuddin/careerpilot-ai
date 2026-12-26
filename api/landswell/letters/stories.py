"""What someone has told about themselves, beyond what a CV has room for.

Why they do this work, what they're proud of, what went wrong once: no CV says it, most letters
lack it, and many forms ask for it. The checks take every word of it as true. A model gets what
fits: for a question the story that answers it, and for a letter the one that has to do with the
ad.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from typing import Any, Self

from landswell.documents.redact import redact
from landswell.letters.everyday import in_common
from landswell.letters.ideas import REASONS, fields_of, in_other_words
from landswell.letters.questions import only_they_know, stories_for
from landswell.letters.text import sentences_of
from landswell.llm.grounding import Line, stems_of
from landswell.profile.shapes import StoryTopic

# How many of them go with a question, as long as there's room, and how much of one goes into a
# letter.
MOST, ROOM, ROOM_IN_A_LETTER = 3, 2_400, 420
# What a story and a line have in common when they're about the same thing.
ABOUT_THE_SAME = 1.5
# Whoever has been a nurse has something to tell a company that writes software for wards.
THEIR_FIELD = 2.0


@dataclass(frozen=True)
class _Kind:
    # What stands beside such a line, for a model and for the person.
    label: str
    # What goes after "your own words about", for the person who watches.
    yours: str
    # Whether it can say why they'd like a job. A quarrel is for those who ask about one.
    a_reason: bool = False


KINDS: Mapping[StoryTopic, _Kind] = {
    "proud": _Kind("Proud of", "what you're proud of", True),
    "enjoys": _Kind("Likes about the work", "what you like about your work", True),
    "asked_for": _Kind("Gets asked for help with", "what others ask you for help with", True),
    "path": _Kind("How it began", "how you got into this work", True),
    "next": _Kind("Would like to do next", "what you'd like to do next", True),
    "mistake": _Kind("What went wrong once", "what went wrong once"),
    "conflict": _Kind("A disagreement", "a disagreement at work"),
    "hard": _Kind("Still finds hard", "what you still find hard"),
    "feedback": _Kind("What others have said", "what others have said about you"),
    "leaving": _Kind("Why a new job", "why you'd like a new job"),
    "free_time": _Kind("Free time", "your free time"),
    "other": _Kind("About themselves", "yourself", True),
}


@dataclass(frozen=True)
class Story:
    """One of them, sentence by sentence."""

    topic: StoryTopic
    lines: tuple[Line, ...]

    @cached_property
    def for_models(self) -> tuple[Line, ...]:
        """Pay, permits and the first day stay away from models here as well."""
        return tuple(line for line in self.lines if not _is_private(line.text))

    @property
    def label(self) -> str:
        return KINDS[self.topic].label

    @property
    def yours(self) -> str:
        return KINDS[self.topic].yours

    def with_lines(self, lines: Iterable[Line]) -> Self:
        return replace(self, lines=tuple(lines))


def stories_of(told: Iterable[Mapping[str, Any]]) -> tuple[Story, ...]:
    """As they're stored: `landswell.profile.shapes.Story`."""
    found: list[Story] = []
    for each in told:
        topic: StoryTopic = each["topic"]
        said = [line.strip() for line in redact(each["text"].splitlines()) if line.strip()]
        lines = [
            Line(sentence, KINDS[topic].label) for line in said for sentence in sentences_of(line)
        ]
        if lines:
            found.append(Story(topic, tuple(lines)))
    return tuple(found)


# "My notice period is two months", "I'd like to earn 4,000 euros", "I need a visa".
_PRIVATE = re.compile(
    r"\b(?:salar\w+|wages?|(?:be|get) paid|earn(?:ing)? (?:at least|around|about|more|less|\W?\d)|"
    r"notice period|(?:work|residence|student) permit|visas?|right to work|"
    r"(?:can|could) start (?:in|on|from|by|as|next|any ?time|right|immediately)|available from)\b|"
    r"\u20ac ?\d|\d ?(?:\u20ac|euros?\b|eur\b)",
    re.IGNORECASE,
)


def _is_private(text: str) -> bool:
    return only_they_know(text) in ("salary", "start", "permit") or bool(_PRIVATE.search(text))


# What goes where


def that_answer(stories: Iterable[Story], question: str) -> tuple[Story, ...]:
    """Those that a question is about, the closest first, and those that have a lot in common
    with it."""
    stories = [each.with_lines(each.for_models) for each in stories if each.for_models]
    topics = stories_for(question)
    asked = [each for topic in topics for each in stories if each.topic == topic]
    alike = [
        each
        for each in stories
        if each not in asked and _closeness(each, [Line(question)]) >= ABOUT_THE_SAME
    ]
    chosen: list[Story] = []
    room = ROOM
    for each in [*asked, *alike][:MOST]:
        room -= sum(len(line.text) for line in each.lines)
        if room >= 0:
            chosen.append(each)
    return tuple(chosen)


def that_fits(stories: Iterable[Story], ad: Sequence[Line]) -> Story | None:
    """The one that has most to do with an ad, and as much of it as a letter has room for."""
    reasons = [
        each.with_lines(each.for_models)
        for each in stories
        if each.for_models and KINDS[each.topic].a_reason
    ]
    if not reasons:
        return None
    fields = [mine for _, mine in fields_of(line.text for line in ad)]

    def close(said: Line) -> float:
        of_their_field = any(mine.search(said.text) for mine in fields)
        return _close(said, ad) + THEIR_FIELD * of_their_field

    best = max(reasons, key=lambda each: max(map(close, each.lines)))
    if max(map(close, best.lines)) < ABOUT_THE_SAME:
        return None
    return best.with_lines(_around(best.lines, close))


def _closeness(story: Story, lines: Sequence[Line]) -> float:
    return max(_close(line, lines) for line in story.lines)


def _close(said: Line, lines: Sequence[Line]) -> float:
    """How much a sentence has in common with the line that's closest to it."""
    return max((_shared(said.text, line.text) for line in lines), default=0.0)


def _shared(said: str, line: str) -> float:
    # Words that every ad has say nothing about this one.
    every = len(stems_of(said).keys() & stems_of(line).keys() & _IN_EVERY_AD)
    ideas = ABOUT_THE_SAME * in_other_words(line, said, REASONS)
    return in_common(said, Line(line)) - every + ideas


def _around(lines: Sequence[Line], close: Callable[[Line], float]) -> Sequence[Line]:
    """The sentence that fits best and what comes after it, as long as there's room. Then what
    comes before."""
    first = last = max(range(len(lines)), key=lambda at: close(lines[at]))
    room = ROOM_IN_A_LETTER - len(lines[first].text)
    while last + 1 < len(lines) and (room := room - len(lines[last + 1].text)) >= 0:
        last += 1
    while first and (room := room - len(lines[first - 1].text)) >= 0:
        first -= 1
    return lines[first : last + 1]


_IN_EVERY_AD = frozenset(
    stems_of(
        """
        opportunity environment high grow growth collaborate collaboration customer drive operate
        value strong product manage manager management platform benefit fast culture design
        location review ensure partner country business communicate communication performance scale
        professional employee challenge hire shape global impact market industry decision strategy
        standard require quality success talent priority member complex cloud security innovate
        community tech align information welcome diverse maintain senior model enable report commit
        stakeholder internal mission relation test train training capability responsibility
        structure identify initiative expand integrate enterprise engage outcome smart interview
        flexible users production execution offer public infrastructure automate science
        architecture resource improve multiple relevant degree account action pipeline combine
        demonstrate access advance launch hybrid responsible power engagement function potential
        insight assess documentation critical framework modern digital generate reliable
        effective safe establish evolve focus roadmap activity coordinate deploy international
        metric achieve respond guide package client scalable software develop developer
        development engineer engineering service services data system code project solution
        technology application build builds building
        """
    )
)
