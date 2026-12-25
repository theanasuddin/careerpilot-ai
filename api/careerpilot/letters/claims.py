"""Holding each sentence of a letter to the ad and to the profile.

What a sentence says about the person has to be on their profile or in their own words, and
what it says about the employer has to be in the ad. The rules look for what models get wrong:
skills, numbers and names from nowhere, words borrowed from the ad, a project moved to another
job, and "led" where the profile says "helped". They can't tell whether a sentence is true,
only that nothing backs it, so the person has the last word.
"""

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Self

from careerpilot.documents.redact import redact
from careerpilot.letters.sides import Part, Side, parts_of
from careerpilot.letters.text import names_of, sentences_of
from careerpilot.llm.grounding import (
    PLAIN,
    Line,
    basis_of,
    skills_in,
    stems_of,
    unknown_names,
    without_months,
)
from careerpilot.llm.plain import has_link
from careerpilot.matching.evidence import level_name, years_label
from careerpilot.reading.degrees import Degree, degrees_in
from careerpilot.reading.language_names import LANGUAGE_NAMES
from careerpilot.reading.numbers import (
    IN_DIGITS,
    IN_WORDS,
    changes_in,
    digits_of,
    numbers_in,
    written_in_digits,
)
from careerpilot.reading.skills import find_skills, is_a_kind_of_work
from careerpilot.sources.text import fold

SAID = "Said about this job"
ASKED = "The question"


@dataclass(frozen=True)
class Entry:
    """One job, project or degree on a profile."""

    # "Data engineer, Solita"
    name: str
    # How a letter would call it: the employer, or what a project is called.
    known_as: tuple[str, ...]
    lines: tuple[Line, ...]
    years: float = 0.0
    title: str = ""
    # The employer or the school.
    place: str = ""
    kind: str = "experience"
    # "since August 2024", and how many years ago it ended.
    when: str = ""
    ended: float = 0.0
    on_cv: bool = True


@dataclass(frozen=True)
class Gap:
    """What an ad insists on and a profile doesn't show."""

    # "Snowflake", or two of them.
    names: tuple[str, ...]
    # What a letter can say: "I haven't worked with Snowflake yet, only with BigQuery."
    said: str


@dataclass(frozen=True)
class Grounds:
    """Everything a letter may draw on."""

    # The lines a model gets, and all there are.
    ad: tuple[Line, ...]
    whole_ad: tuple[Line, ...]
    profile: tuple[Line, ...]
    whole_profile: tuple[Line, ...]
    # What the person said about this job in their own words.
    own: tuple[Line, ...] = ()
    # Lines of the ad that ask for something the profile doesn't show, and the one thing that
    # a letter should be open about.
    missing: tuple[Line, ...] = ()
    gap: Gap | None = None
    skills: frozenset[str] = frozenset()
    # The languages they speak, by code, with the level of each.
    languages: Mapping[str, str] = field(default_factory=dict)
    entries: tuple[Entry, ...] = ()
    years: float = 0.0
    company: str = ""

    def with_own_words(self, said: str | None) -> Self:
        """What the person says about this job counts for both sides."""
        lines = [line for line in redact((said or "").splitlines()) if line.strip()]
        own = [sentence for line in lines for sentence in sentences_of(line.strip())]
        return replace(self, own=(*self.own, *(Line(text, SAID) for text in own)))

    def with_question(self, asked: str | None) -> Self:
        """The employer's words too, but a model gets them apart from the ad."""
        return replace(self, whole_ad=(*self.whole_ad, Line(asked, ASKED))) if asked else self

    @property
    def theirs(self) -> list[Line]:
        return list(dict.fromkeys([*self.ad, *self.whole_ad, *self.own]))

    @property
    def mine(self) -> list[Line]:
        return list(dict.fromkeys([*self.profile, *self.whole_profile, *self.own]))


@dataclass(frozen=True)
class Checked:
    # What nothing backs up, in plain words. Empty when all is well.
    doubts: tuple[str, ...]
    # The lines it rests on, the ad's first.
    ad: tuple[Line, ...] = ()
    profile: tuple[Line, ...] = ()
    # Whose thought it ended with, for a sentence after it that doesn't say.
    side: Side | None = None


@dataclass
class _Found:
    doubts: list[str] = field(default_factory=list)
    ad: list[Line] = field(default_factory=list)
    profile: list[Line] = field(default_factory=list)


