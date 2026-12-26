"""What goes into a letter, settled before a model writes it.

A model finds good words and picks the wrong work: for an ad full of PostgreSQL it opened with a
hobby project. A second model, asked to choose for it, came up with links that don't hold. Which
work shows what an ad asks for is a question for rules, so they choose and the model writes.
"""

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Any

from landswell.letters.claims import CONFESSES, Entry, Gap, Grounds
from landswell.letters.stories import Story
from landswell.letters.text import as_people_say
from landswell.llm.grounding import Line, all_skills, skills_in, stems_of
from landswell.matching.explain import shortened
from landswell.matching.related import is_nearly_known, nearest, without_examples
from landswell.reading.numbers import IN_DIGITS, IN_WORDS, changes_in
from landswell.reading.skills import (
    catalog,
    find_skills,
    in_a_sentence,
    is_a_kind_of_work,
    is_plural,
    skill_named,
)

# How much a skill counts, by the part of the ad that names it. The first line has the title.
_WEIGHTS: Mapping[str | None, float] = {
    "Must have": 3, None: 2.5, "The work": 2, "The employer": 1.5, "In short": 1.5, "A plus": 1,
}  # fmt: skip
# Each time an ad says it again makes it a quarter more important, up to twice as much.
A_MENTION, MOST_MENTIONS = 0.25, 4
# "Back-end development" is in most ads and says little, and so is what another skill implies.
A_KIND_OF_WORK, IMPLIED = 0.5, 0.3
# Paid work says more than a project of one's own, and last year more than five years ago.
_WORTH = {"experience": 1.0, "project": 0.7, "volunteering": 0.7, "education": 0.6}
_WORTH_ELSE = 0.5
A_YEAR = 1
_FADES = ((A_YEAR, 1.0), (3, 0.9), (6, 0.75), (math.inf, 0.5))
# What someone does now opens the letter, unless something else fits the ad much better. That
# takes more than one skill, however often the ad names it.
HEAD_START = 6
# Work with no skill we know in it, or with nothing told about it.
SAYS_LITTLE = 0.3
# How many lines tell of the first piece of work, and of the others.
CLOSEST, MORE = 2, 2
MAX_IN_BOTH = 2
MAX_MISSING = 2

# "Three times as fast", but not "the search for free times".
_CHANGE = re.compile(
    rf"\d\s?%|\bper ?cent\b|\b(?:\d+|{IN_WORDS}) times\b|\btwice\b|\b(?:halv|doubl|tripl)",
    re.IGNORECASE,
)
_NUMBER = re.compile(rf"\b(?:{IN_DIGITS}|{IN_WORDS})\b", re.IGNORECASE)
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")
# Tools that every office has. They're nothing to have in common.
EVERYDAY_TOOLS = {
    "Bitbucket", "CRM", "Claude", "Confluence", "ERP", "Excel", "Gemini", "Git", "GitHub",
    "GitLab", "Google Sheets", "Google Workspace", "Jira", "Microsoft 365", "Mistral", "Postman",
    "SharePoint",
}  # fmt: skip
# Many people know these and leave them out. "I haven't used SQL" could be false modesty.
_TAKEN_FOR_GRANTED = EVERYDAY_TOOLS | {"Bash", "CSS", "GDPR", "HTML", "Linux", "PowerShell", "SQL"}
# Kinds of work that someone has done or hasn't. Of the others, everyone has done a little:
# distributed systems, observability, code reviews.
FIELDS = {
    "A/B testing", "AI agents", "Android development", "Computer graphics", "Computer vision",
    "Deep learning", "Embedded systems", "Fine-tuning", "GPU computing",
    "High-performance computing", "Knowledge graphs", "LLM evaluation", "Large language models",
    "Linux kernel", "MLOps", "Machine learning", "Natural language processing", "PCB design",
    "Penetration testing", "Quantum computing", "RAG", "RF engineering", "Recommender systems",
    "Reinforcement learning", "Robotics", "Signal processing", "Speech recognition",
    "Stream processing", "Vector databases", "iOS development",
}  # fmt: skip


