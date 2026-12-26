"""Interests, references and whatever else has no place among the jobs, studies and skills of a CV.

Rules find them, so no model has to read them. That matters most for references: they're other
people, with their names and phone numbers, and nobody asked them. And a model can't take military
service for a job, or the board game Go for a skill.
"""

import itertools
import re
from collections.abc import Iterable, Iterator, Sequence

from landswell.cv.wording import OwnKind, own_kind
from landswell.documents.draft import (
    NAME,
    DraftOwnSection,
    LineRange,
    is_bullet,
    join_lines,
)
from landswell.documents.headings import is_heading
from landswell.documents.points import DATES, NOW, broken_off, is_full, width_near
from landswell.documents.redact import is_contact_line
from landswell.profile.shapes import MAX_HIGHLIGHT, MAX_OWN_LINES, MAX_OWN_SECTIONS

# With more lines than this, it didn't end where we think it did.
_LONGEST: dict[OwnKind, int] = {
    "interests": 10,
    "references": 24,
    "military service": 4,
    "driving licence": 2,
}
# Interests in a list, with a word or two for each, fit in one line.
_FEW_WORDS = 3
_LONG = 40
_YEAR = re.compile(r"\d{4}|/\d\d\b")
_STILL = re.compile(NOW, re.IGNORECASE)
# "Tools:" on a line of its own
_TITLED = re.compile(r"\S+(?: \S+){0,3}:")
# What a line about how to reach someone begins with.
_HOW = re.compile(r"\+\d|\S+@|(?:tel|phone|mobile|puh|email|e-mail)\w*\b", re.IGNORECASE)
ON_REQUEST = re.compile(
    r"\b(?:request|interview|pyydettäessä|pyynnöstä|haastattelu\w*|begäran|intervju\w*|anfrage|"
    r"wunsch)\b",
    re.IGNORECASE,
)
# "Ludwig van der Berg" is a person. "Migration der Daten" and "Kuura Oy" aren't.
_PARTICLE = re.compile(r" (?:af|al|bin|da|de|del|di|van|von)(?: (?:de[nr]?|la|las|los))?(?= )")
_COMPANY = re.compile(r"(?:oyj?|abp?|gmbh|ag|ltd|inc|llc|a/?s|group)\.?", re.IGNORECASE)


def find_own_sections(lines: list[str], *, wrapped: bool) -> list[DraftOwnSection]:
    """`wrapped` is true for a PDF, where a paragraph is broken into lines."""
    found: dict[str, DraftOwnSection] = {}
    for number, line in enumerate(lines, 1):
        if not (opened := _opens(line)):
            continue
        kind, heading, rest = opened
        people = kind == "references"
        below = list(_below(lines, number, rest, wrapped=wrapped, people=people))
        last = max((at for at, text in below if text), default=0)
        texts = [text for at, text in below if at <= last]
        if not last or len(texts) > _LONGEST[kind]:
            continue
        # Between two dates there's a job, so this went too far.
        if kind != "military service" and any(_has_a_span(text) for text in texts):
            continue
        if people and not _names_someone(texts):
            continue
        width = width_near(lines, number, last) if wrapped else None
        said = _people(texts, width) if people else _listed(texts, width)
        if said:
            found.setdefault(
                heading.casefold(),
                DraftOwnSection(
                    heading=heading,
                    lines=[each[:MAX_HIGHLIGHT] for each in said[:MAX_OWN_LINES]],
                    spot=LineRange(first=number, last=last),
                ),
            )
    return list(found.values())[:MAX_OWN_SECTIONS]


def without_own_sections(lines: Sequence[str], sections: Iterable[DraftOwnSection]) -> list[str]:
    """The CV as a model gets to see it. The number of lines stays the same."""
    left = list(lines)
    for spot in (section.spot for section in sections):
        left[spot.first - 1 : spot.last] = [""] * (spot.last - spot.first + 1)
    return left