def check_claims(sentence: str, grounds: Grounds, before: Side | None = None) -> Checked:
    """`before` is the side of the sentence before this one in the same paragraph."""
    found = _Found()
    here = _entries_named(sentence, grounds.entries)
    # "At Wolt I ..." is about the person when they've worked there, also in a letter to Wolt.
    parts = parts_of(sentence, "" if here else grounds.company)
    # "At Loimu an index made it faster" is about their work too, whatever came before it.
    side = "person" if any(not _is_the_same(entry, grounds.company) for entry in here) else before
    for part in parts:
        side = part.side or side
        if side != "employer":
            _check_promises(part.text, grounds, found)
        if side == "employer":
            _of_employer(part.text, grounds, found)
        elif side == "person" and not part.wish:
            _of_person(part, grounds, here, found)
        else:
            _of_either(part.text, grounds, found)
    if names := unknown_names(sentence, [*grounds.theirs, *grounds.mine], grounds.company):
        found.doubts.append(f"Neither the ad nor your profile mentions {_list(names)}.")
    if has_link(sentence):
        found.doubts.append("It has a link or an address in it.")
    return Checked(
        tuple(dict.fromkeys(found.doubts)),
        tuple(dict.fromkeys(found.ad)),
        tuple(dict.fromkeys(found.profile)),
        side,
    )


# A line of a CV


@dataclass(frozen=True)
class CheckedLine:
    # What can't stay, and what only the person can tell.
    wrong: tuple[str, ...] = ()
    unsure: tuple[str, ...] = ()


def check_line(text: str, entry: Entry, grounds: Grounds) -> CheckedLine:
    """A line of a CV in other words, held to the entry it stands in. "With Kafka" needs Kafka
    in that job, not in the one before. A name for the kind of work it was, such as CI/CD for
    tests that run on every change, is for the person to confirm."""
    here = [Line(entry.name), *entry.lines]
    found = _Found()
    _check_strength(text, grounds, [entry], found)
    text = _check_factors(text, here, found)
    # A data engineer who built pipelines built data pipelines, with the two words in two lines.
    whole = Line(". ".join(line.text for line in here))
    basis = basis_of(text, [], [*here, whole], grounds.theirs, also_plain=_PLAIN_IN_LETTERS)
    wrong, unsure = found.doubts, list[str]()
    skills = {match.skill.name: match for match in find_skills(text)}
    quoted = " ".join(wrong)
    for what in basis.unfounded:
        if match := skills.get(what):
            said = f"\u201c{text[match.start : match.end]}\u201d"
            elsewhere, a_kind = match.skill.slug in grounds.skills, is_a_kind_of_work(what)
            if elsewhere and a_kind:
                unsure.append(f"Your profile has {said} elsewhere. Is that what this was too?")
            elif elsewhere:
                unsure.append(f"Your profile lists {what}, but not here. Did you use it here too?")
            elif a_kind:
                unsure.append(f"Your profile doesn't say {said}. Is that what this was?")
            else:
                wrong.append(f"Your profile doesn't mention {what}.")
        elif any(char.isdigit() for char in what):
            wrong.append(f"This part of your profile doesn't mention {what}.")
        elif f"\u201c{what}\u201d" not in quoted:
            unsure.append(f"\u201c{what}\u201d is the ad's word. Does it fit what you did here?")
    wrong += [
        f"This part of your profile doesn't mention {what}." for what in _miscounted(text, here)
    ]
    if names := unknown_names(text, here):
        wrong.append(f"This part of your profile doesn't mention {_list(names)}.")
    if has_link(text):
        wrong.append("It has a link or an address in it.")
    return CheckedLine(tuple(dict.fromkeys(wrong)), tuple(dict.fromkeys(unsure)))


def lost(old: str, new: str) -> list[str]:
    """The numbers, tools and names of a line that aren't in its new wording."""
    kept = skills_in(new)
    said = numbers_in(new)
    gone = [number for number in written_in_digits(old) if digits_of(number) not in said]
    gone += [name for slug, name in _skills(old) if slug not in kept]
    gone += unknown_names(old, [Line(new), *(Line(name) for _, name in _skills(old))])
    return list(dict.fromkeys(gone))