@dataclass(frozen=True)
class Told:
    """A line of the profile, and what it's a line of."""

    entry: Entry
    line: Line


@dataclass(frozen=True)
class Plan:
    # The work it opens with, and the lines that say most about it.
    opens: Entry
    closest: tuple[Line, ...]
    # Skills that these lines show and the ad asks for, the most important first.
    in_both: tuple[str, ...]
    more: tuple[Told, ...]
    gap: Gap | None
    # What they've told about themselves that has to do with the ad.
    story: Story | None = None

    def __str__(self) -> str:
        """The way a model gets it."""
        parts = [f"CLOSEST: {_with_label(self.opens, *self.closest)}"]
        if self.in_both:
            parts.append(f"IN BOTH: {', '.join(self.in_both)}")
        if self.more:
            more = [_with_label(told.entry, told.line) for told in self.more]
            parts.append(f"MORE: {' '.join(more)}")
        if self.story:
            said = " ".join(shortened(line.text) for line in self.story.lines)
            parts.append(f"TOLD: {said} ({self.story.label})")
        if self.gap:
            parts.append(f"GAP: {self.gap.said}")
        return "\n".join(parts)

    @property
    def in_words(self) -> str:
        """For the person who watches."""
        said = f"It opens with your {in_short(self.opens)}"
        if self.in_both:
            # "Algorithms and data structures and machine learning" is hard to read.
            listed = any(" and " in name for name in self.in_both)
            names = self.in_both[:1] if listed else self.in_both
            said += f", which shows the {' and '.join(names)} that the ad names"
        if self.gap:
            missing = " and ".join(self.gap.names)
            said += f". It's open about {missing}, which your profile doesn't show"
        if self.story:
            said += f". It uses your own words about {self.story.yours}"
        return f"{said}."

    def has_no_such_gap(self, sentence: str, own: Sequence[Line] = ()) -> bool:
        """Whether a model confesses something that isn't in the plan, nor in what the person said
        about this job: "I haven't used AI much yet"."""
        if not CONFESSES.search(sentence) or any(CONFESSES.search(line.text) for line in own):
            return False
        names = self.gap.names if self.gap else ()
        meant = {skill.slug for name in names if (skill := skill_named(name))} | all_skills(own)
        same_words = stems_of(sentence).keys() & stems_of(" ".join(names)).keys()
        return not same_words and not skills_in(sentence, frozenset(meant)) & meant


def plan_for(grounds: Grounds, *, short: bool = False) -> Plan | None:
    """None when there's no work to choose from. A short letter has no room for a gap."""
    chooser = Chooser(grounds)
    if (opens := chooser.closest_entry()) is None:
        return None
    closest = chooser.lines_about(opens)
    shown = chooser.asked_in(closest)
    # What they've said about this very job is a better reason, and a short letter has no room.
    story = next(iter(grounds.told), None) if not grounds.own and not short else None
    return Plan(
        opens=opens,
        closest=closest,
        in_both=tuple(_names(shown)[:MAX_IN_BOTH]),
        more=tuple(chooser.others(closest, covered=set(shown)))[: 1 if short or story else MORE],
        gap=None if short or _have_told(grounds) else grounds.gap,
        story=story,
    )


def _have_told(grounds: Grounds) -> bool:
    """Whether they've said something about the gap themselves: "I run Kubernetes at home"."""
    told = {
        _in_a_letter(match.skill.name)
        for own in grounds.said
        for match in find_skills(own.text, about=grounds.about)
    }
    return grounds.gap is not None and not told.isdisjoint(grounds.gap.names)


