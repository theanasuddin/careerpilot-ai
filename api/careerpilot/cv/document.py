"""Someone's profile as a CV, with the changes for one job in their places.

The page with the changes, the print page and the Word file all begin here, so they can't
differ in what they say.
"""

import math
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date

from careerpilot.cv.changes import Change, ChangeKind, key_of, place_of
from careerpilot.db.models import Profile, ProfileItem
from careerpilot.matching.evidence import level_name
from careerpilot.matching.person import months_of
from careerpilot.profile.shapes import ItemKind
from careerpilot.profile.store import ProfileParts
from careerpilot.reading.language_names import LANGUAGE_NAMES

HEADINGS: dict[ItemKind, str] = {
    "experience": "Work experience",
    "project": "Projects",
    "education": "Education",
    "certificate": "Certificates",
    "publication": "Publications",
    "volunteering": "Volunteering",
}
# Students begin with their studies until they've worked for this long.
MONTHS_BEFORE_STUDIES = 24
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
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
    # The changes to the order of its lines, and whether it's on this CV at all.
    order: str | None = None
    left_out: str | None = None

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
class Cv:
    headline: CvText
    summary: CvText
    skills: tuple[str, ...]
    skills_change: str | None
    sections: tuple[CvSection, ...]
    # "English (C1)"
    languages: tuple[str, ...]
    # The skills on it that the job asks for, with what matters most first.
    asked: tuple[str, ...] = ()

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
        return max(math.ceil(lines / LINES_A_PAGE * 2) / 2, 1)

    @property
    def changes(self) -> list[str]:
        """The changes that have a place on it, from the top to the bottom."""
        found = [self.headline.change, self.summary.change, self.skills_change]
        for section in self.sections:
            found.append(section.order)
            for entry in section.entries:
                found += [entry.left_out, entry.order, *(line.change for line in entry.lines)]
        return list(dict.fromkeys(change for change in found if change))


def compose(
    profile: Profile,
    parts: ProfileParts,
    changes: Iterable[Change] = (),
    *,
    marked: bool = False,
    today: date | None = None,
) -> Cv:
    """The CV with every change that was accepted. `marked` is for the page where people look
    at the changes: it has those that are still open as well, and says where each one is."""
    placed = _Changes(changes, marked=marked)
    sections = [
        _section(kind, [item for item in parts.items if item.kind == kind], placed)
        for kind in kinds_in_order(parts, today or date.today())
    ]
    skills = placed.of("skills")
    return Cv(
        headline=placed.text("headline", profile.headline),
        summary=placed.text("summary", profile.summary),
        skills=_skills([skill.name for skill in parts.skills], skills),
        skills_change=placed.mark(skills),
        sections=tuple(section for section in sections if section.entries),
        languages=tuple(
            f"{LANGUAGE_NAMES.get(language.code, language.code)} ({level_name(language.level)})"  # type: ignore[call-overload]
            for language in parts.languages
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

    def text(self, kind: ChangeKind, now: str | None) -> CvText:
        now = (now or "").strip()
        change = self.of(kind, now if kind == "line" else None)
        used = change if self.is_used(change) else None
        return CvText(used.text if used else now, self.mark(change))


def kinds_in_order(parts: ProfileParts, today: date) -> Sequence[ItemKind]:
    kinds: list[ItemKind] = list(HEADINGS)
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
    entries = [_entry(item, changes) for item in items]
    if order and changes.is_used(order):
        entries.sort(key=lambda entry: _place_in(order.after, entry.title))
    if not changes.marked:
        entries = [entry for entry in entries if entry.left_out is None]
    return CvSection(kind, HEADINGS[kind], tuple(entries), changes.mark(order))


def _entry(item: ProfileItem, changes: _Changes) -> CvEntry:
    key = key_of(item)
    texts = list(item.highlights)
    order, left_out = changes.of("points", key), changes.of("left_out", key)
    if order and changes.is_used(order):
        texts.sort(key=lambda text: _place_in(order.after, text))
    lines = [changes.text("line", text) for text in texts]
    return CvEntry(
        key=key,
        title=item.title,
        organization=item.organization or "",
        location=item.location or "",
        when=when_of(item),
        url=item.url,
        lines=tuple(line for line in lines if line.text or changes.marked),
        order=changes.mark(order),
        left_out=left_out.id if left_out else None,
    )


def _skills(now: Sequence[str], change: Change | None) -> tuple[str, ...]:
    """In the new order, with the new ones. Those that came to the profile later go last."""
    if change is None or change.state == "skipped":
        return tuple(now)
    new = set(change.after) - set(change.before)
    first = [name for name in change.after if name in new or name in now]
    return tuple(dict.fromkeys([*first, *now]))


def _place_in(order: Sequence[str], text: str) -> int:
    return order.index(text) if text in order else len(order)


def when_of(item: ProfileItem) -> str:
    """ "Jan 2022 - Present", the way CVs and the systems that read them write it."""
    start, end = _month(item.start_date), _month(item.end_date)
    if item.is_current:
        return f"{start} \u2013 Present" if start else "Present"
    return f"{start} \u2013 {end}" if start and end and start != end else end or start


def _month(value: str | None) -> str:
    year, _, month = (value or "").partition("-")
    return f"{MONTHS[int(month) - 1]} {year}" if month else year


def _lines_of(text: str) -> int:
    return math.ceil(len(text) / CHARS_A_LINE)


def without(cv: Cv, key: str) -> Cv:
    """The same CV without one entry."""
    sections = [
        replace(section, entries=tuple(entry for entry in section.entries if entry.key != key))
        for section in cv.sections
    ]
    return replace(cv, sections=tuple(section for section in sections if section.entries))