def taken_up(old: str, new: str, ad: Iterable[Line]) -> list[str]:
    """The ad's own words that a new wording has and the old one didn't."""
    before = stems_of(old).keys()
    named = {stem for match in find_skills(new) for stem in stems_of(match.skill.name)}
    theirs = {stem for line in ad for stem in stems_of(line.text)}
    small = PLAIN | _PLAIN_IN_LETTERS | _SMALL | named
    return [
        word
        for stem, word in stems_of(new).items()
        if stem in theirs and stem not in before and stem not in small and len(word) > 3
    ]


# The person


def _of_person(part: Part, grounds: Grounds, here: Sequence[Entry], found: _Found) -> None:
    text = part.text
    own = grounds.mine
    if NOT_YET.search(text):
        # "I haven't used Kafka" is honest when the profile doesn't have it.
        if known := [name for slug, name in _skills(text) if slug in grounds.skills]:
            found.doubts.append(f"Your profile says you know {_list(known)}.")
        return
    text = _check_years(text, grounds, found)
    # "From 2 s to 300 ms" is faster, so that word needs no line of its own.
    shown = _check_strength(text, grounds, here, found) | _check_languages(text, grounds, found)
    text = _check_factors(text, own, found)
    _check_degree(text, grounds, found)
    for match in _WHEN.finditer(text):
        if not any(match[0].lower() in str(line).lower() for line in own):
            found.doubts.append(f"Your profile doesn't say this was \u201c{match[0]}\u201d.")
    plain = _PLAIN_IN_LETTERS | _told_by(grounds.skills) | shown
    known_skills = _amounting_to(grounds)
    basis = basis_of(text, [], own, grounds.ad, known_skills=known_skills, also_plain=plain)
    said = " ".join(found.doubts)
    if missing := [word for word in basis.unfounded if f"\u201c{word}\u201d" not in said]:
        found.doubts.append(f"Your profile doesn't mention {_list(missing)}.")
    found.doubts += [f"Your profile doesn't mention {what}." for what in _miscounted(text, own)]
    found.profile += basis.lines
    _check_place(text, grounds, here, found)


# What a skill says about someone's work, in everyday words. Whoever knows Docker may say
# "container", and whoever knows FastAPI "backend".
_TELLS = {
    "back-end-development": "backend back end server",
    "front-end-development": "frontend front end browser interface",
    "web-development": "web website page",
    "full-stack-development": "fullstack full stack",
    "containers": "container image",
    "relational-databases": "database query table",
    "nosql": "database query",
    "ci-cd": "automated automation build workflow",
    "test-automation": "automated test",
    "data-pipelines": "pipeline data",
    "machine-learning": "model train trained data",
}


@lru_cache(maxsize=256)
def _told_by(skills: frozenset[str]) -> frozenset[str]:
    return frozenset(stem for slug in _TELLS if slug in skills for stem in stems_of(_TELLS[slug]))


def _amounting_to(grounds: Grounds) -> frozenset[str]:
    """The skills on the profile, and what they come to. Tests that run on every pull request
    are automated tests, whatever the profile calls them."""
    if "ci-cd" in grounds.skills and any("test" in stems_of(str(line)) for line in grounds.mine):
        return grounds.skills | {"test-automation"}
    return grounds.skills


def _check_years(text: str, grounds: Grounds, found: _Found) -> str:
    """Years are added up from the dates on the profile. Returns the text without them."""
    for clause in re.split(r"[,;]", text):
        most, where = _years_behind(clause, grounds)
        for match in _YEARS.finditer(clause):
            # Up to the next half year.
            if _years_of(match) > max(math.ceil(most * 2 - 0.1) / 2, 1):
                total = years_label(most) if most < 1 else f"about {years_label(most)}"
                found.doubts.append(f"Your profile has {total} {where}.")
    return _YEARS.sub("years", text)


def _years_behind(clause: str, grounds: Grounds) -> tuple[float, str]:
    """The years on the profile that a clause is about: those at an employer, those as a nurse,
    or all the years of related work."""
    for entry in _entries_named(clause, grounds.entries):
        if entry.years:
            return entry.years, f"at {entry.known_as[0]}"
    said = f" {fold(clause)} "
    titled = [entry for entry in grounds.entries if entry.years and entry.title]
    for entry in sorted(titled, key=lambda entry: -len(entry.title)):
        title = f" {fold(entry.title)} "
        if title in said:
            # A senior data engineer is a data engineer too.
            years = sum(each.years for each in titled if title in f" {fold(each.title)} ")
            name = " ".join(word if word.isupper() else word.lower() for word in title.split())
            return years, f"as {'an' if name[0] in 'aeio' else 'a'} {name}"
    return grounds.years, "of related work"


