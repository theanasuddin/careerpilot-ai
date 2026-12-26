"""Holding each sentence of a letter to the ad and to the profile.

What a sentence says about the person has to be on their profile or in their own words, and
what it says about the employer has to be in the ad. The rules look for what models get wrong:
skills, numbers and names from nowhere, words borrowed from the ad, a project moved to another
job, and "led" where the profile says "helped". They can't tell whether a sentence is true,
only that nothing backs it, so the person has the last word.
"""

import calendar
import math
import re
from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, field, replace
from functools import cached_property, lru_cache
from typing import Self

from landswell.documents.redact import redact
from landswell.letters.everyday import (
    ANY_EMPLOYER,
    EVERYDAY,
    PLAIN_IN_LETTERS,
    SAYS_LITTLE,
    SMALL,
)
from landswell.letters.private import life_in, promises_in
from landswell.letters.sides import SHOWS, Part, Side, parts_of
from landswell.letters.stories import Story, that_answer
from landswell.letters.text import names_of, sentences_of
from landswell.llm.grounding import (
    PLAIN,
    Line,
    all_skills,
    all_words,
    basis_of,
    has_stem,
    skills_in,
    stems_of,
    unknown_names,
    without_months,
)
from landswell.llm.plain import has_link
from landswell.matching.evidence import level_name, years_label
from landswell.reading.degrees import Degree, degrees_in
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.reading.numbers import (
    IN_DIGITS,
    IN_WORDS,
    changes_in,
    digits_of,
    numbers_in,
    written_in_digits,
)
from landswell.reading.skills import find_skills, is_a_kind_of_work
from landswell.sources.text import fold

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
    # "since August 2024", and how many years ago it began and ended.
    when: str = ""
    began: float = 0.0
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
    # What they've told about themselves, and what of it goes to a model: the story that has to do
    # with this ad, or with a question.
    stories: tuple[Story, ...] = ()
    told: tuple[Story, ...] = ()
    # Lines of the ad that ask for something the profile doesn't show, and the one thing that
    # a letter should be open about.
    missing: tuple[Line, ...] = ()
    gap: Gap | None = None
    # What the person knows, and what the ad asks for.
    skills: frozenset[str] = frozenset()
    asked: frozenset[str] = frozenset()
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
        """The employer's words too, but a model gets them apart from the ad. Other stories go
        with it than with the ad."""
        if not asked:
            return self
        before = {story.label for story in self.told}
        # What they've just said and also keep for later is told once.
        now = " ".join(line.text for line in self.own)
        told = tuple(
            story
            for story in that_answer(self.stories, asked)
            if any(line.text not in now for line in story.lines)
        )
        return replace(
            self,
            whole_ad=(*self.whole_ad, Line(asked, ASKED)),
            told=told,
            profile=(
                *(line for story in told for line in story.lines),
                *(line for line in self.profile if line.where not in before),
            ),
        )

    @property
    def theirs(self) -> list[Line]:
        return list(dict.fromkeys([*self.ad, *self.whole_ad, *self.own]))

    @property
    def mine(self) -> list[Line]:
        return list(dict.fromkeys([*self.profile, *self.whole_profile, *self.own]))

    @cached_property
    def said(self) -> tuple[Line, ...]:
        """All that's in their own words, about this job or anywhere."""
        return (*self.own, *(line for story in self.stories for line in story.lines))

    @cached_property
    def about(self) -> frozenset[str]:
        """All skills that come up on either side. When Go is one of them, "I built it in Go"
        can't be anything else."""
        return self.skills | self.asked | all_skills([*self.theirs, *self.mine])


@dataclass(frozen=True)
class Checked:
    # What nothing backs up, in plain words. Empty when all is well.
    doubts: tuple[str, ...]
    # The lines it rests on, the ad's first.
    ad: tuple[Line, ...] = ()
    profile: tuple[Line, ...] = ()
    # What it says came of their work, when no line does: "so the page loads before anyone gives
    # up". It may well be true.
    guesses: tuple[str, ...] = ()
    # Skills that it says they have, and their profile doesn't.
    skills: tuple[str, ...] = ()
    # Whose thought it ended with, for a sentence after it that doesn't say.
    side: Side | None = None


