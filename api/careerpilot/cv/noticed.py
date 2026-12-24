"""What people would miss in someone's CV, or stumble over.

Only rules look at it, so it costs nothing, takes no time and says the same twice. What they
look for is in the CV guides of Aalto University, the University of Turku and TEK, the union of
engineers in Finland. Decision 11 has the sources. Every finding is advice: the person can say
that it's fine the way it is.
"""

import itertools
import re
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date

from careerpilot.cv.changes import key_of
from careerpilot.cv.document import MONTHS
from careerpilot.db.models import Profile, ProfileItem
from careerpilot.letters.style import worn_out
from careerpilot.letters.text import words_in
from careerpilot.profile.shapes import ItemKind
from careerpilot.profile.store import ProfileParts
from careerpilot.reading.numbers import numbers_in
from careerpilot.reading.skills import find_skills
from careerpilot.sources.locations import place
from careerpilot.typeset.design import Design

# Someone's work from before that needs no more than its name.
RECENT = 10 * 12
LONG_SUMMARY, LONG_POINT = 90, 45
MANY_POINTS, MANY_SKILLS = 8, 40
# With fewer points than this, nobody misses a number or tires of a verb.
SOME_POINTS = 4
# In months. A few months between two jobs are nothing to explain.
A_GAP = 12
# So many of a kind get a sentence each. More than that share one.
ONE_BY_ONE = 2


@dataclass(frozen=True)
class Notice:
    # The same for as long as it's about the same thing, so that someone can leave it at that.
    key: str
    what: str
    why: str
    # Where to see to it: "about-phone", "languages-fi" and "experience-2-points" are places on
    # the profile page, and "design" is the page for that. And what the button there says.
    where: str
    do: str


@dataclass(frozen=True)
class _Entry:
    item: ProfileItem
    # Its place among those of its kind on the profile page.
    place: int

    @property
    def key(self) -> str:
        return key_of(self.item)

    @property
    def points(self) -> list[str]:
        return self.item.highlights

    @property
    def name(self) -> str:
        """ "Data engineer at Kuura" """
        where = self.item.organization if self.item.kind != "project" else None
        return f"{self.item.title} at {where}" if where else self.item.title

    def at(self, field: str) -> str:
        return f"{self.item.kind}-{self.place}-{field}"


def notices(profile: Profile, parts: ProfileParts, design: Design, today: date) -> list[Notice]:
    """What to look at, with what matters most first."""
    jobs = _entries(parts, "experience")
    studies = _entries(parts, "education")
    projects = _entries(parts, "project")
    found = [
        *_first_things(profile),
        *_nothing_under(jobs, today),
        *_skills_and_languages(profile, parts),
        *_without_dates([*jobs, *studies]),
        *_weak_points([*jobs, *projects]),
        *_summary(profile.summary or ""),
        *_gaps(parts.items, today),
        *_out_of_order(jobs, "jobs"),
        *_out_of_order(studies, "studies"),
        *_too_much([*jobs, *projects], parts, design),
        *_unexplained(projects),
        *_only_years(jobs, today),
        *_more_about_them(profile),
    ]
    return list({notice.key: notice for notice in found}.values())


def _entries(parts: ProfileParts, kind: ItemKind) -> list[_Entry]:
    items = [item for item in parts.items if item.kind == kind]
    return [_Entry(item, place) for place, item in enumerate(items)]


# The top of it


def _first_things(profile: Profile) -> Iterator[Notice]:
    if not profile.full_name:
        yield Notice(
            "name", "Your name isn't on it.", "It goes at the top, larger than all the rest.",
            "about-full_name", "Add it",
        )  # fmt: skip
    if not profile.phone:
        yield Notice(
            "phone", "There's no phone number on it.",
            "Aalto University and TEK, the engineers' union, both ask for one. No model gets to "
            "see it.",
            "about-phone", "Add it",
        )  # fmt: skip
    if not profile.headline and not profile.summary:
        yield Notice(
            "headline", "Nothing under your name says what you do.",
            "One line is enough, such as \u201cData engineer, Python and Spark\u201d.",
            "about-headline", "Add it",
        )  # fmt: skip