def _check_languages(text: str, grounds: Grounds, found: _Found) -> frozenset[str]:
    """ "My Swedish is fluent", when the profile has it at A2. Returns the stems of what holds."""
    shown: set[str] = set()
    groups: list[list[re.Match[str]]] = []
    for name in _LANGUAGE.finditer(text) if grounds.languages else ():
        if groups and _LISTED.fullmatch(text, groups[-1][-1].end(), name.start()):
            groups[-1].append(name)
        else:
            groups.append([name])
    for claim in _LEVEL.finditer(text) if groups else ():
        close = min(
            groups,
            key=lambda group: max(claim.start() - group[-1].end(), group[0].start() - claim.end()),
        )
        level = claim["code"].lower() if claim["code"] else "native" if claim["native"] else "c1"
        too_much = [
            f"{name[0]} at {level_name(have)}"
            for name in close
            if (have := grounds.languages.get(_LANGUAGE_CODES[name[0]]))
            and _LEVELS.index(have) < _LEVELS.index(level)
        ]
        # "It isn't fluent yet" is modest.
        if too_much and not _NOT_QUITE.search(text, max(0, claim.start() - 25), claim.start()):
            found.doubts.append(f"Your profile has {_list(too_much)}.")
        shown.update(stems_of(claim[0]))
    return frozenset(shown)


def _check_degree(text: str, grounds: Grounds, found: _Found) -> None:
    claimed: list[Degree] = [degree for degree in degrees_in(text) if degree in _A_DEGREE]
    known = {degree for line in grounds.mine for degree in degrees_in(str(line))} if claimed else ()
    found.doubts += [
        f"Your profile doesn't have {_A_DEGREE[degree]}."
        for degree in claimed
        if degree not in known
    ]


def _check_place(text: str, grounds: Grounds, here: Sequence[Entry], found: _Found) -> None:
    """ "At Solita I used Kafka", when it was at the job before."""
    if not here:
        return
    lines = [str(line) for entry in here for line in entry.lines]
    for slug, name in _skills(text):
        if any(slug in skills_in(line) for line in lines):
            continue
        elsewhere = [
            entry
            for entry in grounds.entries
            if any(slug in skills_in(str(line)) for line in entry.lines)
        ]
        if elsewhere:
            found.doubts.append(
                f"Your profile has {name} under {elsewhere[0].known_as[0]}, "
                f"not under {here[0].known_as[0]}."
            )


def _check_strength(
    text: str, grounds: Grounds, here: Sequence[Entry], found: _Found
) -> frozenset[str]:
    """ "Led" and "halved" have to be on the profile too, about the same work. Returns the
    stems of those that are."""
    shown: set[str] = set()
    lines = [line for entry in here for line in entry.lines] or grounds.whole_profile
    families = list(_STRONG)
    if find_skills(text):
        # Anyone may say that they use English every day. With a tool it's a claim.
        families.append((_OFTEN, "Your profile doesn't say how often you do this"))
    for family, say in families:
        match = family.search(text)
        if match is None:
            continue
        words = stems_of(text).keys() - _SMALL - stems_of(match[0]).keys()
        if any(
            family.search(line)
            and (words & stems_of(line).keys() or _numbers_in(text) & _numbers_in(line))
            for line in map(str, [*lines, *grounds.own])
        ):
            shown.update(stems_of(match[0]))
        else:
            found.doubts.append(f"{say} (\u201c{match[0]}\u201d).")
    return frozenset(shown)


def _check_factors(text: str, lines: Sequence[Line], found: _Found) -> str:
    """ "Ten times faster" has to come to what the lines say, and from 2 s to 300 ms is about
    seven times. Returns the text without it."""
    for match in _FACTOR.finditer(text):
        factor = _factor_of(match)
        if not any(_comes_to(factor, line.text) for line in lines):
            found.doubts.append(f"Your profile doesn't show this result (\u201c{match[0]}\u201d).")
    return _FACTOR.sub(" ", text)


