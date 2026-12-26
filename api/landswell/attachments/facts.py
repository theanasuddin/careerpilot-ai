"""What a document can add to someone's profile: a date, a job that's missing, a skill, a level.

Each one is an offer. They're worked out anew from the document and the profile as both are now, so
an offer goes once the profile says the same, and nothing counts before its owner says yes.
"""

import re
import uuid
from calendar import month_name
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from typing import Any, Literal, get_args

from sqlalchemy.ext.asyncio import AsyncSession

from landswell.attachments.dates import Period, dates_in, period_in
from landswell.attachments.kinds import WORDS, AttachmentKind, joined
from landswell.attachments.levels import level_shown
from landswell.attachments.recognise import degree_of, item_named, language_tested, title_in
from landswell.cv.wording import PaperLanguage
from landswell.db.models import Attachment, ProfileItem, ProfileLanguage
from landswell.letters.text import sentences_of
from landswell.matching.person import skills_of
from landswell.profile.shapes import (
    MAX_HIGHLIGHTS,
    MAX_ITEMS,
    MAX_SKILLS,
    MAX_STORIES,
    ItemKind,
    LanguageLevel,
    ProfileItemIn,
    SpokenLanguage,
    Story,
)
from landswell.profile.store import (
    ProfileParts,
    replace_items,
    replace_languages,
    replace_skills,
    replace_stories,
)
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.reading.skills import find_skills, well_written
from landswell.sources.text import fold

FactKind = Literal["item", "dates", "title", "details", "point", "story", "skill", "language"]

MOST_SKILLS = 8
# In a long report, a tool that's named once may be someone else's.
_LONG_TEXT = 6_000
# The first page of a thesis has about so many letters.
_COVER = 1_500
_LEVELS: tuple[LanguageLevel, ...] = ("a1", "a2", "b1", "b2", "c1", "c2", "native")


@dataclass(frozen=True)
class Fact:
    # The same for as long as the document says the same.
    key: str
    kind: FactKind
    # "It says August 2024 to May 2026."
    says: str
    # "Your profile says since August 2024."
    now: str | None
    # The words on the button
    yes: str
    # The line of the document that it comes from
    line: str | None = None
    # What a yes does: values for one of their entries, or for a new one of this kind.
    entry: int | None = None
    new: ItemKind | None = None
    values: Mapping[str, Any] = field(default_factory=dict)
    point: str | None = None
    story: Story | None = None
    skill: str | None = None
    language: SpokenLanguage | None = None


def facts_in(
    paper: Attachment,
    parts: ProfileParts,
    today: date,
    *,
    person: str,
    written: PaperLanguage,
    stories: Sequence[Mapping[str, Any]] = (),
) -> list[Fact]:
    """`written` is the language of the profile, and `stories` are what's under "More about you"
    there. The most useful first."""
    offers = _Offers(paper, parts, today, person, written, stories)
    return [fact for fact in offers.all() if fact.key not in paper.declined]