def _more_about_them(profile: Profile) -> Iterator[Notice]:
    if not profile.links:
        yield Notice(
            "links", "There's no link on it.",
            "TEK asks for your LinkedIn page. GitHub or a portfolio can show your work.",
            "about-links", "Add one",
        )  # fmt: skip
    if not profile.city and not profile.country:
        yield Notice(
            "city", "It doesn't say where you live.",
            "The city is enough. Nobody needs your street.",
            "about-city", "Add it",
        )  # fmt: skip


def _summary(text: str) -> Iterator[Notice]:
    for habit in worn_out(text)[:1]:
        yield Notice(
            f"summary:{habit.what}", f"Your summary says {habit.what}.", habit.say,
            "about-summary", "Change it",
        )  # fmt: skip
    if (words := words_in(text)) > LONG_SUMMARY:
        yield Notice(
            "summary", f"Your summary has {words} words.",
            "Three or four sentences are enough, says Aalto University.",
            "about-summary", "Shorten it",
        )  # fmt: skip


def _skills_and_languages(profile: Profile, parts: ProfileParts) -> Iterator[Notice]:
    if not parts.skills:
        yield Notice(
            "skills", "It names no skills.",
            "Employers look for the tools they work with, by name.",
            "skills", "Add some",
        )  # fmt: skip
    if not parts.languages:
        yield Notice(
            "languages", "It doesn't say which languages you speak.",
            "Name each one with how well you know it.",
            "languages", "Add them",
        )  # fmt: skip
    elif _in_finland(profile) and not any(spoken.code == "fi" for spoken in parts.languages):
        yield Notice(
            "finnish", "It doesn't say how much Finnish you know.",
            "Employers in Finland will wonder. Aalto University says to always name it, even when "
            "it's only a little.",
            "languages-fi", "Add it",
        )  # fmt: skip


def _in_finland(profile: Profile) -> bool:
    return "FI" in place([f"{profile.city or ''}, {profile.country or ''}"]).countries


# Jobs, studies and projects


def _nothing_under(jobs: Sequence[_Entry], today: date) -> Iterator[Notice]:
    why = "Two or three points are enough: what you did, with what, and what came of it."
    empty = [job for job in jobs if not job.points and _is_recent(job.item, today)]
    if len(empty) > ONE_BY_ONE:
        yield Notice(
            f"empty:{len(empty)}", f"{len(empty)} of your jobs have nothing under them.", why,
            empty[0].at("points"), "Start with the first",
        )  # fmt: skip
        return
    for job in empty:
        what = f"It doesn't say what you did as {job.name}."
        yield Notice(f"empty:{job.key}", what, why, job.at("points"), "Add it")


def _unexplained(projects: Sequence[_Entry]) -> Iterator[Notice]:
    empty = [project for project in projects if not project.points]
    for project in empty[:ONE_BY_ONE]:
        yield Notice(
            f"empty:{project.key}", f"Nothing says what {project.name} is.",
            "One line is enough: what it does, and what you built it with.",
            project.at("points"), "Add it",
        )  # fmt: skip


def _without_dates(entries: Sequence[_Entry]) -> Iterator[Notice]:
    undated = [entry for entry in entries if not (entry.item.start_date or entry.item.end_date)]
    for entry in undated[:ONE_BY_ONE]:
        yield Notice(
            f"dates:{entry.key}", f"There's no date for {entry.name}.",
            "People want to know how long ago it was, and for how long.",
            entry.at("start_date"), "Add it",
        )  # fmt: skip