def _factor_of(match: re.Match[str]) -> float:
    if match["times"]:
        return float(digits_of(match["times"]))
    return 3 if match["three"] else 2


def _comes_to(factor: float, line: str) -> bool:
    if any(_factor_of(match) == factor for match in _FACTOR.finditer(line)):
        return True
    if factor == 2 and _BY_HALF.search(line):
        return True
    # "Six times" and "seven times" both do for 6.7, and "a hundred times" for 96.
    room = max(min(1, factor / 4), factor / 10)
    return any(abs(change - factor) <= room for change in changes_in(line))


def _miscounted(text: str, lines: Iterable[Line], above: int = 0) -> list[str]:
    """What a text counts in words and the lines don't: "forty reports". Numbers in digits are
    looked up with the other words."""
    counted = {match[0]: digits_of(match[1]) for match in _COUNTED.finditer(text)}
    if not counted:
        return []
    known = {number for line in lines for number in _numbers_in(str(line))}
    return [
        what for what, number in counted.items() if number not in known and float(number) > above
    ]


def _check_promises(text: str, grounds: Grounds, found: _Found) -> None:
    """ "I'm ready to relocate" isn't for a model to say, unless the person has."""
    promised = _PROMISE.search(text)
    if promised and not any(_PROMISE.search(line.text) for line in grounds.own):
        found.doubts.append(f"Only you can promise this (\u201c{promised[0]}\u201d).")
    papers = _PAPERS.search(text)
    if papers and not any(_PAPERS.search(line.text) for line in grounds.mine):
        found.doubts.append(f"Only you can know this (\u201c{papers[0]}\u201d).")


# The employer, and neither


def _of_employer(text: str, grounds: Grounds, found: _Found) -> None:
    basis = basis_of(text, [], grounds.theirs, grounds.profile, also_plain=_PLAIN_IN_LETTERS)
    if basis.unfounded:
        found.doubts.append(f"The ad doesn't mention {_list(basis.unfounded)}.")
    found.doubts += [
        f"The ad doesn't mention {what}." for what in _miscounted(text, grounds.theirs, A_FEW)
    ]
    found.ad += basis.lines


def _of_either(text: str, grounds: Grounds, found: _Found) -> None:
    """What someone would like, or a sentence that doesn't say whose it is."""
    lines = [*grounds.theirs, *grounds.mine]
    text = _FACTOR.sub(" ", text)
    basis = basis_of(text, [], lines, (), known_skills=grounds.skills)
    if basis.unfounded:
        found.doubts.append(f"Neither the ad nor your profile mentions {_list(basis.unfounded)}.")
    found.doubts += [
        f"Neither the ad nor your profile mentions {what}."
        for what in _miscounted(text, lines, A_FEW)
    ]
    mine = set(grounds.mine)
    found.profile += [line for line in basis.lines if line in mine]
    found.ad += [line for line in basis.lines if line not in mine]


# Words


