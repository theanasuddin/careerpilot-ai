"""Someone's profile as a CV, with the changes for one job in their places.

The page with the changes and every kind of file begin here, so they can't differ in what they say.
"""

import math
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from careerpilot.cv.changes import Change, ChangeKind, key_of, key_of_own, place_of
from careerpilot.cv.wording import (
    WORDINGS,
    Called,
    Headed,
    PaperLanguage,
    Wording,
    language_of,
)
from careerpilot.db.models import Profile, ProfileItem
from careerpilot.matching.person import months_of
from careerpilot.profile.shapes import ItemKind
from careerpilot.profile.store import ProfileParts

# In the order they have on a CV.
KINDS: tuple[ItemKind, ...] = (
    "experience", "project", "education", "certificate", "publication", "volunteering",
)  # fmt: skip
# Students begin with their studies until they've worked for this long.
MONTHS_BEFORE_STUDIES = 24
# What fits on an A4 page in the Classic style, in lines and in characters a line. The compact
# one takes a third more, and the others a little less.
LINES_A_PAGE, CHARS_A_LINE = 55, 92


@dataclass(frozen=True)
class CvText:
    text: str
    # The change it's part of, where there is one.
    change: str | None = None


@dataclass(frozen=True)
class CvEntry:
    key: str
    title: str
    organization: str
    location: str
    when: str
    url: str | None
    lines: tuple[CvText, ...]
    # The changes to the order of its lines, and whether it's on this CV at all. `put_on` is for
    # one that isn't on their CV otherwise.
    order: str | None = None
    left_out: str | None = None
    put_on: str | None = None
    # What `when` says: "2024-08", None, and whether it still goes on.
    dates: tuple[str | None, str | None, bool] = (None, None, False)

    @property
    def place(self) -> str:
        """ "Stromwerk Energy, Berlin" """
        return ", ".join(filter(None, [self.organization, self.location]))


@dataclass(frozen=True)
class CvSection:
    kind: ItemKind
    heading: str
    entries: tuple[CvEntry, ...]
    order: str | None = None


@dataclass(frozen=True)
class CvOwnSection:
    """Interests, references or whatever else has a heading of their own."""

    key: str
    # What it says on the profile. On the CV it's in the language of the others.
    typed: str
    heading: str
    lines: tuple[str, ...]
    left_out: str | None = None
    put_on: str | None = None


@dataclass(frozen=True)
class NotOnIt:
    """Something on the profile that isn't on the CV, unless they put it on this one."""

    key: str
    name: str


@dataclass(frozen=True)
class Cv:
    headline: CvText
    summary: CvText
    skills: tuple[str, ...]
    skills_change: str | None
    sections: tuple[CvSection, ...]
    # The code and the level of each language.
    speaks: tuple[tuple[str, str], ...]
    own_sections: tuple[CvOwnSection, ...] = ()
    # Only for the page where people look at the changes.
    not_on_it: tuple[NotOnIt, ...] = ()
    # The skills on it that the job asks for, with what matters most first.
    asked: tuple[str, ...] = ()
    # What the person wrote it in, and what our own words on it are in: the headings, the dates
    # and the names of languages.
    written: PaperLanguage = "en"
    language: PaperLanguage = "en"
    # What stands above its parts: our words, or what someone calls them instead.
    headings: Mapping[Headed, str] = field(default_factory=lambda: WORDINGS["en"].headings)

    @property
    def words(self) -> Wording:
        return WORDINGS[self.language]

    @property
    def languages(self) -> tuple[str, ...]:
        """ "English (C1)" """
        return tuple(self.words.language(code, level) for code, level in self.speaks)

    @property
    def skills_heading(self) -> str:
        return self.headings["skills"]

    @property
    def languages_heading(self) -> str:
        return self.headings["languages"]

    @property
    def pages(self) -> float:
        """About how many pages it takes, to half a page."""
        lines = 4.0 + _lines_of(self.headline.text) + _lines_of(self.summary.text)
        if self.skills:
            lines += 2 + _lines_of(", ".join(self.skills))
        if self.languages:
            lines += 3
        for section in self.sections:
            lines += 2
            for entry in section.entries:
                lines += 1.3 + bool(entry.place and entry.lines)
                lines += sum(_lines_of(line.text) for line in entry.lines)
        for own in self.own_sections:
            lines += 2 + sum(map(_lines_of, own.lines))
        return max(math.ceil(lines / LINES_A_PAGE * 2) / 2, 1)

    @property
    def changes(self) -> list[str]:
        """The changes that have a place on it, from the top to the bottom."""
        found = [self.headline.change, self.summary.change, self.skills_change]
        for section in self.sections:
            found.append(section.order)
            for entry in section.entries:
                found += [entry.put_on, entry.left_out, entry.order]
                found += [line.change for line in entry.lines]
        found += [change for own in self.own_sections for change in (own.put_on, own.left_out)]
        return list(dict.fromkeys(change for change in found if change))