class _Offers:
    def __init__(
        self,
        paper: Attachment,
        parts: ProfileParts,
        today: date,
        person: str,
        written: PaperLanguage,
        stories: Sequence[Mapping[str, Any]],
    ) -> None:
        self.paper, self.parts, self.today, self.person = paper, parts, today, person
        self.written: PaperLanguage = written
        self.stories = stories
        self.kind: AttachmentKind = paper.kind  # type: ignore[assignment]
        self.text = paper.plain_text
        self.same_language = paper.language == written
        about = "\n".join(filter(None, (paper.title, paper.issuer)))
        self.item = item_named(self.kind, about, parts.items) or item_named(
            self.kind, self.text, parts.items
        )

    def all(self) -> Iterator[Fact]:
        match self.kind:
            case "work_certificate":
                yield from self._job()
            case "reference":
                yield from self._quote()
            case "diploma" | "transcript":
                yield from self._degree()
            case "certificate":
                yield from self._certificate()
            case "language":
                yield from self._level()
            case "work_sample":
                yield from self._work()
            case "other":
                return
        if self.kind != "language":
            yield from self._skills()

    # Jobs

    def _job(self) -> Iterator[Fact]:
        period = period_in(self.text)
        if self.item is None:
            yield from self._missing("experience", "job", _dates_of(period, self.today))
            return
        yield from self._dates(self.item, period)
        called = title_in(self.kind, self.text, self.person)
        if called and self.same_language and not _much_the_same(called, self.item.title):
            yield Fact(
                f"title:{fold(called)}", "title",
                says=f"It calls the job {called}.",
                now=f"Your profile says {self.item.title}.",
                yes="Use this title",
                line=self._line_with(called),
                entry=self.item.id, values={"title": called},
            )  # fmt: skip
        yield from self._quote()

    def _dates(self, item: ProfileItem, period: Period | None) -> Iterator[Fact]:
        values = _dates_of(period, self.today)
        if not values:
            return
        first, last = values["start_date"], values.get("end_date")
        same_start = first == item.start_date
        # A certificate from the middle of a job says nothing about its end.
        same_end = last is None or (not item.is_current and last == item.end_date)
        if same_start and same_end:
            return
        yield Fact(
            f"dates:{first}:{last or ''}", "dates",
            says=f"It says {_span(first, last)}.",
            now=f"Your profile says {_span_of(item)}.",
            yes="Use these dates",
            line=self._line_with(period.first if period else ""),
            entry=item.id, values=values,
        )  # fmt: skip

    def _quote(self) -> Iterator[Fact]:
        """What a manager wrote about them. It's no line for a CV, but forms and interviews ask
        what others would say."""
        if not self.same_language or len(self.stories) >= MAX_STORIES:
            return
        said = _best_words(self.text, self.person)
        if said is None or any(fold(said) in fold(story["text"]) for story in self.stories):
            return
        where = ", ".join(filter(None, [WORDS[self.kind][self.written], self.paper.issuer]))
        yield Fact(
            f"quote:{fold(said)[:60]}", "story",
            says=f"They wrote: \u201c{said}\u201d",
            now="It helps when a form or an interview asks what others say about you. It doesn't "
            "go on your CV.",
            yes="Keep it under More about you",
            story=Story(topic="feedback", text=f'{where}: "{said}"'),
        )  # fmt: skip

    # Studies

    def _degree(self) -> Iterator[Fact]:
        done = (self.paper.issued_on or "")[:7] or None
        if self.item is None:
            if self.kind == "diploma":
                yield from self._missing("education", "degree", {"end_date": done} if done else {})
            return
        ended = self.item.end_date
        if self.kind == "diploma" and done and (not ended or ended[:4] != done[:4]):
            still = "that you're still studying" if self.item.is_current else None
            yield Fact(
                f"dates::{done}", "dates",
                says=f"It's from {_month(done)}.",
                now=f"Your profile says {still or _span_of(self.item)}.",
                yes="Use this date",
                line=self._line_with(self.paper.issued_on or ""),
                entry=self.item.id, values={"end_date": done, "is_current": False},
            )  # fmt: skip
        yield from self._how_well(self.item)

    def _how_well(self, item: ProfileItem) -> Iterator[Fact]:
        if not _has_room(item):
            return
        theirs = fold("\n".join([item.title, *item.highlights]))
        if (honours := _HONOURS.search(self.text)) and fold(honours[1]) not in theirs:
            yield Fact(
                f"honours:{fold(honours[1])}", "point",
                says=f"You graduated {honours[1].lower()}.", now="Your profile doesn't say so.",
                yes="Add it", line=self._line_at(honours.start()),
                entry=item.id, point=f"Graduated {honours[1].lower()}",
            )  # fmt: skip
        grade = _good_grade(self.text)
        if grade and not re.search(r"\b(?:grade|gpa|average|keskiarvo)\b", theirs):
            says, at = grade
            yield Fact(
                f"grade:{fold(says)}", "point",
                says=f"{says}.", now="That's a good one, and your profile doesn't have it.",
                yes="Add it", line=self._line_at(at),
                entry=item.id, point=says,
            )  # fmt: skip

    # Courses, exams, languages and work

    def _certificate(self) -> Iterator[Fact]:
        known = {
            "organization": self.paper.issuer,
            "end_date": (self.paper.issued_on or "")[:7] or None,
            "url": self.paper.link,
        }
        if self.item is None:
            yield from self._missing("certificate", "certificate", known)
            return
        item = self.item
        missing = {
            name: value for name, value in known.items() if value and not getattr(item, name)
        }
        words = {
            "organization": f"it's from {known['organization']}",
            "end_date": f"the date is {_month(known['end_date'] or '')}",
            "url": "there's a link to check it",
        }
        if missing:
            says = joined([words[name] for name in missing])
            yield Fact(
                f"details:{':'.join(missing)}", "details",
                says=f"{says[0].upper()}{says[1:]}.",
                now=f"Your profile has {item.title} without that.",
                yes="Add it" if len(missing) == 1 else "Add them",
                entry=item.id, values=missing,
            )  # fmt: skip

    def _level(self) -> Iterator[Fact]:
        about = "\n".join(filter(None, (self.paper.title, self.text)))
        code, shown = language_tested(about), level_shown(about)
        if code is None or shown is None:
            return
        name, level = LANGUAGE_NAMES[code], shown.level.upper()
        own: ProfileLanguage | None = next(
            (spoken for spoken in self.parts.languages if spoken.code == code), None
        )
        # Someone can have learned more since.
        if own and _LEVELS.index(own.level) >= _LEVELS.index(shown.level):  # type: ignore[arg-type]
            return
        yield Fact(
            f"level:{code}:{shown.level}", "language",
            says=f"It shows {name} at {level}.",
            now=f"Your profile says {own.level.upper()}."
            if own
            else f"{name} isn't on your profile.",
            yes=f"Change it to {level}" if own else f"Add {name}, {level}",
            line=self._line_at(max(0, shown.at - len(self.paper.title or "") - 1)),
            language=SpokenLanguage(code=code, level=shown.level),
        )  # fmt: skip

    def _work(self) -> Iterator[Fact]:
        title = self.paper.title
        points = [fold(point) for item in self.parts.items for point in item.highlights]
        if not title or self.item or any(fold(title) in point for point in points):
            return
        if not re.search(r"\b(?:thesis|opinnäytetyö|diplomityö|examensarbete)\b", self.text, re.I):
            yield from self._missing("project", "piece of work", {})
            return
        degree = degree_of(self.text[:_COVER], self.parts.items)
        if degree and _has_room(degree) and "thesis" not in fold("\n".join(degree.highlights)):
            yield Fact(
                f"thesis:{fold(title)[:60]}", "point",
                says=f"Your thesis is called {title}.", now="Your profile doesn't name it.",
                yes=f"Add it to {degree.title}", entry=degree.id, point=f"Thesis: {title}",
            )  # fmt: skip

    def _skills(self) -> Iterator[Fact]:
        if len(self.parts.skills) >= MAX_SKILLS:
            return
        known = skills_of(self.parts)
        text = "\n".join(filter(None, (self.paper.title, self.text)))
        named: dict[str, tuple[str, int, int]] = {}
        for found in find_skills(text, self.paper.language):
            # "Software design" can stay what it's called there. In Finnish it's our word for it.
            own = text[found.start : found.end] if self.same_language else found.skill.name
            name, times, start = named.get(found.skill.slug, (own, 0, found.start))
            named[found.skill.slug] = (name, times + 1, start)
        least = 2 if len(self.text) > _LONG_TEXT else 1
        new = [
            (slug, name, start)
            for slug, (name, times, start) in named.items()
            if slug not in known and times >= least
        ]
        ahead = len(text) - len(self.text)
        for slug, name, start in new[:MOST_SKILLS]:
            yield Fact(
                f"skill:{slug}", "skill",
                says=well_written(name), now=None, yes=f"Add {well_written(name)}",
                line=self._line_at(start - ahead) if start >= ahead else None,
                skill=well_written(name),
            )  # fmt: skip

    # What's needed in several places

    def _missing(self, kind: ItemKind, word: str, values: Mapping[str, Any]) -> Iterator[Fact]:
        paper = self.paper
        if not paper.title or sum(item.kind == kind for item in self.parts.items) >= MAX_ITEMS:
            return
        # Once they've said what it is, the words are theirs.
        foreign = None
        if paper.language and not self.same_language and not paper.checked_at:
            foreign = (
                f"Its title is in {LANGUAGE_NAMES[paper.language]}. "  # type: ignore[index]
                "Change it above first, if you'd rather have it in the language of your CV."
            )
        known = {"title": paper.title, "organization": paper.issuer, **values}
        when = _span(values.get("start_date"), values.get("end_date"))
        what = ", ".join(filter(None, (known["title"], known["organization"], when)))
        yield Fact(
            "item", "item",
            says=f"This {word} isn't on your profile.",
            now=foreign,
            yes="Add it", line=what,
            new=kind, values={name: value for name, value in known.items() if value},
        )  # fmt: skip

    def _line_at(self, position: int) -> str | None:
        start = self.text.rfind("\n", 0, position) + 1
        end = self.text.find("\n", position)
        return self.text[start : end if end >= 0 else None].strip() or None

    def _line_with(self, what: str) -> str | None:
        """The line that has these words, or this date in whatever way it's written."""
        dated = next((each.start for each in dates_in(self.text) if each.iso == what), None)
        at = dated if dated is not None else self.text.find(what)
        return self._line_at(at) if what and at >= 0 else None