# What nobody else can say yes to.
_PROMISE = re.compile(
    r"\b(?:relocat\w+|commut\w+|(?:ready|willing|prepared|free) to (?:move|travel|start|work)|"
    r"available (?:from|immediately|now|right away|full[- ]time)|"
    r"(?:can|could|able to|ready to|free to|happy to) start (?:in|on|from|by|as|next|any ?time|"
    r"tomorrow)|"
    r"start (?:right away|immediately|at once)|notice period|work permit|residence permit|visa)\b",
    re.IGNORECASE,
)
# What an ad asks for and a profile seldom says.
_PAPERS = re.compile(
    r"\b(?:right to work|(?:allowed|eligible|authori[sz]ed|permitted) to work|"
    r"work authori[sz]ation|citizen(?:ship)?|driv(?:ing|er['\u2019]?s) licen[cs]e|"
    r"security clearance)\b",
    re.IGNORECASE,
)
_LEVELS = ("a1", "a2", "b1", "b2", "c1", "c2", "native")
_LANGUAGE_CODES: dict[str, str] = {name: code for code, name in LANGUAGE_NAMES.items()}
_LANGUAGE = re.compile(rf"\b(?:{'|'.join(map(re.escape, _LANGUAGE_CODES))})\b")
# "Finnish, Swedish and English"
_LISTED = re.compile(r"\s*(?:,|and|or|&|,\s*(?:and|or))\s*")
_LEVEL = re.compile(
    r"\b(?:(?P<code>[ABC][12])|(?P<native>native\w*|mother tongue|first language|bilingual)|"
    r"fluen(?:t|tly|cy)|proficien(?:t|tly|cy)|perfect(?:ly)?|excellent)\b",
    re.IGNORECASE,
)
_NOT_QUITE = re.compile(
    r"\b(?:not|\w+n['\u2019]t|never|far from|almost|nearly|becoming|yet|until)\b", re.IGNORECASE
)
_A_DEGREE: dict[Degree, str] = {
    "bachelor": "a bachelor's degree", "master": "a master's degree", "doctor": "a doctorate",
}  # fmt: skip
_NOT = (
    r"(?:haven't|hadn't|don't|didn't|have not|had not|do not|did not|have never|never|no|not yet)"
)
_DONE = (
    r"(?:used|worked|built|run|done|tried|know|touched|written|experience|spent|studied|designed|"
    r"deployed|managed|maintained|operated|programmed|taught|led)"
)
# "New to", "still learning" and "haven't used".
NOT_YET = re.compile(
    rf"\b(?:{_NOT}\s+(?:\w+\s+){{0,2}}?(?:{_DONE}|had|have)|new to me|yet to|still learning|"
    r"am learning|'m learning)\b",
    re.IGNORECASE,
)
# Someone says it about themselves. "No two people have the same seat" isn't that, and neither is
# "I've never had an outage" or "I don't know how you test it".
CONFESSES = re.compile(
    rf"\bi(?:'ve)? (?:still )?{_NOT}\s+(?:\w+\s+){{0,2}}?{_DONE}\b"
    r"(?! (?:to|yet|how|what|whether|if|why|which|who|where|when)\b)|"
    r"\bi (?:haven't had|don't have|do not have) (?:the|an?|any|much)\b|"
    r"\bi(?:'ve| have) yet to\b|\bnew to me\b|\bi(?:'m| am) (?:still )?learning\b",
    re.IGNORECASE,
)
# A profile has dates, and a model doesn't know what day it is.
_WHEN = re.compile(
    r"\b(?:(?:last|this|earlier this|the past|the previous) "
    r"(?:year|spring|summer|autumn|fall|winter|month|week)|"
    r"(?:a|one|two|three|four|five|\d+) (?:years?|months?|weeks?) ago|"
    r"(?:every|each) (?:mon|tues|wednes|thurs|fri|satur|sun)day)\b",
    re.IGNORECASE,
)
_YEARS = re.compile(
    rf"\b(?:(\d+(?:[.,]\d+)?|{IN_WORDS})( and a half)?(?:\+| or more|-plus)?\s+years?"
    r"|(a year and a half)|a decade)\b",
    re.IGNORECASE,
)
# "Forty reports" counts something. "Two things" and "one in five" don't.
_COUNTED = re.compile(
    rf"\b(?<!\bone in )({IN_WORDS})\s+(?:[\w-]+\s+){{0,2}}?(?:month|week|team|client|"
    r"customer|user|project|service|report|people|percent|(?!(?:thing|reason|way|part|side|point|"
    r"step|word|line|kind|sort|idea|question|other|place|minute)s)\w{3,}s)\b",
    re.IGNORECASE,
)

# "Two people can't get the same seat" counts nobody, so an employer has more than these.
A_FEW = 3
# A sum that anyone can do: "seven times faster", "10x", "doubled", "cut in half".
_FACTOR = re.compile(
    rf"\b(?:(?P<times>{IN_DIGITS}|{IN_WORDS})(?:(?: times|x) (?:as|the|faster|quicker|more|less|"
    r"fewer|cheaper|smaller|shorter|larger|bigger|better|higher|lower)|x)|"
    r"(?P<three>tripl(?:ed|ing))|twice (?:as|the)|doubl(?:ed|ing)|halv(?:ed|ing)|(?:in|by) half)\b",
    re.IGNORECASE,
)
_BY_HALF = re.compile(r"\b(?:50|100) ?(?:%|per ?cent\b)", re.IGNORECASE)