class Chooser:
    """Finds the work that shows most of what an ad asks for."""

    def __init__(self, grounds: Grounds) -> None:
        self._grounds = grounds
        self._entries = [entry for entry in grounds.entries if entry.lines]

    @cached_property
    def wanted(self) -> dict[str, float]:
        """How much the ad wants each skill."""
        weights: dict[str, float] = {}
        for line in self._grounds.ad:
            weight = _WEIGHTS.get(line.where, 1)
            for slug, part in _skills_of(line.text).items():
                weights[slug] = max(weights.get(slug, 0), weight * part)
        said = [skills_in(line.text) for line in self._grounds.whole_ad]
        for slug in weights:
            again = min(sum(slug in skills for skills in said) - 1, MOST_MENTIONS)
            weights[slug] *= 1 + A_MENTION * max(again, 0)
        return weights

    def _worth(self, text: str, covered: Iterable[str] = ()) -> float:
        """How much of what the ad wants a line shows, apart from what's covered."""
        skills = _skills_of(text)
        return sum(
            self.wanted.get(slug, 0) * part for slug, part in skills.items() if slug not in covered
        )

    def closest_entry(self) -> Entry | None:
        """What they do now, or the work that shows much more of what the ad asks for. Nobody
        opens with something that they keep off their CV."""

        def worth(entry: Entry) -> tuple[float, float]:
            shown: set[str] = set()
            total = 0.0
            for line in entry.lines:
                total += self._worth(line.text, shown)
                shown |= skills_in(line.text)
            says = shown and any(line.text != entry.title for line in entry.lines)
            share = worth_of(entry) * (1 if says else SAYS_LITTLE)
            if says and entry.kind == "experience" and entry.ended <= A_YEAR:
                total += HEAD_START
            return total * share, share

        on_cv = [entry for entry in self._entries if entry.on_cv]
        return max(on_cv or self._entries, key=worth, default=None)

    def lines_about(self, entry: Entry) -> tuple[Line, ...]:
        """What the work was, and what came of it."""
        lines = [line for line in entry.lines if line.text != entry.title] or list(entry.lines)
        # The line on top says what the work is, so it starts, unless another shows more.
        first = max(lines, key=lambda line: self._worth(line.text) + (line is lines[0]))
        rest = [line for line in lines if line is not first]
        if result_in(first.text) < 2:
            # The best result comes with it, even when it names none of the skills.
            rest.sort(key=lambda line: (-result_in(line.text), -self._worth(line.text)))
        else:
            rest.sort(key=lambda line: -self._worth(line.text))
        return (first, *rest[: CLOSEST - 1])

    def asked_in(self, lines: Iterable[Line]) -> list[str]:
        """The skills that these lines name and the ad asks for."""
        shown = {match.skill for line in lines for match in find_skills(line.text)}
        wanted = [
            skill.slug
            for skill in shown
            if skill.slug in self.wanted and skill.name not in EVERYDAY_TOOLS
        ]
        return sorted(wanted, key=lambda slug: (-self.wanted[slug], slug))

    def others(self, told: Sequence[Line], covered: set[str]) -> Iterable[Told]:
        """What else they've done: first what adds something the ad asks for, then what shows it
        again somewhere else, and then what has a number in it."""
        left = [
            Told(entry, line)
            for entry in self._entries
            for line in entry.lines
            if line not in told and (line.text != entry.title or len(entry.lines) == 1)
        ]

        def worth(each: Told) -> tuple[float, float]:
            text, share = each.line.text, worth_of(each.entry)
            if new := self._worth(text, covered):
                return new * share, 0
            known = 1 if skills_in(text) and each.entry.on_cv else SAYS_LITTLE
            return 0, (1 + self._worth(text) + result_in(text)) * share * known

        for _ in range(min(MORE, len(left))):
            best = max(left, key=worth)
            left.remove(best)
            covered |= skills_in(best.line.text)
            yield best


def _skills_of(text: str) -> dict[str, float]:
    """The skills in a line, and how much each of them says."""
    names = catalog().skills
    named = {match.skill.slug for match in find_skills(text)}
    return {
        slug: (1 if slug in named else IMPLIED)
        * (A_KIND_OF_WORK if is_a_kind_of_work(names[slug].name) else 1)
        for slug in skills_in(text)
        if slug in names
    }


def worth_of(entry: Entry) -> float:
    """How much a piece of work says, by its kind and its age."""
    fades = next(worth for years, worth in _FADES if entry.ended <= years)
    return _WORTH.get(entry.kind, _WORTH_ELSE) * fades