def _only_years(jobs: Sequence[_Entry], today: date) -> Iterator[Notice]:
    """ "2023 to 2024" can be two months or two years."""
    for job in jobs:
        start, end = job.item.start_date or "", job.item.end_date or ""
        if (
            len(start) == len(end) == 4
            and int(end) - int(start) <= 1
            and int(end) > _years_ago(today, 5)
        ):
            yield Notice(
                f"months:{job.key}", f"{job.name} has only years for dates.",
                "It could be two months or two years. Say the months as well.",
                job.at("start_date"), "Add them",
            )  # fmt: skip
            return


def _years_ago(today: date, years: int) -> int:
    return today.year - years


_DUTIES = re.compile(
    r"^(?:(?:was|been) )?(responsible for|in charge of|tasked with|duties included)\b",
    re.IGNORECASE,
)


def _weak_points(entries: Sequence[_Entry]) -> Iterator[Notice]:
    points = [(entry, point) for entry in entries for point in entry.points]
    duties = [(entry, match[1]) for entry, point in points if (match := _DUTIES.match(point))]
    if duties:
        entry, said = duties[0]
        begins = "begins" if len(duties) == 1 else "begin"
        yield Notice(
            "duties",
            f"{_of(len(duties), 'your points')} {begins} with \u201c{said.capitalize()}\u201d.",
            "Begin with what you did. \u201cRan the help desk\u201d says more than "
            "\u201cResponsible for the help desk\u201d.",
            entry.at("points"), "Change it",
        )  # fmt: skip
    if len(points) < SOME_POINTS:
        return
    if not any(_says_how_much(point) for _, point in points):
        yield Notice(
            "numbers", "None of your points has a number in it.",
            "How many, how often or how fast makes a point easier to believe, and TEK asks for it "
            "too. Only use what you know.",
            points[0][0].at("points"), "Add one",
        )  # fmt: skip
    first_words = Counter(_first_word(point) for _, point in points if not _DUTIES.match(point))
    [(word, count)] = first_words.most_common(1) or [("", 0)]
    if count >= SOME_POINTS and count * 3 >= len(points):
        entry = next(entry for entry, point in points if _first_word(point) == word)
        yield Notice(
            f"verb:{word}",
            f"{count} of your {len(points)} points begin with \u201c{word.capitalize()}\u201d.",
            "Built, fixed, moved and measured each say more about what you did.",
            entry.at("points"), "Change some",
        )  # fmt: skip


def _first_word(point: str) -> str:
    match = re.match(r"\W*([\w'\u2019-]+)", point)
    return match[1].casefold() if match else ""


# "S3" and "B2B" count nothing, and neither does the number in "Python 3".
_IN_A_NAME = re.compile(r"\b[^\W\d_]+\d\w*")
_VERSION = re.compile(r" ?v?\d{1,2}(?:\.\d+)*\b")
_YEAR = re.compile(r"(?:19|20)\d\d")


def _says_how_much(point: str) -> bool:
    for skill in reversed(find_skills(point)):
        version = _VERSION.match(point, skill.end)
        point = f"{point[: skill.start]} {point[version.end() if version else skill.end :]}"
    return any(not _YEAR.fullmatch(each) for each in numbers_in(_IN_A_NAME.sub("", point)))


def _too_much(entries: Sequence[_Entry], parts: ProfileParts, design: Design) -> Iterator[Notice]:
    long = [
        (entry, words)
        for entry in entries
        for point in entry.points
        if (words := words_in(point)) > LONG_POINT
    ]
    if long:
        entry, words = max(long, key=lambda each: each[1])
        more = f"{len(long)} of your points have more than {LONG_POINT} words."
        yield Notice(
            "long",
            more if len(long) > 1 else f"A point under {entry.name} has {words} words.",
            "Two short ones are easier to read.",
            entry.at("points"), "Shorten it" if len(long) == 1 else "Shorten them",
        )  # fmt: skip
    for entry in entries:
        if len(entry.points) > MANY_POINTS:
            yield Notice(
                f"many:{entry.key}", f"There are {len(entry.points)} points under {entry.name}.",
                "Keep the ones that say most about you.",
                entry.at("points"), "Leave some out",
            )  # fmt: skip
            break
    if (skills := min(len(parts.skills), design.most_skills or len(parts.skills))) > MANY_SKILLS:
        yield Notice(
            "many-skills", f"It names {skills} skills.",
            "Nobody reads that many. Your CV can show fewer, and your profile keeps them all.",
            "design", "Set a limit",
        )  # fmt: skip