# Claims that weigh more than others. Each needs a line on the profile that says the same kind
# of thing about the same work.
_STRONG: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"\b(?:{words})\b", re.IGNORECASE), say)
    for words, say in (
        (
            r"led|lead|leads|leading|headed|heading|manag(?:e|es|ed|ing|er)|supervis\w+|"
            # Package management is no one's boss.
            r"(?:team|people|project|product|line|program(?:me)?|senior) management|"
            r"directed|chief|captain\w*|in charge|(?:report\w*|answer\w*) to me|under me",
            "Your profile doesn't say you led or managed this",
        ),
        (
            r"mentor\w*|coach\w*|tutor\w*|(?:taught|teach|teaches|teaching)(?! me\b)|onboarded|"
            r"train(?:ed|ing) (?:\w+ ){0,2}(?:people|staff|colleagues|employees|beginners|users|"
            r"customers|students|teachers|nurses|trainees|interns|juniors|\w+(?:ist|er|or)s)",
            "Your profile doesn't say you taught or mentored anyone like this",
        ),
        (
            r"own(?:ed|er|ership|ing)|(?:i|who) own|responsib\w+|co-?found\w+|found(?:ed|er|ing)|"
            r"sole(?:ly)?|single-?handed(?:ly)?|from scratch|by myself|alone|"
            r"on my own(?! (?:\w+ )?(?:machine|computer|laptop|time|site)\b)",
            "Your profile doesn't say this was yours alone",
        ),
        (
            r"halv\w+|doubl\w+|tripl\w+|twice|half the|three times|\w+ times (?:as|faster)|faster|"
            r"quicker|cheaper|fewer|cut|reduc\w+|sav(?:ed|ing|ings)|shorten\w*|lower(?:ed|ing)|"
            r"increas\w+|grew|growth|rais(?:ed|ing)|boost\w*|accelerat\w+|sped|speeding",
            "Your profile doesn't show this result",
        ),
        (
            r"dozens|hundreds|thousands|millions|billions|"
            r"(?:few|several|couple(?: of)?) (?:dozen|hundred|thousand|million|billion)",
            "Your profile doesn't give a number like this",
        ),
        (
            r"certif\w+|licen[cs]ed?|award\w*|prizes?|winner|winning|won|patent\w*|publish\w*",
            "Your profile doesn't mention this",
        ),
        (
            r"taught me|showed me|gave me|learn(?:ed|t) (?:to|how|that|what|why)",
            "Your profile doesn't say what you got out of this",
        ),
        (
            # "By adding an index" is a thing they did. These are how someone says they are.
            r"by (?:always |only )?(?:keeping|making|focus+ing|listening|asking|thinking|staying|"
            r"paying|following|breaking|sticking|being)|"
            r"i (?:always|usually|normally|typically|generally|tend to|make sure|try to)",
            "Your profile doesn't say you work like this",
        ),
    )
)
_OFTEN = re.compile(
    r"\b(?:daily|nightly|weekly|every (?:single )?(?:day|morning|night|week|month)|"
    r"day[- ]to[- ]day|regularly|constantly|routinely|all the time)\b",
    re.IGNORECASE,
)
# Two lines that share only these aren't about the same work.
_SMALL = stems_of(
    """
    the and that this these those with from into onto for you your they their them has have had
    was were are been being can could would should will not nor but also both all any some such
    same other than then when where which who what how why its our out off own one two over
    under very more most only just through during after before between across while per via
    """
).keys()