def _has_room(item: ProfileItem) -> bool:
    return len(item.highlights) < MAX_HIGHLIGHTS


def _words(title: str) -> frozenset[str]:
    return frozenset(fold(title).split())


# Dates


def _much_the_same(one: str, other: str) -> bool:
    """Whether two titles have the same words, but for a letter that's cut off or was misread."""
    more, fewer = sorted(_words(one) - _words(other)), sorted(_words(other) - _words(one))
    return len(more) == len(fewer) and all(
        SequenceMatcher(None, *pair, autojunk=False).ratio() > 0.87
        for pair in zip(more, fewer, strict=True)
    )


def _dates_of(period: Period | None, today: date) -> dict[str, Any]:
    if period is None:
        return {}
    first, last = period.first[:7], period.last[:7] if period.last else None
    # A fixed-term job can end later than today.
    if last is None or last > today.isoformat()[:7]:
        return {"start_date": first}
    return {"start_date": first, "end_date": last, "is_current": False}


def _month(value: str) -> str:
    """ "2024-06" is June 2024."""
    year, _, month = value.partition("-")
    return f"{month_name[int(month[:2])]} {year}" if month else year


def _span(first: str | None, last: str | None) -> str:
    if first and last:
        return f"{_month(first)} to {_month(last)}" if first != last else _month(first)
    return f"since {_month(first)}" if first else _month(last or "")


