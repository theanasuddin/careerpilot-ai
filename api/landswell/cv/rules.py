"""Changes to a CV that need no model: what to put first for this ad, and what to leave out.

Most people who read a CV give it half a minute, and they read the top of each part. So the
skills, the points and the projects that answer the ad go there.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property

from landswell.cv.changes import Change, key_of, new_id, place_of
from landswell.cv.document import Cv, CvEntry, compose, is_on_cv, without, written_on
from landswell.cv.skills import best_of
from landswell.db.models import JobRequirements, Profile
from landswell.llm.grounding import Line, skills_in
from landswell.matching.explain import in_english
from landswell.matching.person import Person
from landswell.matching.related import is_nearly_known, once_each, with_wholes, without_examples
from landswell.profile.store import ProfileParts
from landswell.reading.skills import (
    LINES_OF_WORK,
    catalog,
    find_skills,
    in_a_sentence,
    meant_by,
    needs_translating,
    with_implied,
)
from landswell.reading.spelling import is_english

# What a skill weighs, depending on where the ad names it.
MUST, NICE, MENTIONED = 3, 2, 1
MAX_NEW_SKILLS, MAX_GAPS = 5, 8
MAX_NAMED = 3
# How many entries get a suggestion about their first point. The first two get read anyway.
MAX_POINTS_FIRST, BURIED = 3, 2
# A CV longer than this doesn't get read to the end.
MAX_PAGES = 2.0
MAX_LEFT_OUT, MAX_PUT_ON = 4, 2
# What a long CV can do without. Jobs and degrees stay, because a gap raises questions.
_CAN_GO = ("volunteering", "publication", "certificate", "project")


@dataclass(frozen=True)
class Asked:
    """The skills an ad asks for."""

    found: JobRequirements

    @cached_property
    def weights(self) -> Mapping[str, int]:
        found = self.found
        # "AWS" on a CV answers an ad that only names EC2 and S3.
        weights = (
            dict.fromkeys(with_wholes(found.mentioned_skills or []), MENTIONED)
            | dict.fromkeys(with_wholes(found.nice_skills or []), NICE)
            | dict.fromkeys(with_wholes(found.must_skills or []), MUST)
        )
        return {slug: weight for slug, weight in weights.items() if slug not in LINES_OF_WORK}

    def weight(self, skills: Iterable[str]) -> int:
        return sum(self.weights.get(slug, 0) for slug in set(skills))

    def named_in(self, text: str) -> str:
        """Those that a text names, for a sentence about it: the most important ones, in the
        order they come. Those it only implies count when it names none."""
        named = [match.skill.slug for match in find_skills(text)]
        best = self._best(named)
        in_order = sorted(best, key=named.index)
        return in_words(in_order) if best else self.listed(skills_in(text))

    def listed(self, skills: Iterable[str]) -> str:
        """The most important ones, for a sentence about them."""
        return in_words(self._best(skills))

    def _best(self, skills: Iterable[str]) -> list[str]:
        asked = set(skills) & self.weights.keys() & catalog().skills.keys()
        return sorted(asked, key=lambda slug: (-self.weights[slug], slug))[:MAX_NAMED]

    def lines(self, slugs: Iterable[str], most: int = 2) -> tuple[Line, ...]:
        """The lines of the ad that name them, those that name the most first."""
        wanted = set(slugs)
        found = self.found
        lines = [("Must have", line) for line in found.must or []]
        lines += [("A plus", line) for line in found.nice or []]
        named = [
            (len(wanted & {*line["skills"], *line["optional"]}), where, line)
            for where, line in lines
        ]
        named.sort(key=lambda each: -each[0])
        return tuple(Line(in_english(line, found), where) for count, where, line in named if count)[
            :most
        ]


def suggest(
    found: JobRequirements,
    person: Person,
    profile: Profile,
    parts: ProfileParts,
    settled: Iterable[Change] = (),
    *,
    pages: int | None = None,
    most_skills: int | None = None,
) -> list[Change]:
    """`settled` is what the person has decided already. It stays that way. `pages` and
    `most_skills` are how many of them their CV may have, when they've said so."""
    asked = Asked(found)
    if not asked.weights:
        return []
    settled = list(settled)
    on_it = [change for change in settled if change.kind in ("left_out", "put_on")]
    cv = compose(profile, parts, on_it)
    cv = replace(cv, skills=best_of(cv, most_skills))
    changes = [
        *_skills_first(asked, parts, _not_listed(asked, person, profile, parts)),
        *_points_first(asked, cv),
        *_projects_first(asked, cv),
        *_put_on(asked, cv, parts),
        *_leave_out(asked, cv, pages),
    ]
    taken = {place_of(change) for change in settled}
    return [change for change in changes if place_of(change) not in taken]


def those_asked_for(found: JobRequirements, names: Iterable[str]) -> tuple[str, ...]:
    """The skills on a CV that answer the ad, with what matters most first."""
    weights = _weights(Asked(found), names)
    named = [name for name, weight in weights.items() if weight > 0]
    return tuple(sorted(named, key=lambda name: -weights[name]))