# Everyday words, which nobody has to borrow from an ad. Words that would be a claim aren't
# here: production, scale, customers, complex, reliable, independently.
_PLAIN_IN_LETTERS = stems_of(
    """
    able accept act active actively actual actually adapt additional address again agree agreed
    ahead aim allow alongside already although always answer anyone anything apart approach april
    attention august autumn aware back bad basic because become before began begin behind believe
    best better beyond big bigger book bored boring both brief broken bug bugs busy buy calls care
    careful carefully carry case catch caught cause chance change changed changes changing check
    checked checks choice choose city class clean clear clearly close closed closely closer
    colleague colleagues comfortable common complete computer connect consider constraint contact
    context continue contribute control conversation core correct couple course curious current
    currently daily date december decide deep define defined definition depend depending describe
    desk detail details did didn didnt difference different difficult direct direction directly
    discuss discussion discussions doc docs document documented documents does doesn doing don done
    down during each earlier early easier easily easy edge effort eight either else email empty end
    ended ends enjoy enjoyed enough entire error errors especially etc evening eventually everyday
    everyone everything exact exactly excited excites exciting exist existing expectation explain
    explained eye face fail failed fails fair familiar far favourite february feedback feel few
    file files final finally find fine finish finished five fix fixed flow focus follow followed
    form forward found four free friday friend friends front full further future gap gaps general
    getting give glad goal goals goes going good got great ground group guess had half hand handful
    hands happen happened hard having head hear heard heart here him his home honest hour hours
    house human idea ideas important individual input inside interested interesting issue issues
    january job july june keep kept key kind large larger later law lead left less let life limited
    line list listen listened lists little live lived lives local logic long longer lost lot lots
    love low lunch machine made main major making march matter matters maybe mean meaning measure
    measured meet meeting meetings memory mention mentioned message met middle mind minute minutes
    miss missing mistake mistakes moment monday money month monthly more morning mostly move moved
    moving name names near nearby nearly necessary need never nice nightly nine nobody non note
    notes nothing notice november number numbers object objective october office often old older
    ones ongoing online open opened option options order ordinary original our ours outside overall
    page paper part particular particularly parts passion passionate past path patient people
    perhaps period personal phone pick picked piece pieces place places plain plan planned plans
    play please plenty plus point points position positive possible practical prefer prepare
    prepared present previous problem problems progress promise properly proud prove proved proven
    pull purpose push question questions quick quicker quickly quiet quite raise range rate rather
    reach read reader readers reading ready real really reason reasonable reasons recent recently
    record records regular regularly remain remaining remember remove repeat repeated reply request
    requests rest right room root round routine rule said same saturday save second seconds see
    seem seen self send sending sense sent september server servers seven share shared ship shipped
    short show side sides sign silent simple simpler since single sit site six size slow slowly
    small smaller smooth sometimes somewhere soon sort sound sounds source space speak specific
    spend spent spoke spoken spot spring stage stand start started starts state stay stayed step
    steps stick still stop stopped stops straight style subject successful such suddenly suit
    sunday sure surprise surprised table talk talked talking target team teams tell term text thank
    think thinking third thought three thrilled throughout thursday tidy today told tomorrow too
    took top topic topics touch touched track travel treat trouble true try trying tuesday turn
    twice two typical under unless until update updates usage useful usual usually various version
    versions very via view visit voice wait waiting walk wednesday week weekly went whether whole
    wide winter without woke wonder word words world worry worse worth wrong yesterday yet yourself
    """
).keys()


def in_common(sentence: str, line: Line) -> float:
    """How much a sentence and a line are about the same thing. Everyday words count little."""
    shared = (stems_of(sentence).keys() & stems_of(str(line)).keys()) - _SMALL
    everyday = len(shared & (PLAIN | _PLAIN_IN_LETTERS))
    # What it names, not what comes along: "I haven't used Airflow" says nothing about Python.
    skills = {match.skill.slug for match in find_skills(sentence)} & skills_in(str(line))
    return len(shared) - everyday + everyday / 4 + bool(skills)


def says_again(sentence: str, earlier: Iterable[str]) -> bool:
    """Whether one of the sentences before this one has said nearly all of it."""
    words = stems_of(sentence).keys() - _SMALL
    return len(words) >= 3 and any(
        len(words & stems_of(each).keys()) >= 0.75 * len(words) for each in earlier
    )


def _entries_named(sentence: str, entries: Iterable[Entry]) -> list[Entry]:
    said = f" {fold(sentence)} "
    return [entry for entry in entries if any(f" {fold(name)} " in said for name in entry.known_as)]


def _is_the_same(entry: Entry, company: str) -> bool:
    """Whether they've worked for the company they're writing to."""
    return not {*map(fold, entry.known_as)}.isdisjoint(map(fold, names_of(company)))


def _skills(text: str) -> list[tuple[str, str]]:
    return list({match.skill.slug: match.skill.name for match in find_skills(text)}.items())


def _years_of(match: re.Match[str]) -> float:
    """What was said: "2.5 years", "two and a half years", "a decade"."""
    if match[1] is None:
        return 1.5 if match[3] else 10
    years = float(digits_of(match[1]))
    return years + 0.5 if match[2] else years


def _numbers_in(text: str) -> frozenset[str]:
    return numbers_in(without_months(text))


def _list(words: Iterable[str]) -> str:
    words = list(words)
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} or {words[-1]}"