def compose(
    profile: Profile,
    parts: ProfileParts,
    changes: Iterable[Change] = (),
    *,
    marked: bool = False,
    today: date | None = None,
    language: PaperLanguage | None = None,
    called: Called | None = None,
) -> Cv:
    """The CV with every change that was accepted. `marked` is for the page where people look
    at the changes: it has those that are still open as well, and says where each one is.

    Its headings are in the language of the rest, or in the one that someone chose. `called` has
    what they'd rather call a part of it."""
    placed = _Changes(changes, marked=marked)
    sections = [
        _section(kind, [item for item in parts.items if item.kind == kind], placed)
        for kind in kinds_in_order(parts, today or date.today())
    ]
    skills = placed.of("skills")
    written = language_written(profile, parts)
    cv = Cv(
        headline=placed.text("headline", profile.headline),
        summary=placed.text("summary", profile.summary),
        skills=_skills([skill.name for skill in parts.skills], skills),
        skills_change=placed.mark(skills),
        sections=tuple(section for section in sections if section.entries),
        speaks=tuple((spoken.code, spoken.level) for spoken in parts.languages),
        own_sections=_own_sections(profile.own_sections or (), placed),
        not_on_it=tuple(_not_on_it(profile, parts, placed)) if marked else (),
        written=written,
    )
    return in_language(cv, language or written, called)


def written_on(profile: Profile, parts: ProfileParts) -> str:
    """What someone wrote about themselves, without the names of employers and places."""
    texts = [profile.headline, profile.summary]
    for item in parts.items:
        texts += [item.title, *item.highlights]
    return "\n".join(filter(None, texts))


def language_written(profile: Profile, parts: ProfileParts) -> PaperLanguage:
    return language_of(written_on(profile, parts))


def in_language(cv: Cv, language: PaperLanguage, called: Called | None = None) -> Cv:
    """The same CV with our own words in that language. What the person wrote stays."""
    words = WORDINGS[language]
    headings = {**words.headings, **(called or {}).get(language, {})}
    return replace(
        cv,
        language=language,
        headings=headings,
        sections=tuple(
            replace(
                section,
                heading=headings[section.kind],
                entries=tuple(
                    replace(entry, when=words.dates(*entry.dates)) for entry in section.entries
                ),
            )
            for section in cv.sections
        ),
        own_sections=tuple(
            replace(own, heading=words.own_heading(own.typed)) for own in cv.own_sections
        ),
    )


class _Changes:
    """The changes by their place."""

    def __init__(self, changes: Iterable[Change], *, marked: bool) -> None:
        self.marked = marked
        self._used: Collection[str] = {"accepted", "open"} if marked else {"accepted"}
        self._at = {place_of(change): change for change in changes}

    def of(self, kind: ChangeKind, where: str | None = None) -> Change | None:
        """The change that has its place there, unless they said no to it."""
        change = self._at.get((kind, where))
        return change if change and (self.marked or change.state in self._used) else None

    def mark(self, change: Change | None) -> str | None:
        return change.id if change and self.marked else None

    def is_used(self, change: Change | None) -> bool:
        return change is not None and change.state in self._used

    def takes(self, key: str, *, on_cv: bool) -> bool:
        """Whether this CV has an entry. `on_cv` says it for the others. The page with the changes
        shows what they left out of this one, too."""
        if on_cv:
            return self.marked or not self.is_used(self.of("left_out", key))
        return self.is_used(self.of("put_on", key))

    def text(self, kind: ChangeKind, now: str | None) -> CvText:
        now = (now or "").strip()
        change = self.of(kind, now if kind == "line" else None)
        used = change if self.is_used(change) else None
        return CvText(used.text if used else now, self.mark(change))


