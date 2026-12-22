"""Changes to a CV that need no model: what to put first for this ad, and what to leave out.

Most people who read a CV give it half a minute, and they read the top of each part. So the
skills, the points and the projects that answer the ad go there.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property

from careerpilot.cv.changes import Change, new_id, place_of
from careerpilot.cv.document import Cv, CvEntry, compose, without
from careerpilot.db.models import JobRequirements, Profile
from careerpilot.llm.grounding import Line, skills_in
from careerpilot.matching.explain import in_english
from careerpilot.matching.person import Person
from careerpilot.profile.store import ProfileParts
from careerpilot.reading.skills import LINES_OF_WORK, catalog, find_skills, with_implied

# What a skill weighs, depending on where the ad names it.
MUST, NICE, MENTIONED = 3, 2, 1
MAX_NEW_SKILLS, MAX_GAPS = 5, 8
MAX_NAMED = 3
# How many entries get a suggestion about their first point. The first two get read anyway.
MAX_POINTS_FIRST, BURIED = 3, 2
# A CV longer than this doesn't get read to the end.
MAX_PAGES = 2.0
MAX_LEFT_OUT = 4
# What a long CV can do without. Jobs and degrees stay, because a gap raises questions.
_CAN_GO = ("volunteering", "publication", "certificate", "project")


@dataclass(frozen=True)
class Asked:
    """The skills an ad asks for."""

    found: JobRequirements

    @cached_property
    def weights(self) -> Mapping[str, int]:
        found = self.found
        weights = (
            dict.fromkeys(found.mentioned_skills or [], MENTIONED)
            | dict.fromkeys(found.nice_skills or [], NICE)
            | dict.fromkeys(found.must_skills or [], MUST)
        )
        return {slug: weight for slug, weight in weights.items() if slug not in LINES_OF_WORK}

    def weight(self, skills: Iterable[str]) -> int:
        return sum(self.weights.get(slug, 0) for slug in set(skills))

    def named_in(self, text: str) -> list[str]:
        """The names of those that a text shows, the most important first. Those it only
        implies count when it names none."""
        named = {match.skill.slug for match in find_skills(text)} & self.weights.keys()
        return self.names(named or (skills_in(text) & self.weights.keys()))

    def names(self, slugs: Iterable[str]) -> list[str]:
        known = catalog().skills
        slugs = sorted(set(slugs), key=lambda slug: (-self.weights.get(slug, 0), slug))
        return [known[slug].name for slug in slugs if slug in known]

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
) -> list[Change]:
    """`settled` is what the person has decided already. It stays that way."""
    asked = Asked(found)
    if not asked.weights:
        return []
    settled = list(settled)
    cv = compose(profile, parts, [change for change in settled if change.kind == "left_out"])
    changes = [
        *_skills_first(asked, person, parts),
        *_points_first(asked, cv),
        *_projects_first(asked, cv),
        *_leave_out(asked, cv),
    ]
    taken = {place_of(change) for change in settled}
    return [change for change in changes if place_of(change) not in taken]


def _skills_first(asked: Asked, person: Person, parts: ProfileParts) -> Iterable[Change]:
    now = [skill.name for skill in parts.skills]
    if not now:
        return
    listed = {skill.slug for skill in parts.skills}
    weights: dict[str, float] = {}
    for skill in parts.skills:
        # Docker counts too when the ad asks for containers, but after what it names.
        along = with_implied({skill.slug}) - listed
        implied = max((asked.weights.get(slug, 0) for slug in along), default=0) - 0.5
        weights[skill.name] = max(asked.weights.get(skill.slug, 0), implied)
    new = _not_listed(asked, person, parts)
    weights |= {name: weight for name, (weight, _) in new.items()}
    answering = [name for name in [*now, *new] if weights[name] > 0]
    answering.sort(key=lambda name: -weights[name])
    if not new and set(now[: len(answering)]) == set(answering):
        return
    named = [skill for skill in parts.skills if skill.slug in asked.weights]
    named.sort(key=lambda skill: -asked.weights[skill.slug])
    why = f"The ad names {listing([skill.name for skill in named][:MAX_NAMED])}." if named else ""
    if new:
        added = listing([f"{name} ({how})" for name, (_, how) in new.items()])
        why = f"{why} New on the list: {added}.".strip()
    yield Change(
        new_id(),
        "skills",
        before=tuple(now),
        after=tuple([*answering, *(name for name in now if name not in answering)]),
        why=why or "These come closest to what the ad asks for.",
        ad=asked.lines(skill.slug for skill in named),
    )


def _not_listed(asked: Asked, person: Person, parts: ProfileParts) -> dict[str, tuple[int, str]]:
    """Skills that the ad names, that someone has, and that aren't on their list: what each
    weighs, and how we know."""
    listed = {skill.slug for skill in parts.skills}
    known = catalog().skills
    shown: dict[str, str] = {}
    behind: dict[str, str] = {}
    for skill in parts.skills:
        for slug in with_implied({skill.slug}):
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
            names = asked.named_in(lines[best])
            change = Change(
                new_id(),
                "points",
                before=tuple(lines),
                after=(lines[best], *lines[:best], *lines[best + 1 :]),
                entry=entry.key,
                why=f"This point shows {listing(names[:MAX_NAMED])}, which the ad asks for.",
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
    names = asked.names(_skills_of(first) & asked.weights.keys())
    yield Change(
        new_id(),
        "projects",
        before=tuple(entry.title for entry in projects),
        after=tuple(entry.title for entry in ranked),
        why=f"{first.title} shows {listing(names[:MAX_NAMED])}, which the ad asks for.",
        ad=asked.lines(_skills_of(first)),
    )


def _leave_out(asked: Asked, cv: Cv) -> Iterable[Change]:
    """When it runs long, what says nothing about this job can go."""
    pages = cv.pages
    sections = {section.kind: section.entries for section in cv.sections}
    can_go = [
        entry
        for kind in _CAN_GO
        for entry in reversed(sections.get(kind, ()))
        if not asked.weight(_skills_of(entry))
    ]
    left = replace(cv)
    for entry in can_go[:MAX_LEFT_OUT]:
        if left.pages <= MAX_PAGES:
            return
        left = without(left, entry.key)
        yield Change(
            new_id(),
            "left_out",
            before=(entry.title,),
            after=(),
            entry=entry.key,
            why=f"It has nothing this ad asks for, and your CV runs to {pages:g} pages.",
        )


def gaps(found: JobRequirements, person: Person) -> list[str]:
    """What the ad insists on and the profile doesn't show: "Kafka", or "Go or Rust" when one of
    them is enough."""
    known = catalog().skills
    missing: list[str] = []
    for line in found.must or []:
        slugs = [slug for slug in line["skills"] if slug in known and slug not in LINES_OF_WORK]
        left = [known[slug].name for slug in slugs if slug not in person.skills]
        if not line["any_of"]:
            missing += left
        elif left and len(left) == len(slugs):
            missing.append(listing(left, "or"))
    return list(dict.fromkeys(missing))[:MAX_GAPS]


def _skills_of(entry: CvEntry) -> frozenset[str]:
    return frozenset().union(*map(skills_in, [entry.title, *(line.text for line in entry.lines)]))


def listing(names: Sequence[str], last: str = "and") -> str:
    return f" {last} ".join(filter(None, [", ".join(names[:-1]), *names[-1:]]))