def _weights(asked: Asked, names: Iterable[str]) -> dict[str, float]:
    """What the skills on a list count for a job, by the name they have there."""
    listed = {name: meant_by(name) for name in names}
    on_it = frozenset().union(*listed.values())
    weights: dict[str, float] = {}
    for name, meant in listed.items():
        # Docker counts too when the ad asks for containers, but after what it names.
        along = with_implied(meant) - on_it
        implied = max((asked.weights.get(each, 0) for each in along), default=0) - 0.5
        weights[name] = max([*(asked.weights.get(slug, 0) for slug in meant), implied])
    return weights


def _skills_first(
    asked: Asked, parts: ProfileParts, new: Mapping[str, tuple[int, str]]
) -> Iterable[Change]:
    now = [skill.name for skill in parts.skills]
    if not now:
        return
    weights = _weights(asked, now)
    weights |= {name: weight for name, (weight, _) in new.items()}
    answering = [name for name in [*now, *new] if weights[name] > 0]
    answering.sort(key=lambda name: -weights[name])
    if not new and set(now[: len(answering)]) == set(answering):
        return
    named = [name for name in now if not meant_by(name).isdisjoint(asked.weights)]
    named.sort(key=lambda name: -weights[name])
    why = f"The ad names {listing(named[:MAX_NAMED])}." if named else ""
    if new:
        added = listing([f"{name} ({how})" for name, (_, how) in new.items()])
        why = f"{why} New on the list: {added}.".strip()
    yield Change(
        new_id(),
        "skills",
        before=tuple(now),
        after=tuple([*answering, *(name for name in now if name not in answering)]),
        why=why or "These come closest to what the ad asks for.",
        ad=asked.lines(slug for name in named for slug in meant_by(name)),
    )


def _not_listed(
    asked: Asked, person: Person, profile: Profile, parts: ProfileParts
) -> dict[str, tuple[int, str]]:
    """Skills that the ad names, that someone has, and that aren't on their list: what each
    weighs, and how we know. Our names for them are English, so a CV in another language only
    gets those that are the same there."""
    listed = {slug for skill in parts.skills for slug in meant_by(skill.name)}
    known = catalog().skills
    if not is_english(written_on(profile, parts)):
        known = {slug: skill for slug, skill in known.items() if not needs_translating(skill.name)}
    shown: dict[str, str] = {}
    behind: dict[str, str] = {}
    for skill in parts.skills:
        for slug in with_implied(meant_by(skill.name)):
            behind.setdefault(slug, f"comes with {skill.name}")
    for item in parts.items:
        where = (item.organization or "").split(",")[0].strip() or item.title
        for text in [item.title, *item.highlights]:
            for skill in (match.skill for match in find_skills(text)):
                shown.setdefault(skill.slug, f"{where} shows it")
                for slug in with_implied({skill.slug}):
                    behind.setdefault(slug, f"comes with {skill.name} at {where}")
    new: dict[str, tuple[int, str]] = {}
    for slug, weight in sorted(asked.weights.items(), key=lambda each: -each[1]):
        if slug in listed or slug not in person.skills or slug not in known or weight < NICE:
            continue
        # What only comes along has to be worth it.
        how = shown.get(slug) or (behind.get(slug) if weight == MUST else None)
        if how and len(new) < MAX_NEW_SKILLS:
            new[known[slug].name] = weight, how
    return new


def _points_first(asked: Asked, cv: Cv) -> Iterable[Change]:
    """In each job and project, the point that answers the ad best goes to the top."""
    moves: list[tuple[int, Change]] = []
    for section in cv.sections:
        if section.kind not in ("experience", "project", "volunteering"):
            continue
        for entry in section.entries:
            lines = [line.text for line in entry.lines]
            weights = [asked.weight(skills_in(line)) for line in lines]
            best = max(range(len(lines)), key=lambda index: weights[index], default=0)
            if best < BURIED or (gain := weights[best] - weights[0]) < MUST:
                continue
            shown = asked.named_in(lines[best])
            change = Change(
                new_id(),
                "points",
                before=tuple(lines),
                after=(lines[best], *lines[:best], *lines[best + 1 :]),
                entry=entry.key,
                why=f"This point shows {shown}, which the ad asks for.",
                ad=asked.lines(skills_in(lines[best])),
            )
            moves.append((gain, change))
    most = sorted(moves, key=lambda move: -move[0])[:MAX_POINTS_FIRST]
    return [change for _, change in moves if any(change is kept for _, kept in most)]


def _projects_first(asked: Asked, cv: Cv) -> Iterable[Change]:
    """People list their projects in any order, so the best one for this job can be on top."""
    projects = next((section.entries for section in cv.sections if section.kind == "project"), ())
    if len(projects) < 2:
        return
    ranked = sorted(projects, key=lambda entry: -asked.weight(_skills_of(entry)))
    first = ranked[0]
    if asked.weight(_skills_of(first)) - asked.weight(_skills_of(projects[0])) < MUST:
        return
    shown = asked.listed(_skills_of(first))
    yield Change(
        new_id(),
        "projects",
        before=tuple(entry.title for entry in projects),
        after=tuple(entry.title for entry in ranked),
        why=f"{first.title} shows {shown}, which the ad asks for.",
        ad=asked.lines(_skills_of(first)),
    )