def kinds_in_order(parts: ProfileParts, today: date) -> Sequence[ItemKind]:
    kinds = list(KINDS)
    months = [months_of(item, today) for item in parts.items if item.kind == "experience"]
    worked = len({month for start, end in months for month in range(start, end)})
    studying = any(
        item.is_current or (item.end_date or "") >= f"{today:%Y-%m}"
        for item in parts.items
        if item.kind == "education"
    )
    if studying and worked < MONTHS_BEFORE_STUDIES:
        kinds.remove("education")
        kinds.insert(0, "education")
    return kinds


def _section(kind: ItemKind, items: Sequence[ProfileItem], changes: _Changes) -> CvSection:
    order = changes.of("projects") if kind == "project" else None
    items = [item for item in items if changes.takes(key_of(item), on_cv=is_on_cv(item))]
    entries = [_entry(item, changes) for item in items]
    if order and changes.is_used(order):
        entries.sort(key=lambda entry: _place_in(order.after, entry.title))
    return CvSection(kind, "", tuple(entries), changes.mark(order))


def _entry(item: ProfileItem, changes: _Changes) -> CvEntry:
    key, on_cv = key_of(item), is_on_cv(item)
    texts = list(item.highlights)
    left_out = changes.of("left_out", key) if on_cv else None
    # Then nobody needs to decide about its lines any more.
    is_gone = left_out is not None and left_out.state == "accepted"
    order = None if is_gone else changes.of("points", key)
    if order and changes.is_used(order):
        texts.sort(key=lambda text: _place_in(order.after, text))
    lines = [CvText(text) if is_gone else changes.text("line", text) for text in texts]
    return CvEntry(
        key=key,
        title=item.title,
        organization=item.organization or "",
        location=item.location or "",
        when="",
        dates=(item.start_date, item.end_date, bool(item.is_current)),
        url=item.url,
        lines=tuple(line for line in lines if line.text or changes.marked),
        order=changes.mark(order),
        left_out=changes.mark(left_out),
        put_on=None if on_cv else changes.mark(changes.of("put_on", key)),
    )


def is_on_cv(item: ProfileItem) -> bool:
    """One that was never saved doesn't say."""
    return item.on_cv is not False


def _own_sections(
    stored: Iterable[Mapping[str, Any]], changes: _Changes
) -> tuple[CvOwnSection, ...]:
    found: list[CvOwnSection] = []
    for each in stored:
        typed, lines, on_cv = each["heading"], tuple(each["lines"]), each.get("on_cv", True)
        key = key_of_own(typed)
        if not changes.takes(key, on_cv=on_cv):
            continue
        mark = changes.mark(changes.of("left_out" if on_cv else "put_on", key))
        left_out, put_on = (mark, None) if on_cv else (None, mark)
        found.append(CvOwnSection(key, typed, typed, lines, left_out, put_on))
    return tuple(found)


def _not_on_it(profile: Profile, parts: ProfileParts, changes: _Changes) -> Iterable[NotOnIt]:
    """In the order they have on the profile."""
    every = [(key_of(item), item.title, is_on_cv(item)) for item in parts.items]
    every += [
        (key_of_own(own["heading"]), own["heading"], own.get("on_cv", True))
        for own in profile.own_sections or ()
    ]
    for key, name, on_cv in every:
        if not changes.takes(key, on_cv=on_cv):
            yield NotOnIt(key, name)


def _skills(now: Sequence[str], change: Change | None) -> tuple[str, ...]:
    """In the new order, with the new ones. Those that came to the profile later go last."""
    if change is None or change.state == "skipped":
        return tuple(now)
    new = set(change.after) - set(change.before)
    first = [name for name in change.after if name in new or name in now]
    return tuple(dict.fromkeys([*first, *now]))


def _place_in(order: Sequence[str], text: str) -> int:
    return order.index(text) if text in order else len(order)


def _lines_of(text: str) -> int:
    return math.ceil(len(text) / CHARS_A_LINE)


def without(cv: Cv, *keys: str) -> Cv:
    """The same CV without some entries or sections of their own."""
    sections = [
        replace(section, entries=tuple(each for each in section.entries if each.key not in keys))
        for section in cv.sections
    ]
    return replace(
        cv,
        sections=tuple(section for section in sections if section.entries),
        own_sections=tuple(own for own in cv.own_sections if own.key not in keys),
    )