def _span_of(item: ProfileItem) -> str:
    if item.is_current:
        return f"since {_month(item.start_date)}" if item.start_date else "that you're still there"
    if item.start_date and not item.end_date:
        return f"from {_month(item.start_date)}, without an end"
    return _span(item.start_date, item.end_date) or "nothing about when"


# How well it went

_HONOURS = re.compile(
    r"\b(with (?:high |highest |great )?(?:distinction|honou?rs)|(?:summa |magna )?cum laude)\b",
    re.IGNORECASE,
)
_GRADE = re.compile(
    r"\b(?P<what>c?gpa|grade point average|(?:weighted |overall )?average(?: grade| of grades)?|"
    r"(?:painotettu )?keskiarvo|gesamtnote|abschlussnote)\b[^\d\n]{0,25}(?P<got>\d[.,]\d{1,2})"
    r"(?:[^\d\n]{1,25}(?P<of>[45](?:[.,]0{1,2})?)(?![\d.,]*\d))?",
    re.IGNORECASE,
)
# From this share of the best grade on, it's worth a line. The others are left alone.
_GOOD = 0.8


def _good_grade(text: str) -> tuple[str, int] | None:
    if (grade := _GRADE.search(text)) is None:
        return None
    got, what = float(grade["got"].replace(",", ".")), grade["what"].lower()
    if "note" in what:
        # In Germany the best is 1.0.
        good = f"Final grade {got:.1f} on the German scale" if 1.0 <= got < 2.0 else None
    else:
        finnish = "keskiarvo" in what or re.search(r"\b(?:ects|opintopiste)", text, re.IGNORECASE)
        most = int(grade["of"][0]) if grade["of"] else 5 if finnish else None
        shown = grade["got"].replace(",", ".")
        good = f"Average grade {shown} out of {most}" if most and _GOOD <= got / most <= 1 else None
    return (good, grade.start()) if good else None


# What others wrote

