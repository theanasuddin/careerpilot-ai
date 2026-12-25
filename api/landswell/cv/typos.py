"""Typing mistakes in someone's CV: where they are, and how to put one right everywhere."""

import itertools
import re
from collections.abc import Callable, Collection, Iterator
from copy import deepcopy
from dataclasses import dataclass
from functools import partial

from sqlalchemy.ext.asyncio import AsyncSession

from landswell.cv.entries import entries
from landswell.cv.wording import own_kind
from landswell.db.models import Profile, ProfileItem
from landswell.jobs.watchlist import WATCHLIST
from landswell.profile.shapes import ItemKind
from landswell.profile.store import ProfileParts, replace_skills, touch
from landswell.reading.skills import skill_named, well_written
from landswell.reading.spelling import Kind, Typo, is_english, name_meant, typos_in

# So many characters on each side of a typo show where it is.
AROUND = 40
# In the order of the profile page. What people call a project or a paper is up to them.
_TITLES: tuple[tuple[ItemKind, Kind, str], ...] = (
    ("experience", "title", "in a job title"),
    ("education", "title", "in the name of a degree"),
    ("project", "name", "in the name of a project"),
    ("certificate", "title", "in the name of a certificate"),
    ("publication", "name", "in the title of a publication"),
    ("volunteering", "title", "in the name of a volunteer role"),
)


@dataclass(frozen=True)
class _Text:
    text: str
    kind: Kind
    # Its address on the profile page, and the same in words.
    where: str
    said: str
    # Puts another text in its place.
    put: Callable[[str], None]


@dataclass(frozen=True)
class Misspelt:
    """A word that looks wrong, and all the places it's in."""

    places: tuple[tuple[_Text, Typo], ...]

    @property
    def word(self) -> str:
        """As it's written where it comes first."""
        return self.places[0][1].word

    @property
    def meant(self) -> tuple[str, ...]:
        return self.places[0][1].meant

    @property
    def key(self) -> str:
        return _key(self.word)

    @property
    def where(self) -> str:
        return self.places[0][0].where

    @property
    def what(self) -> str:
        return self.places[0][1].what

    @property
    def why(self) -> str:
        text, typo = self.places[0]
        if text.kind == "skill" and (
            skill := skill_named(_put_right(text.text, typo, self.meant[0]))
        ):
            return f"It's {text.said}, so jobs that ask for {skill.name} don't count it."
        count = len(self.places)
        times = "twice" if count == 2 else f"{count} times"
        there = text.said if count == 1 else f"there {times}, first {text.said}"
        return f"It's {there}: \u201c{_around(text.text, typo)}\u201d"


def misspelt(profile: Profile, parts: ProfileParts) -> list[Misspelt]:
    """In the order of the profile page. Nothing for a CV that isn't in English."""
    texts = [text for text in _texts(profile, parts) if text.text]
    if not is_english(" ".join(text.text for text in texts if text.kind == "text")):
        return []
    known = _names(profile, parts)
    found: dict[str, list[tuple[_Text, Typo]]] = {}
    for text in texts:
        for typo in _typos_of(text, known):
            found.setdefault(_key(typo.word), []).append((text, typo))
    return [Misspelt(tuple(places)) for places in found.values()]


async def correct(
    session: AsyncSession, profile: Profile, parts: ProfileParts, word: str, meant: str
) -> bool:
    """Put a word right, everywhere it stands. False when it isn't there any more, or when
    `meant` isn't what we'd take it for. The caller commits."""
    found = next((each for each in misspelt(profile, parts) if each.key == _key(word)), None)
    if found is None or meant not in found.meant:
        return False
    for text, places in itertools.groupby(found.places, key=lambda place: place[0]):
        right = text.text
        # The last one first. A word is found by how much stands before it.
        for _, typo in reversed(list(places)):
            right = _put_right(right, typo, meant)
        text.put(right)
    if any(text.kind == "skill" for text, _ in found.places):
        # What it's compared by changes too, and the right one may be there already.
        await replace_skills(session, profile.user_id, [skill.name for skill in parts.skills])
    await touch(session, profile.user_id)
    return True


def _texts(profile: Profile, parts: ProfileParts) -> Iterator[_Text]:
    def of(owner: object, field: str, kind: Kind, where: str, said: str) -> _Text:
        return _Text(getattr(owner, field) or "", kind, where, said, partial(setattr, owner, field))

    yield of(profile, "headline", "title", "about-headline", "in the line under your name")
    yield of(profile, "summary", "text", "about-summary", "in your summary")
    for skill in parts.skills:
        yield of(skill, "name", "skill", "skills", "among your skills")
    for kind, title, said in _TITLES:
        for entry in entries(parts, kind):
            yield of(entry.item, "title", title, entry.at("title"), said)
            if kind == "education":
                school = entry.at("organization")
                yield of(entry.item, "organization", "name", school, "in the name of a school")
            for number, point in enumerate(entry.points):
                put = partial(_put_point, entry.item, number)
                yield _Text(point, "text", entry.at("points"), f"under {entry.name}", put)
    for place, own in enumerate(profile.own_sections or ()):
        if not own.get("on_cv", True) or own_kind(own["heading"]) == "references":
            continue  # These have names, titles and employers of other people.
        for number, line in enumerate(own["lines"]):
            put = partial(_put_line, profile, place, number)
            yield _Text(line, "text", f"own-{place}-points", f"under {own['heading']}", put)


def _put_point(item: ProfileItem, number: int, text: str) -> None:
    item.highlights = [*item.highlights[:number], text, *item.highlights[number + 1 :]]


def _put_line(profile: Profile, place: int, number: int, text: str) -> None:
    own = deepcopy(profile.own_sections)
    own[place]["lines"][number] = text
    profile.own_sections = own


def _names(profile: Profile, parts: ProfileParts) -> frozenset[str]:
    """Words that are right because someone or something is called that."""
    names = [profile.full_name, profile.city, *profile.links]
    names += [company.name for company in WATCHLIST]
    for item in parts.items:
        names += [item.organization, item.location, item.url]
        # "Tramtracker" is a name, and "Timetable managment system" isn't one.
        if item.kind == "project" and " " not in item.title:
            names.append(item.title)
    return frozenset(re.findall(r"[a-z]+", " ".join(filter(None, names)).lower()))


def _typos_of(text: _Text, known: Collection[str]) -> list[Typo]:
    if text.kind == "skill":
        if skill_named(text.text):
            return []
        if meant := name_meant(text.text.lower()):
            return [Typo(text.text, tuple(map(well_written, meant)), 0)]
    # The name of a school is no reason to believe what stands in it.
    return typos_in(text.text, () if text.kind == "name" else known, text.kind)


def _key(word: str) -> str:
    return " ".join(word.lower().split())


def _put_right(text: str, typo: Typo, meant: str) -> str:
    """The same text with the word that was meant: "Received" for "Recieved"."""
    right = next((each for each in typo.meant if each.lower() == meant.lower()), meant)
    return f"{text[: typo.start]}{right}{text[typo.start + len(typo.word) :]}"


def _around(text: str, typo: Typo) -> str:
    """ "… moved the API that recieved 2,000 orders a day to …" """
    before, after = text[: typo.start], text[typo.start + len(typo.word) :]
    if len(before) > AROUND:
        before = f"\u2026 {before[-AROUND:].partition(' ')[2]}"
    if len(after) > AROUND:
        after = f"{after[:AROUND].rpartition(' ')[0]} \u2026"
    return " ".join(f"{before}{typo.word}{after}".split())