def result_in(text: str) -> int:
    """2 for what changed, such as "from 2 s to 300 ms", and 1 for another number."""
    if _CHANGE.search(text) or changes_in(text):
        return 2
    return 1 if _NUMBER.search(_YEAR.sub("", text)) else 0


def _names(slugs: Iterable[str]) -> list[str]:
    """Tools before kinds of work, because "PostgreSQL" says more than "data engineering"."""
    names = [catalog().skills[slug].name for slug in slugs]
    return [in_a_sentence(name) for name in sorted(names, key=is_a_kind_of_work)]


def _with_label(entry: Entry, *lines: Line) -> str:
    """What someone did, and where and when it was."""
    told = " ".join(shortened(line.text) for line in lines)
    # A certificate has nothing but its name.
    title = "" if told == entry.title else entry.title
    kind = "a project of their own" if entry.kind == "project" else ""
    label = ", ".join(filter(None, [title, as_people_say(entry.place), kind, entry.when]))
    return f"{told} ({label})" if label else told


def in_short(entry: Entry) -> str:
    """ "work at Havu", "project Bus times on a map"."""
    if entry.kind in ("project", "certificate", "publication"):
        return f"{entry.kind} {entry.title}"
    place = as_people_say(entry.place)
    if entry.kind == "education":
        return f"studies at {place}" if place else entry.title
    return f"work at {place}" if place else f"work as {entry.title}"


# The gap


def gap_in(
    must: Iterable[Mapping[str, Any]], known: frozenset[str], ad: Sequence[Line]
) -> Gap | None:
    """The tool or the field that the ad insists on most and the profile doesn't show. `must`
    has requirement lines as they're stored."""
    return next(iter(gaps_in(must, known, ad)), None)


def gaps_in(
    must: Iterable[Mapping[str, Any]], known: frozenset[str], ad: Sequence[Line]
) -> list[Gap]:
    """All of them, and the one that the ad insists on most comes first."""
    names = catalog().skills
    said = [skills_in(line.text) for line in ad]
    found: list[tuple[float, Gap]] = []
    for line in must:
        asked = without_examples(slug for slug in line["skills"] if slug in names)
        missing = [slug for slug in asked if not is_nearly_known(slug, known)]
        whole = len(missing) == len(asked)
        if line["any_of"] and not whole:
            continue
        missing = [slug for slug in missing if _is_worth_a_word(names[slug].name)]
        if not missing:
            continue
        mentions = sum(missing[0] in skills for skills in said)
        # One of four tools in a list is a small gap, unless the ad comes back to it.
        if not whole and mentions < 2:
            continue
        near = nearest(missing[0], known)
        gap = _gap(
            [names[slug].name for slug in missing[:MAX_MISSING]],
            names[near[0]].name if near else "",
        )
        found.append((whole + A_MENTION * min(mentions, MOST_MENTIONS), gap))
    found.sort(key=lambda each: -each[0])
    return [gap for _, gap in found]


def _gap(missing: Sequence[str], near: str) -> Gap:
    names = tuple(map(_in_a_letter, missing))
    either = " or ".join(names)
    if near:
        return Gap(names, f"I haven't worked with {either} yet, only with {in_a_sentence(near)}.")
    # "I haven't done any machine learning yet", and "worked with RAG", with AI agents, with Go.
    is_done = (
        len(missing) == 1
        and is_a_kind_of_work(missing[0])
        and not is_plural(missing[0])
        and missing[0] != "Linux kernel"
        and re.search("[a-z]{3}", either)
    )
    return Gap(names, f"I haven't {'done any' if is_done else 'worked with'} {either} yet.")


def _in_a_letter(name: str) -> str:
    return "the Linux kernel" if name == "Linux kernel" else in_a_sentence(name)


def _is_worth_a_word(name: str) -> bool:
    return name in FIELDS or (not is_a_kind_of_work(name) and name not in _TAKEN_FOR_GRANTED)