_PRAISE: tuple[tuple[re.Pattern[str], int], ...] = tuple(
    (re.compile(words, re.IGNORECASE), worth)
    for words, worth in (
        (r"\bone of the (?:best|most|strongest)\b|\bamong the (?:best|strongest)\b", 3),
        (r"\b(?:outstanding|exceptional|excellent|remarkable|impress\w+|brilliant)\b", 2),
        (
            r"\b(?:reliabl\w+|rel(?:y|ied) on|trust\w*|depend on|responsib\w+|initiative|owner\w*)",
            2,
        ),
        (r"\b(?:learns?|learned|picked up) (?:fast|quickly)|\bquick(?:ly)? (?:learn|to learn)", 2),
        (r"\b(?:clear(?:ly)?|careful\w*|thorough\w*|independent\w*|curious|patient|calm)\b", 1),
        (r"\b(?:the person|the one|whom?) (?:we|everyone|people|the team|others)\b", 3),
        (r"\b(?:solv|improv|help|explain|finish)\w+", 1),
        (r"\b(?:recommend|pleasure|asset)\w*", 1),
        (r"\d", 1),
    )
)
# They stand in every such letter.
_SAID_OF_EVERYONE = re.compile(
    r"\b(?:hesitate|wish(?:es)?|good luck|future endeavou?rs|to certify|contact me|whom it may|"
    r"every success|all the best|sincere and hardworking|(?:she|he|they) (?:was|were) employed)\b",
    re.IGNORECASE,
)
_ABOUT_THEM = re.compile(r"\b(?:she|he|they|her|his|their|them|him)\b", re.IGNORECASE)
_ENOUGH = 3


def _best_words(text: str, person: str) -> str | None:
    first_name = (person.split() or [""])[0]
    best: tuple[int, str] | None = None
    for block in re.split(r"\n\s*\n", text):
        for sentence in sentences_of(" ".join(block.split())):
            about_them = _ABOUT_THEM.search(sentence) or (first_name and first_name in sentence)
            if not 30 <= len(sentence) <= 220 or not about_them:
                continue
            if _SAID_OF_EVERYONE.search(sentence) or "[" in sentence or sentence[-1] not in ".!":
                continue
            worth = sum(points for words, points in _PRAISE if words.search(sentence))
            if worth >= _ENOUGH and (best is None or worth > best[0]):
                best = worth, sentence
    return best[1] if best else None


# Saying yes


async def accept(
    session: AsyncSession,
    user_id: uuid.UUID,
    parts: ProfileParts,
    facts: Collection[Fact],
    stories: Sequence[Mapping[str, Any]] = (),
) -> None:
    """Put these on the profile. The caller commits."""
    if told := [fact.story for fact in facts if fact.story]:
        own = [Story.model_validate(story) for story in stories]
        await replace_stories(session, user_id, [*own, *told])
    for kind in get_args(ItemKind):
        changed = False
        entries: list[ProfileItemIn] = []
        for item in parts.items:
            if item.kind != kind:
                continue
            theirs = ProfileItemIn.model_validate(item, from_attributes=True)
            for fact in facts:
                if fact.entry == item.id:
                    theirs, changed = _with(theirs, fact), True
            entries.append(theirs)
        for fact in facts:
            if fact.new == kind:
                _put_in_order(entries, ProfileItemIn.model_validate(dict(fact.values)))
                changed = True
        if changed:
            await replace_items(session, user_id, kind, entries)
    if names := [fact.skill for fact in facts if fact.skill]:
        own = [skill.name for skill in parts.skills]
        await replace_skills(session, user_id, [*own, *names])
    if spoken := [fact.language for fact in facts if fact.language]:
        own = [
            SpokenLanguage.model_validate(each, from_attributes=True) for each in parts.languages
        ]
        levels = {each.code: each for each in [*own, *spoken]}
        await replace_languages(session, user_id, levels.values())


def _with(entry: ProfileItemIn, fact: Fact) -> ProfileItemIn:
    values = entry.model_dump() | dict(fact.values)
    if fact.point:
        values["highlights"] = [*values["highlights"], fact.point]
    return ProfileItemIn.model_validate(values)


def _put_in_order(entries: list[ProfileItemIn], new: ProfileItemIn) -> None:
    """In front of the first one that's older. Without a date it goes to the end."""

    def when(entry: ProfileItemIn) -> str:
        return "9999" if entry.is_current else entry.end_date or entry.start_date or ""

    older = (number for number, entry in enumerate(entries) if when(entry) < when(new))
    entries.insert(next(older, len(entries)), new)