def _of(count: int, what: str) -> str:
    return f"One of {what}" if count == 1 else f"{count} of {what}"


# When it was


def _is_recent(item: ProfileItem, today: date) -> bool:
    _, end = _busy(item, today)
    return end > _now(today) - RECENT


def _gaps(items: Sequence[ProfileItem], today: date) -> Iterator[Notice]:
    """Only where it's certain. A year without a month counts from January to December."""
    dated = [item for item in items if item.start_date or item.end_date]
    if not dated:
        return
    now = _now(today)
    (_, free_from), *others = sorted(_busy(item, today) for item in dated)
    for start, end in [*others, (now + 1, now + 1)]:
        if start - free_from >= A_GAP and start > now - RECENT:
            since, until = _month_name(free_from - 1), _month_name(start)
            yield Notice(
                f"gap:{free_from}",
                f"Between {since} and {until} there's nothing on it."
                if start <= now
                else f"Nothing on it is newer than {since}.",
                "Aalto University says to explain a gap like this. One line does it, such as "
                "studies, a language course or time abroad.",
                "experience", "Add something",
            )  # fmt: skip
        free_from = max(free_from, end)


def _out_of_order(entries: Sequence[_Entry], what: str) -> Iterator[Notice]:
    """The newest comes first. Two that ran side by side can stand either way."""
    spans = [_span(entry.item) for entry in entries]
    dated = [span for span in spans if span]
    if any(
        _is_later(below[0], above[0]) and _is_later(below[1], above[1])
        for above, below in itertools.pairwise(dated)
    ):
        yield Notice(
            f"order:{what}", f"Your {what} aren't in order, with the newest first.",
            "All the guides ask for that order. The menu of each one has \u201cMove up\u201d.",
            entries[0].item.kind, "Go there",
        )  # fmt: skip


def _span(item: ProfileItem) -> tuple[str, str] | None:
    """When it began and ended, to be compared."""
    if not item.start_date or not (item.end_date or item.is_current):
        return None
    return item.start_date, "9999" if item.is_current else item.end_date or ""


def _is_later(date: str, than: str) -> bool:
    """For certain. "2022" can be later than "2022-03", or earlier."""
    both = min(len(date), len(than))
    return date[:both] > than[:both]


# How long something may have been for that has only one date, in months.
_PERHAPS: dict[ItemKind, int] = {"education": 5 * 12, "experience": 2 * 12, "volunteering": 2 * 12}


def _busy(item: ProfileItem, today: date) -> tuple[int, int]:
    """Its first month and the month after its last, counted from year 0. What a date leaves
    open counts in the person's favour."""
    perhaps = _PERHAPS.get(item.kind, 12)  # type: ignore[call-overload]
    start = _month_number(item.start_date, 1)
    end = _now(today) if item.is_current else _month_number(item.end_date, 12)
    if start is None:
        start = (end or 0) - perhaps + 1
    if end is None:
        end = start + perhaps - 1
    return start, end + 1


def _month_number(value: str | None, without: int) -> int | None:
    """`without` is the month for a date that has only a year."""
    if not value:
        return None
    year, _, month = value.partition("-")
    return int(year) * 12 + int(month or without)


def _now(today: date) -> int:
    return today.year * 12 + today.month


def _month_name(number: int) -> str:
    year, month = divmod(number - 1, 12)
    return f"{MONTHS[month]} {year}"
