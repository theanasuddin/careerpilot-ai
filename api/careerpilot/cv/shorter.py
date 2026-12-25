"""What a CV could do without when it's too long, the least useful first.

Rules find it, from what the guides say (decision 15). Work from more than ten years ago can go,
unless it lasted for years, because that shows commitment. So can interests, and what has nothing
to do with the jobs someone looks for. A job never goes from between two others, because that
would leave a gap.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date

from careerpilot.cv.changes import key_of, key_of_own
from careerpilot.cv.document import is_on_cv
from careerpilot.cv.rules import in_words
from careerpilot.cv.wording import OwnKind, own_kind
from careerpilot.db.models import Profile, ProfileItem
from careerpilot.documents.own_sections import ON_REQUEST
from careerpilot.llm.grounding import skills_in
from careerpilot.matching.person import months_of
from careerpilot.profile.store import ProfileParts
from careerpilot.reading.degrees import degrees_in

# In years, and in months.
OLD, LONG = 10, 3 * 12
# So many of the latest stay, whatever they show.
JOBS, PROJECTS = 2, 2
# How many skills a reason names.
MAX_NAMED = 3
_EXTRAS = ("project", "certificate", "publication", "volunteering")
# Our skills don't have languages in them, and these say how well someone speaks one.
_LANGUAGE_TEST = re.compile(
    r"\b(?:yki|ielts|toefl|toeic|goethe|testdaf|telc|del[ef]|dalf|swedex)\b|"
    r"\blanguage|\bcambridge english|\bkieli(?:tutkinto|taito)|\bspråk|\bsprach",
    re.IGNORECASE,
)
_SCHOOL = re.compile(
    r"\b(?:high|secondary) school|\bhigher secondary|\bsecondary certificate|\bmatriculation|"
    r"\ba[ -]levels?\b|\blukio|\bylioppilas|\bgymnasi|\bstudentexamen|\babitur",
    re.IGNORECASE,
)
# Each of the reasons is true for one thing or for many, because the page puts those with the same
# reason together.
_UNRELATED = "Jobs within your reach rarely ask for this."


@dataclass(frozen=True)
class Spare:
    # Of the job, the project or whatever else it is.
    key: str
    why: str


def spare(profile: Profile, parts: ProfileParts, wanted: Sequence[str], today: date) -> list[Spare]:
    """`wanted` has the skills that jobs within someone's reach often ask for, the most common
    first."""
    rest = _Rest([item for item in parts.items if is_on_cv(item)], wanted)
    return [
        *_own(profile, "references", "Employers ask for them anyway."),
        *_old_or_unrelated(rest, today),
        *_own(profile, "interests", "They only help when they have to do with the job."),
        *_school(rest),
        *_shown_elsewhere(rest),
    ]


class _Rest:
    """What's still on the CV while one thing after the other goes."""

    def __init__(self, items: Sequence[ProfileItem], wanted: Sequence[str]) -> None:
        self._items = list(items)
        self._wanted = wanted
        # The wanted skills in each.
        self._shown = {
            id(item): _together(map(skills_in, [item.title, *item.highlights])) & {*wanted}
            for item in items
        }

    def of(self, *kinds: str) -> list[ProfileItem]:
        """The oldest first. Those without a date come after them, with the one at the top of the
        profile at the very end."""
        found = [item for item in reversed(self._items) if item.kind in kinds]
        return sorted(found, key=_last_seen)

    def shows(self, item: ProfileItem) -> str:
        """The wanted skills in it, for a sentence: "Python and SQL"."""
        shown = self._shown[id(item)]
        return in_words([slug for slug in self._wanted if slug in shown][:MAX_NAMED])

    def needs(self, item: ProfileItem) -> bool:
        """Whether nothing else shows one of them."""
        others = _together(self._shown[id(each)] for each in self._items if each is not item)
        return not self._shown[id(item)] <= others

    def take(self, item: ProfileItem, why: str) -> Spare:
        self._items = [each for each in self._items if each is not item]
        return Spare(key_of(item), why)


def _together(skills: Iterable[frozenset[str]]) -> frozenset[str]:
    return frozenset().union(*skills)


def _last_seen(item: ProfileItem) -> str:
    """When it ended, as "2019-05" or "2019". These compare like dates."""
    return (not item.is_current and (item.end_date or item.start_date)) or "9999"


def _own(profile: Profile, kind: OwnKind, why: str) -> Iterator[Spare]:
    for own in profile.own_sections or ():
        if not own.get("on_cv", True) or own_kind(own["heading"]) != kind:
            continue
        # People whom an employer can call are worth their place.
        if kind == "references" and not all(map(ON_REQUEST.search, own["lines"])):
            continue
        yield Spare(key_of_own(own["heading"]), why)


def _old_or_unrelated(rest: _Rest, today: date) -> Iterator[Spare]:
    long_ago = f"{today.year - OLD}-{today.month:02}"
    jobs, latest = rest.of("experience")[:-JOBS], rest.of("project")[-PROJECTS:]
    for item in rest.of("experience", *_EXTRAS):
        shows = rest.shows(item)
        if item.kind != "experience":
            if not shows and item not in latest and not _LANGUAGE_TEST.search(item.title):
                yield rest.take(item, _UNRELATED)
            continue
        start, end = months_of(item, today)
        is_old = _last_seen(item) < long_ago and end - start < LONG
        if item in jobs and is_old and not rest.needs(item):
            too = f", and other parts of your CV show {shows}, too" if shows else ""
            yield rest.take(item, f"Ended more than ten years ago{too}.")
        else:
            # Those after it stay as well, or there'd be a gap.
            jobs = []


def _school(rest: _Rest) -> Iterator[Spare]:
    studies = rest.of("education")
    if any({"bachelor", "master", "doctor"} & {*degrees_in(item.title)} for item in studies):
        for item in studies:
            if _SCHOOL.search(item.title):
                yield rest.take(item, "Your degree says more.")


def _shown_elsewhere(rest: _Rest) -> Iterator[Spare]:
    for item in rest.of("project")[:-PROJECTS]:
        if not rest.needs(item):
            yield rest.take(item, f"Other parts of your CV show {rest.shows(item)}, too.")