@dataclass
class _Found:
    # The whole sentence, when only a part of it is looked up, and the names in it that nobody
    # has said before.
    sentence: str = ""
    names: list[str] = field(default_factory=list)
    doubts: list[str] = field(default_factory=list)
    guesses: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    ad: list[Line] = field(default_factory=list)
    profile: list[Line] = field(default_factory=list)


def check_claims(sentence: str, grounds: Grounds, before: Side | None = None) -> Checked:
    """`before` is the side of the sentence before this one in the same paragraph."""
    lines = [*grounds.theirs, *grounds.mine]
    names = unknown_names(sentence, lines, grounds.company, grounds.about)
    found = _Found(sentence, names)
    here = _entries_named(sentence, grounds.entries)
    # "At Wolt I ..." is about the person when they've worked there, also in a letter to Wolt.
    parts = parts_of(sentence, "" if here else grounds.company)
    # "At Loimu an index made it faster" is about their work too, whatever came before it.
    side = "person" if any(not _is_the_same(entry, grounds.company) for entry in here) else before
    found.doubts += life_in(sentence, parts, grounds.company, grounds.said, grounds.mine)
    # "And who gets the call at night?" is for the reader to answer, whoever it was about before.
    asks = _is_a_question(sentence)
    for part in parts:
        if part.general or (asks and not part.side):
            _of_either(part.text, grounds, found)
            continue
        side = part.side or side
        if side and not part.side and _is_about_both(part.text, side, grounds):
            side = None
        if side != "employer":
            found.doubts += promises_in(part.text, grounds.said, grounds.mine)
        if side == "employer":
            _of_employer(part.text, grounds, found)
        elif side == "person" and not part.wish:
            _of_person(part, grounds, here, found)
        else:
            _of_either(part.text, grounds, found)
    if names:
        told = _side_by_side(names, sentence)
        found.doubts.append(f"Neither the ad nor your profile mentions {_list(told)}.")
    if has_link(sentence):
        found.doubts.append("It has a link or an address in it.")
    return Checked(
        tuple(dict.fromkeys(found.doubts)),
        tuple(dict.fromkeys(found.ad)),
        tuple(dict.fromkeys(found.profile)),
        tuple(found.guesses),
        tuple(dict.fromkeys(found.skills)),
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
    basis = basis_of(
        text, [], [*here, whole], grounds.theirs,
        also_plain=PLAIN_IN_LETTERS, about=grounds.about,
    )  # fmt: skip
    wrong, unsure = found.doubts, list[str]()
    skills = {match.skill.name: match for match in find_skills(text, about=grounds.about)}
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
    small = PLAIN | PLAIN_IN_LETTERS | SMALL | named
    return [
        word
        for stem, word in stems_of(new).items()
        if stem in theirs and stem not in before and stem not in small and len(word) > 3
    ]


# An answer said aloud


@dataclass(frozen=True)
class SaidAloud:
    # Tools they say they've worked with, which their profile doesn't have.
    tools: tuple[str, ...] = ()
    # "Your profile has about 5.5 years of related work.", when they've claimed more.
    years: str | None = None


def said_aloud(sentences: Iterable[str], grounds: Grounds) -> SaidAloud:
    """What doesn't go together with the profile. Someone who tells a story says a lot that no
    profile has, and all of it may be true, so only tools and years count here."""
    tools: list[str] = []
    found = _Found()
    side: Side | None = None
    for sentence in sentences:
        for part in parts_of(sentence, grounds.company):
            side = part.side or side
            if side == "employer" or part.wish or NOT_YET.search(part.text):
                continue
            tools += [
                name
                for slug, name in _skills(part.text, grounds.about)
                if slug not in grounds.skills and not is_a_kind_of_work(name)
            ]
            _check_years(part.text, grounds, found)
    return SaidAloud(tuple(dict.fromkeys(tools)), next(iter(found.doubts), None))


# The person


def _of_person(part: Part, grounds: Grounds, here: Sequence[Entry], found: _Found) -> None:
    text = part.text
    own = grounds.mine
    if NOT_YET.search(text):
        # "I haven't used Kafka" is honest when the profile doesn't have it, and "only RabbitMQ"
        # when it does.
        unused = _skills(_ONLY.sub("", text), grounds.about)
        if known := [name for slug, name in unused if slug in grounds.skills]:
            found.doubts.append(f"Your profile says you know {_list(known)}.")
        used = _skills(" ".join(_ONLY.findall(text)), grounds.about)
        if unknown := [name for slug, name in used if slug not in grounds.skills]:
            found.doubts.append(f"Your profile doesn't mention {_list(unknown)}.")
        return
    text = _check_years(text, grounds, found)
    # "From 2 s to 300 ms" is faster, so that word needs no line of its own.
    shown = _check_strength(text, grounds, here, found) | _check_languages(text, grounds, found)
    text = _check_factors(text, own, found)
    _check_degree(text, grounds, found)
    for match in _WHEN.finditer(text):
        if not any(match[0].lower() in str(line).lower() for line in own):
            found.doubts.append(f"Your profile doesn't say this was \u201c{match[0]}\u201d.")
    _check_months(text, grounds, here, found)
    found.guesses += (guesses := _guessed(text, own))
    found.doubts += [
        f"Your profile doesn't say this came of it (\u201c{guess}\u201d)." for guess in guesses
    ]
    plain = PLAIN_IN_LETTERS | EVERYDAY | _told_by(grounds.skills) | shown
    basis = basis_of(
        text, [], own, grounds.ad,
        known_skills=_amounting_to(grounds), also_plain=plain, about=grounds.about,
    )  # fmt: skip
    said = fold(" ".join(re.findall(r"\u201c(.+?)\u201d", " ".join(found.doubts)))).split()
    unfounded = [*basis.unfounded, *_from_nowhere(text, found, own, grounds, plain)]
    missing = [word for word in unfounded if fold(word) not in said]
    if missing := _as_written(missing, _miscounted(text, own), text):
        found.doubts.append(f"Your profile doesn't mention {_list(missing)}.")
        named = _skills(" ".join(missing), grounds.about)
        found.skills += [name for slug, name in named if slug not in grounds.skills]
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


def _from_nowhere(
    text: str, found: _Found, own: Iterable[Line], grounds: Grounds, plain: Set[str]
) -> list[str]:
    """Words that nobody has said before, in a sentence that no line of its side is about: "I run
    marathons", "you won an award". With two words in common it's one of those lines, told in
    another way. A question claims nothing."""
    if _is_a_question(found.sentence):
        return []
    words = stems_of(text).copy()
    for match in find_skills(text, about=grounds.about):
        for stem in stems_of(text[match.start : match.end]):
            words.pop(stem, None)
    known = all_words([*grounds.mine, *grounds.theirs, *map(Line, found.names)])
    known |= PLAIN | plain | SMALL
    new = [word for stem, word in words.items() if not has_stem(known, stem)]
    said = stems_of(found.sentence).keys() - SMALL
    if new and any(len(said & stems_of(str(line)).keys()) >= 2 for line in own):
        return []
    return new


def _check_years(text: str, grounds: Grounds, found: _Found) -> str:
    """Years are added up from the dates on the profile. Returns the text without them."""
    for clause in re.split(r"[,;]", text):
        most, where = _years_behind(clause, grounds)
        for match in _YEARS.finditer(clause):
            # Up to the next half year.
            too_many = _years_of(match) > max(math.ceil(most * 2 - 0.1) / 2, 1)
            if too_many and not _of_something_else(match, clause, grounds.mine):
                total = years_label(most) if most < 1 else f"about {years_label(most)}"
                found.doubts.append(f"Your profile has {total} {where}.")
    return _YEARS.sub("years", text)


def _of_something_else(years: re.Match[str], clause: str, own: Iterable[Line]) -> bool:
    """ "Cleaned ten years of sensor data" is a week's work, and a line of theirs says so."""
    about = stems_of(clause.replace(years[0], "")).keys() - SMALL
    return any(
        len(about & stems_of(line.text).keys()) >= max(1, min(2, len(about)))
        and any(_years_of(match) == _years_of(years) for match in _YEARS.finditer(line.text))
        for line in own
    )


def _check_months(text: str, grounds: Grounds, here: Sequence[Entry], found: _Found) -> None:
    """ "Since August" is this year's August to a reader. When it was the one before, or the one
    before that, the year has to be there."""
    for match in _A_MONTH.finditer(text):
        month = match["month"].capitalize()
        alone = re.compile(rf"\b{month}\b(?! (?:19|20)\d\d)")
        if any(alone.search(line.text) for line in [*grounds.mine, *grounds.theirs]):
            continue
        named = [entry for entry in here or grounds.entries if month in entry.when]
        ago = {when: years for entry in named for when, years in _months_in(entry)}
        ago = {when: years for when, years in ago.items() if when.startswith(month)}
        if not ago:
            found.doubts.append(f"Your profile doesn't say this was in {month}.")
        elif min(ago.values()) >= 1:
            when = min(ago, key=lambda when: ago[when])
            found.doubts.append(
                f"Your profile says {when}. Without the year it sounds like last {month}."
            )


def _months_in(entry: Entry) -> Iterable[tuple[str, float]]:
    """ "August 2024" and how many years ago that was, for both ends of a job."""
    first, _, last = entry.when.removeprefix("since ").partition(" to ")
    yield first, entry.began
    if last:
        yield last, entry.ended


def _guessed(text: str, own: Sequence[Line]) -> list[str]:
    """What a sentence says came of someone's work, when their lines about that work don't.
    "The run stops, so a wrong number doesn't get out" follows from "Wrote checks that stop a run
    when a number looks wrong"."""
    found: list[str] = []
    for match in _CAME_OF_IT.finditer(text):
        before, after = text[: match.start()], match["clause"]
        words = stems_of(after).keys() - SMALL - SAYS_LITTLE
        if len(words) < 2 or _HOW_THEY_ARE.search(before) or _FOR_THEM.search(after):
            continue
        numbers = _numbers_in(after)
        work = stems_of(before).keys() - SMALL
        for line in [line.text for line in own]:
            if numbers and numbers <= _numbers_in(line):
                break
            stems = stems_of(line).keys()
            of_this_work = len(work & stems) >= min(2, len(work))
            if of_this_work and len(words & stems) >= len(words) / 2:
                break
        else:
            found.append(match["what"].strip())
    return found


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
    # "I worked nights in that hospital for six years", before they wrote any code.
    about = stems_of(clause).keys() - SMALL
    for entry in titled:
        if entry.years > grounds.years and any(
            len(about & stems_of(str(line)).keys()) >= 2 for line in entry.lines
        ):
            return entry.years, f"at {entry.known_as[0]}"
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
    if groups and (enough := _GOOD_ENOUGH.search(text)):
        shown.update(stems_of(enough[0]))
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
    # "At Solita I ran Kafka on call" is something they may have told.
    lines += [line.text for line in grounds.said if _entries_named(line.text, here)]
    for slug, name in _skills(text, grounds.about):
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
    if find_skills(text, about=grounds.about):
        # Anyone may say that they use English every day. With a tool it's a claim.
        families.append((_OFTEN, "Your profile doesn't say how often you do this"))
    for family, say in families:
        match = family.search(text)
        if match is None or (match[0].lower() == "alone" and not _I.search(text)):
            continue
        words = stems_of(text).keys() - SMALL - stems_of(match[0]).keys()
        shows = _SO_OFTEN if family is _OFTEN else family
        if any(
            (shows.search(line) or (say == _NO_RESULT and _is_the_same_change(text, line)))
            and (words & stems_of(line).keys() or _numbers_in(text) & _numbers_in(line))
            for line in map(str, [*lines, *grounds.said])
        ):
            shown.update(stems_of(match[0]))
        else:
            found.doubts.append(f"{say} (\u201c{match[0]}\u201d).")
    return frozenset(shown)


def _is_the_same_change(text: str, line: str) -> bool:
    """ "I cut it from five hours to two" needs no "cut" in a line that says from what to what."""
    return not set(changes_in(text)).isdisjoint(changes_in(line))


def _check_factors(text: str, lines: Sequence[Line], found: _Found) -> str:
    """ "Ten times faster" has to come to what the lines say, and from 2 s to 300 ms is about
    seven times. Returns the text without it."""
    for match in _FACTOR.finditer(text):
        factor = _factor_of(match)
        if not any(_comes_to(factor, line.text) for line in lines):
            found.doubts.append(f"{_NO_RESULT} (\u201c{match[0]}\u201d).")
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


# The employer, and neither


def _of_employer(text: str, grounds: Grounds, found: _Found) -> None:
    text = _IN_PLACE_OF.sub(lambda of: "" if _is_mine(of["mine"], grounds) else of[0], text)
    theirs, plain = grounds.theirs, PLAIN_IN_LETTERS | EVERYDAY
    basis = basis_of(text, [], theirs, grounds.profile, also_plain=plain, about=grounds.about)
    new = _from_nowhere(text, found, theirs, grounds, plain | ANY_EMPLOYER)
    unfounded = [*basis.unfounded, *new]
    if (best := _AT_THE_TOP.search(text)) and not any(
        _AT_THE_TOP.search(line.text) for line in theirs
    ):
        found.doubts.append(f"The ad doesn't say this (\u201c{best[0]}\u201d).")
    elif missing := _as_written(unfounded, _miscounted(text, theirs, A_FEW), text):
        found.doubts.append(f"The ad doesn't mention {_list(missing)}.")
    found.ad += basis.lines


# "You have the same Fridays, with 140 harbours in place of saunas." The harbours are theirs, and
# the saunas are what the person knows.
_IN_PLACE_OF = re.compile(
    r"\b(?:in place of|instead of|rather than|where (?:mine|ours) (?:was|were|is|are|had|has))\s+"
    r"(?P<mine>[^,;.:?!]{1,80})",
    re.IGNORECASE,
)


def _is_mine(words: str, grounds: Grounds) -> bool:
    """Whether the profile has all of it that isn't an everyday word."""
    known, mine = PLAIN | PLAIN_IN_LETTERS | SMALL | EVERYDAY, all_words(grounds.mine)
    named = [stem for stem in stems_of(words) if not has_stem(known, stem)]
    return bool(named) and all(has_stem(mine, stem) for stem in named)


def _is_about_both(text: str, side: Side, grounds: Grounds) -> bool:
    """ "A sauna has the same problem" goes on from a sentence about harbours, and saunas are what
    the person knows. The other way round it has to compare the two, because "the payment
    terminals came next" would be a claim about their work."""
    if side == "person" and not _compares(text):
        return False
    here, there = grounds.theirs, grounds.mine
    if side == "person":
        here, there = there, here
    words = stems_of(text).copy()
    for match in find_skills(text, about=grounds.about):
        for stem in stems_of(text[match.start : match.end]):
            words.pop(stem, None)
    known = all_words(here) | PLAIN | PLAIN_IN_LETTERS | SMALL | EVERYDAY
    others = all_words(there)
    return any(has_stem(others, stem) and not has_stem(known, stem) for stem in words)


def _of_either(text: str, grounds: Grounds, found: _Found) -> None:
    """What someone would like, or a sentence that doesn't say whose it is."""
    lines = [*grounds.theirs, *grounds.mine]
    text = _FACTOR.sub(" ", text)
    basis = basis_of(text, [], lines, (), known_skills=grounds.skills, about=grounds.about)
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


# "A harbour has the same rush", "children are a harder audience".
_COMPARES = (
    re.compile(r"\b(?:is|are|has|have|needs?|takes?)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:same|similar|alike|different|like|more|less|fewer|as \w+ as|better|worse|harder|"
        r"easier|bigger|smaller|faster|slower|longer|shorter|stricter)\b",
        re.IGNORECASE,
    ),
)


def _compares(text: str) -> bool:
    verb, comparison = _COMPARES
    first = verb.search(text)
    return first is not None and comparison.search(text, first.end()) is not None


# "You're the leading payment company in the Nordics", and not "I'd fix the largest pile first".
_AT_THE_TOP = re.compile(
    r"\b(?:(?:the|a|one of the|\w+['\u2019]s) (?:\w+ )?(?:largest|biggest|leading|oldest|top|"
    r"fastest[- ]growing|number one|best[- ]known)(?= (?:[\w-]+ ){0,3}(?:company|companies|"
    r"consultancy|employers?|bank|firm|maker|name|player|provider|team|in|of|for|on|among)\b)|"
    r"market leader|award\w*|prizes?|world[- ]class|"
    r"famous|well[- ]known|known for|funding round|raised (?:money|funding|[$\u20ac\d]\S*))\b",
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
# "My Finnish is good enough for a classroom."
_GOOD_ENOUGH = re.compile(r"\benough (?:to|for)\b[^,;.]*", re.IGNORECASE)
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
    r"(?:used|worked|built|run|done|tried|tested|know|touched|written|experience|spent|studied|designed|"
    r"deployed|managed|maintained|operated|programmed|taught|led)"
)
# "New to", "still learning" and "haven't used".
NOT_YET = re.compile(
    rf"\b(?:{_NOT}\s+(?:\w+\s+){{0,2}}?(?:{_DONE}|had|have)|new to (?:me|my \w+)|yet to|"
    r"still learning|"
    r"am learning|'m learning)\b",
    re.IGNORECASE,
)
# "Only FreeRTOS, so any other RTOS would be new to me."
_ONLY = re.compile(r"\b(?:only|just)\b[^,;.]*|\b(?:an)?other [\w-]+", re.IGNORECASE)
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
# "Since August", with no year behind it. "From January to May 2024" has one.
_A_MONTH = re.compile(
    r"\b(?:since|in|from|until|till|by|during|last|this|early|late|mid|end of) "
    rf"(?P<month>{'|'.join(calendar.month_name[1:])})\b"
    r"(?!(?: (?:to|until|till|and|through|or) \w+)?,? (?:of )?(?:19|20)\d\d\b)(?! \d)",
    re.IGNORECASE,
)
# "So the page loads before anyone gives up." What the person does next isn't a result, and
# neither is what the reader gets.
_CAUSES = (
    r"(?:means?|meant|makes?|made|lets?|keeps?|kept|gives?|gave|helps?|helped|saves?|saved) "
    r"(?:that )?"
)
_CAME_OF_IT = re.compile(
    r"(?P<what>(?:(?<=, )so (?:that )?|\bso that |\bso (?=(?:the|an?|each|every|no|nobody|no one|"
    r"everyone|everybody|anyone|people|they|it|this|that|these|those)\b)|"
    rf"\bwhich {_CAUSES}|^(?:this|that|it) (?:also )?{_CAUSES}|(?<=, )meaning (?:that )?)"
    r"(?!(?:i|we|you|your|my|our|far|much|many|long|often)\b)(?P<clause>[^,;.?]+))",
    re.IGNORECASE,
)
# "I'm used to nights, so a week on call is fine", and "so that part would be new to me".
_HOW_THEY_ARE = re.compile(
    r"\bI(?:['\u2019]m| am| live| know| speak|['\u2019]ve (?:lived|only|never))\b|"
    r"\b[Mm]y (?:[A-Z]\w+|(?:native|first|second|mother) \w+) is\b"
)
_FOR_THEM = re.compile(r"\b(?:me|I|myself|you|your|would|wouldn['\u2019]t)\b")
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
_I = re.compile(r"\b(?:i|we|me)\b", re.IGNORECASE)
_NO_RESULT = "Your profile doesn't show this result"
_STRONG: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"\b(?:{words})\b", re.IGNORECASE), say)
    for words, say in (
        (
            r"led|leads|leading|headed|heading|manag(?:e|es|ed|ing)|supervis\w+|"
            # "My manager asked me" is about somebody else.
            r"(?<!\bmy )(?<!\byour )(?<!\bour )(?:lead|manager)|"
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
            r"own(?:ed|ership|ing)|(?:i|who) own|(?:the|sole|product|process|service) owner|"
            r"i was the (?:one|only (?:one|person)) (?:who|to)|"
            r"owner of|responsib\w+|co-?found\w+|found(?:ed|er|ing)|"
            r"sole(?:ly)?|single-?handed(?:ly)?|from scratch|by myself|alone|"
            r"on my own(?! (?:\w+ )?(?:machine|computer|laptop|time|site)\b)",
            "Your profile doesn't say this was yours alone",
        ),
        (
            # A double booking isn't twice as much of anything.
            r"halv\w+|doubl(?:ed|ing)|double(?! \w*(?:book|check|click|sid))|tripl\w+|twice|"
            r"half the|three times|\w+ times (?:as|faster)|faster|"
            r"quicker|cheaper|fewer|cut|reduc\w+|sav(?:ed|ing|ings)|shorten\w*|lower(?:ed|ing)|"
            r"increas\w+|grew(?! up)|growth|rais(?:ed|ing)|boost\w*|accelerat\w+|sped|speeding",
            _NO_RESULT,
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
            # "I learned to build web pages" is a craft, which has to be on the profile itself.
            r"taught me|showed me|gave me|learn(?:ed|t) (?:how to|to)(?! (?:build|write|code|"
            r"program|use|make|read|speak)\b)|learn(?:ed|t) (?:how(?! to)|that|what|why)",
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


# "Forty pipelines a night" are what someone runs every night.
_SO_OFTEN = re.compile(
    rf"{_OFTEN.pattern}|\b(?:a|per|each) (?:day|morning|night|week|month)\b", re.IGNORECASE
)


def _is_a_question(sentence: str) -> bool:
    return sentence.rstrip(" \"'\u201d").endswith("?")


def says_again(sentence: str, earlier: Iterable[str]) -> bool:
    """Whether one of the sentences before this one has said nearly all of it. An offer to show
    something is new, and most of all when the letter has told about it."""
    words = stems_of(sentence).keys() - SMALL
    return (
        len(words) >= 3
        and not SHOWS.search(sentence)
        and any(len(words & stems_of(each).keys()) >= 0.75 * len(words) for each in earlier)
    )


def has_the_numbers(sentence: str, earlier: Iterable[str]) -> bool:
    """Whether one of the sentences before this one had two of its numbers together: "from 2 s to
    300 ms"."""
    numbers = _numbers_in(sentence)
    return len(numbers) > 1 and any(len(numbers & _numbers_in(each)) > 1 for each in earlier)


def _entries_named(sentence: str, entries: Iterable[Entry]) -> list[Entry]:
    said = f" {fold(sentence)} "
    return [entry for entry in entries if any(f" {fold(name)} " in said for name in entry.known_as)]


def _is_the_same(entry: Entry, company: str) -> bool:
    """Whether they've worked for the company they're writing to."""
    return not {*map(fold, entry.known_as)}.isdisjoint(map(fold, names_of(company)))


def _skills(text: str, about: Set[str] = frozenset()) -> list[tuple[str, str]]:
    found = find_skills(text, about=about)
    return list({match.skill.slug: match.skill.name for match in found}.items())


def _as_written(words: Iterable[str], counted: Sequence[str], text: str) -> list[str]:
    """What nobody mentions, for the person to read: "Fridays" with its capital, "twelve clusters"
    without "clusters" next to it, and "visual studio" as the one name that it is."""
    said = fold(" ".join(counted)).split()
    shown: list[str] = []
    ends = -1
    places = [(_place_of(word, text), word) for word in words if fold(word) not in said]
    for (start, end), word in sorted(places, key=lambda each: each[0]):
        # The capital of the first word says nothing.
        written = text[start:end] if start else word
        if start == ends + 1 and text[ends] in " -":
            if shown[-1].islower() and written[0].isupper():
                shown[-1] = shown[-1].capitalize()
            shown[-1] += text[ends] + written
        else:
            shown.append(written or word)
        ends = end if start < end else -1
    return [*shown, *counted]


def _side_by_side(names: Iterable[str], text: str) -> list[str]:
    """ "Visual" and "Studio" as the one name that they are in the text."""
    shown: list[str] = []
    for name in names:
        if shown and f"{shown[-1]} {name}" in text:
            shown[-1] += f" {name}"
        else:
            shown.append(name)
    return shown


def _place_of(word: str, text: str) -> tuple[int, int]:
    """Where a word stands in a text, inside of a sentence if it can be. Nowhere when a rule calls
    it something else: "Kubernetes" for "k8s"."""
    there = re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.IGNORECASE)
    all_of_them = list(there.finditer(text))
    inside = next((match for match in all_of_them if match.start()), None)
    found = inside or next(iter(all_of_them), None)
    return found.span() if found else (len(text), len(text))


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