def _opens(line: str) -> tuple[OwnKind, str, str] | None:
    """What a heading is about, the heading, and what follows it: "Hobbies: chess, baking"."""
    heading, _, rest = join_lines([line]).partition(":")
    kind = own_kind(heading)
    if kind is None:
        return None
    heading = heading.strip()
    # Under a heading, what followed a colon begins a line of its own.
    return kind, heading.capitalize() if heading.isupper() else heading, _begun(rest.strip())


def _below(
    lines: list[str], number: int, rest: str, *, wrapped: bool, people: bool
) -> Iterator[tuple[int, str]]:
    """The lines of a section with their numbers. One that begins beside its heading is only a
    paragraph. The others go on until the next heading."""
    if rest:
        yield number, rest
    above = lines[number - 1]
    capitals = above.isupper()
    for at, line in enumerate(lines[number:], number + 1):
        if is_heading(line) or _opens(line):
            return
        # One that we don't know. The names of people can look like that, too.
        if not people and ((capitals and line.isupper()) or _TITLED.fullmatch(line)):
            return
        if rest and not (line and _goes_on(above, line, width_near(lines, number, at), wrapped)):
            return
        yield at, line
        above = line


def _goes_on(above: str, line: str, width: int, wrapped: bool) -> bool:
    if is_bullet(line):
        return False
    return broken_off(above, line) or (wrapped and is_full(above, line, width))


def _names_someone(lines: Sequence[str]) -> bool:
    """Consultants write what they did for their customers under this heading, too."""
    if any(is_contact_line(line) or ON_REQUEST.search(line) for line in lines):
        return True
    first = next(line for line in lines if line)
    name = re.split(r"[,;:(|\u2013\u2014]| - ", join_lines([first]))[0].strip()
    words = _PARTICLE.sub("", name).split()
    capitals = all(word[0].isupper() for word in words)
    return 2 <= len(words) <= 4 and capitals and not _COMPANY.fullmatch(words[-1])


def _has_a_span(text: str) -> bool:
    """ "2019 - 2021" or "Jan 2022 - present" """
    found = (dates[0] for dates in DATES.finditer(text))
    return any(len(_YEAR.findall(dates)) > 1 or _STILL.search(dates) for dates in found)


def _whole(lines: Sequence[str], width: int | None) -> list[str]:
    """Paragraphs that a PDF broke into lines, in one piece."""
    found: list[list[str]] = []
    above = ""
    for line in lines:
        if above and line and _goes_on(above, line, width or 0, width is not None):
            found[-1].append(line)
        elif line:
            found.append([line])
        above = line
    return [join_lines(each) for each in found]


def _listed(lines: Sequence[str], width: int | None) -> list[str]:
    """With a word or two in each line, all of it fits in one."""
    names = [join_lines([line]) for line in lines if line]
    short = all(len(name.split()) <= _FEW_WORDS and not re.search("[,;:.]", name) for name in names)
    # "Long walks with" and "my dog" are one of them. A small letter alone doesn't say so.
    cut = any(broken_off(above, below.upper()) for above, below in itertools.pairwise(names))
    in_one_line = len(names) > 1 and short and not cut
    return [_begun(", ".join(names))] if in_one_line else _whole(lines, width)


def _begun(text: str) -> str:
    """With a capital, unless it begins with a name such as iOS."""
    return text[:1].upper() + text[1:] if text.split(" ")[0].islower() else text


def _people(lines: Sequence[str], width: int | None) -> list[str]:
    """One line for each of them, with all that's said about them."""
    people: list[list[str]] = []
    above = ""
    for line in lines:
        text = join_lines([line])
        if not text:
            above = ""
            continue
        reached = bool(people) and any(map(is_contact_line, people[-1]))
        named = NAME.fullmatch(text.split(",")[0]) is not None
        # A name, a title and an employer often have a short line each.
        wrapped = width is not None and len(above) >= _LONG
        if not above or is_bullet(line) or (reached and named):
            people.append([text])
        elif not _HOW.match(text) and _goes_on(above, line, width or 0, wrapped):
            people[-1][-1] += f" {text}"
        else:
            people[-1].append(text)
        above = line
    if len(people) == 1 and not any(map(is_contact_line, people[0])):
        return people[0]
    return [", ".join(part.strip(" ,;|") for part in person) for person in people]