def _put_on(asked: Asked, cv: Cv, parts: ProfileParts) -> Iterable[Change]:
    """Someone keeps an old project off their CV, and then this ad asks for what only that one
    shows."""
    on_it = [entry for section in cv.sections for entry in section.entries]
    shown = frozenset().union(*map(_skills_of, on_it))
    found: list[tuple[int, Change]] = []
    for item in parts.items:
        if is_on_cv(item) or key_of(item) in {entry.key for entry in on_it}:
            continue
        only = frozenset().union(*map(skills_in, [item.title, *item.highlights])) - shown
        if max((asked.weights.get(slug, 0) for slug in only), default=0) < MUST:
            continue
        change = Change(
            new_id(),
            "put_on",
            before=(item.title,),
            after=(),
            entry=key_of(item),
            why=f"Only this one shows {asked.listed(only)}, which the ad asks for.",
            ad=asked.lines(only),
        )
        found.append((asked.weight(only), change))
    found.sort(key=lambda each: -each[0])
    return [change for _, change in found[:MAX_PUT_ON]]


def _leave_out(asked: Asked, cv: Cv, wanted: int | None) -> Iterable[Change]:
    """When it runs long, what says nothing about this job can go."""
    long = f"your CV runs to {cv.pages:g} pages"
    if wanted:
        long = f"your CV is long for {'one page' if wanted == 1 else f'{wanted} pages'}"
    sections = {section.kind: section.entries for section in cv.sections}
    can_go = [
        entry
        for kind in _CAN_GO
        for entry in reversed(sections.get(kind, ()))
        if not asked.weight(_skills_of(entry))
    ]
    left = replace(cv)
    for entry in can_go[:MAX_LEFT_OUT]:
        if left.pages <= (wanted or MAX_PAGES):
            return
        left = without(left, entry.key)
        yield Change(
            new_id(),
            "left_out",
            before=(entry.title,),
            after=(),
            entry=entry.key,
            why=f"It has nothing this ad asks for, and {long}.",
        )


def gaps(found: JobRequirements, person: Person) -> list[str]:
    """What the ad insists on and the profile doesn't show: "Kafka", or "Go or Rust" when one of
    them is enough."""
    return [either(names) for names in skills_not_shown(found, person)]


def either(names: Sequence[str]) -> str:
    first, *others = names
    return listing([first, *map(in_a_sentence, others)], "or")


def skills_not_shown(found: JobRequirements, person: Person) -> list[list[str]]:
    """The same as names, and one of each list is enough."""
    known = catalog().skills
    return [
        [known[slug].name for slug in choice] for choice in missing_skills(found, person)[:MAX_GAPS]
    ]


def missing_skills(found: JobRequirements, person: Person) -> list[tuple[str, ...]]:
    """The same as slugs, with every skill that would do in one tuple."""
    known = catalog().skills
    missing: list[tuple[str, ...]] = []
    for line in found.must or []:
        slugs = [slug for slug in line["skills"] if slug in known and slug not in LINES_OF_WORK]
        for choice in [slugs] if line["any_of"] else _choices(line["text"], slugs):
            if choice and not any(is_nearly_known(slug, person.skills) for slug in choice):
                missing.append(without_examples(choice))
    alone = {*once_each(choice[0] for choice in missing if len(choice) == 1)}
    # Someone who learns Databricks has "Databricks or Snowflake" too.
    return [
        choice
        for choice in dict.fromkeys(missing)
        if (len(choice) == 1 and choice[0] in alone)
        or (len(choice) > 1 and not any(is_nearly_known(slug, alone) for slug in choice))
    ]


_IN_BRACKETS = re.compile(r"\(([^()]*)\)")


def _choices(line: str, slugs: Sequence[str]) -> list[list[str]]:
    """What a line asks for, one by one. Those in brackets are examples, and one is enough:
    "cloud platforms (Azure, AWS or GCP)"."""
    choices: list[list[str]] = []
    left = list(slugs)
    for match in _IN_BRACKETS.finditer(line):
        inside = {found.skill.slug for found in find_skills(match[1])}
        if len(together := [slug for slug in left if slug in inside]) > 1:
            choices.append(together)
            left = [slug for slug in left if slug not in inside]
    return [*([slug] for slug in left), *choices]


def _skills_of(entry: CvEntry) -> frozenset[str]:
    return frozenset().union(*map(skills_in, [entry.title, *(line.text for line in entry.lines)]))


def listing(names: Sequence[str], last: str = "and") -> str:
    return f" {last} ".join(filter(None, [", ".join(names[:-1]), *names[-1:]]))


def in_words(slugs: Iterable[str]) -> str:
    return listing([in_a_sentence(catalog().skills[slug].name) for slug in slugs])
