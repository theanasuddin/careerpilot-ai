"""What the agent can look up about jobs, in as few words as a model needs.

Every step of a run sends all earlier steps to the model again, so a table with short
columns saves a lot. The person sees the same jobs as cards.
"""

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, cast, false, func, not_, or_, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import Text

from careerpilot.agent.stages import closing_label
from careerpilot.db.models import Application, Job, JobRequirements, Match, Preferences
from careerpilot.jobs.search import (
    NOT_APPLIED_TO,
    NOT_TURNED_DOWN,
    TAKES_APPLICATIONS,
    JobRow,
    Viewer,
    at_companies,
    of_kinds,
    search_query,
    select_jobs,
    visible_to,
    with_details,
)
from careerpilot.matching.evidence import Answer, Evidence
from careerpilot.matching.person import Person, Places, places_of
from careerpilot.matching.score import POSSIBLE, STRONG, Ad, Fit, place_reason
from careerpilot.matching.service import AD_COLUMNS, ad_from
from careerpilot.matching.words import Strength, limit_label, points_of, strength
from careerpilot.profile.store import ProfileParts
from careerpilot.reading.blocks import parse_blocks, split_sections
from careerpilot.reading.roles import KINDS, ROLES, roles_in
from careerpilot.reading.skills import LINES_OF_WORK, catalog, find_skills, with_implied
from careerpilot.sources.locations import country_name

ROWS = 12
# With fewer jobs than this, a search also says what would bring up more.
ENOUGH = 5
# Someone with dozens of open jobs would otherwise fill the table alone.
ROWS_PER_EMPLOYER = 3
# How much better a job has to fit to come before one whose title is what was asked for.
_TITLE_COUNTS_FOR = 12
_AT_LEAST: dict[Strength, int] = {"strong": STRONG, "possible": POSSIBLE, "weak": 0}
_ANYWHERE = {"anywhere", "any", "everywhere", "worldwide", "global"}
_FILLER = re.compile(
    r"\b(?:jobs?|roles?|positions?|openings?|work|vacanc(?:y|ies)|new|open|in|the|a|an)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Wanted:
    """A search, in the words of whoever asks."""

    work: str | None = None
    skills: Sequence[str] = ()
    about: str | None = None
    # Empty for the person's own places.
    places: Sequence[str] = ()
    employers: Sequence[str] = ()
    without_finnish: bool = False
    remote_only: bool = False
    within_days: int | None = None
    at_least: Strength = "weak"
    newest_first: bool = False
    skip: int = 0


@dataclass(frozen=True)
class Found:
    """The jobs of one page, and how many there are in all."""

    rows: list[JobRow]
    counts: Mapping[Strength, int]
    total: int
    # Employers with more jobs than a page shows, and how many more.
    more_at: Mapping[str, int]
    # "2 in Tampere, 8 remote", when the search named places.
    where: str = ""
    # What would bring up more: {"with places Finland": 14}, when there are only a few.
    more_with: Mapping[str, int] = field(default_factory=dict)
    # What we couldn't make sense of in the search.
    notes: Sequence[str] = ()


async def find_jobs(session: AsyncSession, viewer: Viewer, wanted: Wanted) -> Found:
    notes: list[str] = []
    candidates = await _candidates(session, viewer, wanted)
    found = _those(candidates, viewer, wanted, notes)
    rows = [row for row, _ in found]
    if wanted.newest_first:
        rows.sort(key=lambda row: (row.listed_at, row.id), reverse=True)
    else:
        rows.sort(
            key=lambda row: (
                (row.score or 0) + (_TITLE_COUNTS_FOR if row.named else 0),
                row.listed_at,
                row.id,
            ),
            reverse=True,
        )
    page, more_at = _page(rows, wanted)
    full = {
        row[0].id: JobRow(*row)
        for row in await session.execute(
            select_jobs(viewer.user_id).where(Job.id.in_([row.id for row in page]))
        )
    }
    counts = Counter(strength(row.score) for row in rows if row.score is not None)
    return Found(
        rows=[full[row.id] for row in page if row.id in full],
        counts={name: counts.get(name, 0) for name in _AT_LEAST},
        total=len(rows),
        more_at=more_at,
        where=_where(wanted.places, Counter(why for _, why in found)),
        more_with=_more_with(candidates, viewer, wanted, len(rows)),
        notes=notes,
    )


def _those(
    candidates: Sequence[Any], viewer: Viewer, wanted: Wanted, notes: list[str]
) -> list[tuple[Any, str]]:
    """The jobs in the right place, new enough and good enough, and why the place is right."""
    in_place = _place_filter(viewer, wanted.places, notes)
    since = datetime.now(UTC) - timedelta(days=wanted.within_days or 100_000)
    least = _AT_LEAST[wanted.at_least] if viewer.matcher else 0
    return [
        (row, why)
        for row in candidates
        if row.listed_at >= since and (row.score or 0) >= least and (why := in_place(row))
    ]


def _more_with(
    candidates: Sequence[Any], viewer: Viewer, wanted: Wanted, total: int
) -> dict[str, int]:
    """What would bring up more jobs, in the words of the tool, and how many there'd be."""
    if total >= ENOUGH or wanted.skip:
        return {}
    looser: dict[str, dict[str, Any]] = {}
    if wanted.within_days:
        looser["without listed_within_days"] = {"within_days": None}
    if wanted.at_least != "weak" and viewer.matcher:
        looser["with at_least weak"] = {"at_least": "weak"}
    if places := _wider(wanted.places):
        wider = f"with places {', '.join(places)}"
        looser[wider] = {"places": places}
        if wanted.within_days:
            both = f"{wider} and without listed_within_days"
            looser[both] = {"places": places, "within_days": None}
    counts: dict[str, int] = {}
    for how, change in looser.items():
        count = len(_those(candidates, viewer, replace(wanted, **change), []))
        # Two changes at once have to bring more than either of them alone.
        if count > (max(counts.values(), default=total) if len(change) > 1 else total):
            counts[how] = count
    return counts


def _wider(places: Sequence[str]) -> list[str]:
    """The countries of these cities, or anywhere instead of the person's own places."""
    if not places:
        return ["anywhere"]
    return [country_name(code) for code in sorted(places_of(places).through_cities)]


async def _candidates(session: AsyncSession, viewer: Viewer, wanted: Wanted) -> Sequence[Any]:
    """Open jobs of the right kind, wherever they are and however well they fit."""
    named = false()
    conditions: list[ColumnElement[bool]] = [
        Job.closed_at.is_(None),
        TAKES_APPLICATIONS,
        visible_to(viewer.user_id),
        NOT_TURNED_DOWN,
        NOT_APPLIED_TO,
    ]
    if wanted.work and (work := _FILLER.sub(" ", wanted.work).strip()):
        named, anywhere = _work(work)
        conditions.append(or_(named, anywhere))
    for skill in wanted.skills:
        conditions.append(_asks_for(skill))
    if wanted.about:
        conditions.append(_mentions(wanted.about))
    if wanted.employers:
        conditions.append(at_companies(wanted.employers))
    else:
        skipped = await session.scalar(
            select(Preferences.excluded_companies).where(Preferences.user_id == viewer.user_id)
        )
        if skipped:
            conditions.append(or_(Job.added_by.is_not(None), not_(at_companies(skipped))))
    if wanted.without_finnish:
        conditions.append(
            func.coalesce(JobRequirements.finnish, "not_mentioned").not_in(("required", "likely"))
        )
    if wanted.remote_only:
        conditions.append(Job.work_mode == "remote")
    return (
        await session.execute(
            with_details(
                select(
                    *AD_COLUMNS,
                    Job.company_name,
                    Job.listed_at,
                    Match.score,
                    or_(Match.in_my_places, Job.added_by.is_not(None)).label("in_my_places"),
                    named.label("named"),
                ),
                viewer.user_id,
            ).where(*conditions)
        )
    ).all()


def _where(names: Sequence[str], counts: Mapping[str, int]) -> str:
    """A remote job turns up in a search for Tampere too, and people should know that it did."""
    near = counts.get("city", 0) + counts.get("country", 0)
    said = [
        f"{near} in {' or '.join(names)}" if near else f"none in {' or '.join(names)} itself",
        f"{counts['nearby']} close by" if counts.get("nearby") else "",
        f"{counts['remote']} remote" if counts.get("remote") else "",
    ]
    return ", ".join(filter(None, said)) if counts.get("nearby") or counts.get("remote") else ""


def _page(rows: list[Any], wanted: Wanted) -> tuple[list[Any], dict[str, int]]:
    """The rows to show, with only a few of each employer."""
    if wanted.employers:
        return rows[wanted.skip : wanted.skip + ROWS], {}
    shown: Counter[str] = Counter()
    kept: list[Any] = []
    left_out: Counter[str] = Counter()
    for row in rows:
        if shown[row.company_name] < ROWS_PER_EMPLOYER:
            shown[row.company_name] += 1
            kept.append(row)
        else:
            left_out[row.company_name] += 1
    page = kept[wanted.skip : wanted.skip + ROWS]
    on_page = {row.company_name for row in page}
    return page, {name: count for name, count in left_out.most_common(3) if name in on_page}


def _work(text: str) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    """Jobs whose title is this kind of work, and those whose ad asks for it."""
    roles = _roles(text)
    slugs = {match.skill.slug for match in find_skills(text)}
    title = func.to_tsvector("english", Job.title).op("@@")(search_query(text))
    named = or_(of_kinds(roles), title) if roles else title
    if slugs:
        # "Python developer" is backend work with Python in the ad.
        asked = and_(*(_has_skill(slug) for slug in slugs))
        return (and_(named, asked) if roles else named), asked
    if roles == ("backend",):
        return named, _has_skill("back-end-development")
    if roles:
        return named, false()
    return named, Job.search_vector.op("@@")(search_query(text))


def _roles(text: str) -> tuple[str, ...]:
    """ "Backend", "AI" and "data" name a kind of work without being a job title."""
    key = text.strip().lower()
    for kind, (label, roles) in KINDS.items():
        if key in (kind, label.lower()):
            return roles
    if found := roles_in(text) or roles_in(f"{text} engineer"):
        return found if found != ("software",) or "software" in key else ()
    return tuple(role for role, label in ROLES.items() if key == label.lower())


def _asks_for(skill: str) -> ColumnElement[bool]:
    slugs = [match.skill.slug for match in find_skills(skill)]
    return and_(*(_has_skill(slug) for slug in slugs)) if slugs else _mentions(skill)


def _has_skill(slug: str) -> ColumnElement[bool]:
    wanted = cast([slug], ARRAY(Text))
    return or_(
        JobRequirements.must_skills.op("@>")(wanted),
        JobRequirements.nice_skills.op("@>")(wanted),
        JobRequirements.mentioned_skills.op("@>")(wanted),
    )


def _mentions(text: str) -> ColumnElement[bool]:
    query = search_query(text)
    return or_(func.numnode(query) == 0, Job.search_vector.op("@@")(query))


def _place_filter(
    viewer: Viewer, names: Sequence[str], notes: list[str]
) -> Callable[[Any], str | None]:
    """Says why a job is in the right place, or nothing when it isn't."""
    named = [name for name in names if name.strip()]
    if not named:
        return lambda row: "theirs" if row.in_my_places is not False else None
    if any(name.strip().lower() in _ANYWHERE for name in named):
        return lambda row: "anywhere"
    places = places_of(named)
    if not places:
        notes.append(f"I don't know the place {', '.join(named)}, so these are from everywhere.")
        return lambda row: "anywhere"
    person = viewer.matcher.person if viewer.matcher else Person()
    # Remote work has to be open to someone there, wherever they live now.
    there = replace(person, places=places, home=Places())

    def reason(row: Any) -> str | None:
        why = place_reason(there, ad_from(row))
        return None if why in ("elsewhere", "unknown") else why

    return reason


# As text for the model

COLUMNS = "id | title | employer | place | listed | fit | must-haves you lack | note"


def table(found: Found, viewer: Viewer) -> str:
    lines = [COLUMNS]
    for row in found.rows:
        fit = viewer.fit(row)
        cells = [
            str(row.job.id),
            _short(row.job.title, 70),
            row.job.company_name,
            place_label(row.job),
            age_label(row.job.listed_at),
            str(fit.total) if fit else "?",
            ", ".join(lacking(row, viewer)) or "none",
            note(row, fit),
        ]
        lines.append(" | ".join(cell.replace("|", "/") for cell in cells).rstrip(" |"))
    for name, more in found.more_at.items():
        lines.append(f"{name} has {more} more. To see those, search with employers {name}.")
    if found.rows and all(is_old(row.job.listed_at) for row in found.rows):
        lines.append(f"None of these is new: the last {NEW_DAYS} days brought nothing like this.")
    return "\n".join([*found.notes, *lines])


def lacking(row: JobRow, viewer: Viewer, most: int = 3) -> list[str]:
    known = catalog().skills
    missing = [
        known[slug].name
        for slug in (row.found.must_skills if row.found else [])
        if slug in known and slug not in viewer.skills and slug not in LINES_OF_WORK
    ]
    return missing[:most]


def note(row: JobRow, fit: Fit | None) -> str:
    """What stands in the way, or what else to know about a job."""
    said: list[str] = []
    if fit and fit.limits:
        said.append(limit_label(fit.limits[0], fit))
    elif row.found and row.found.finnish == "plus":
        said.append("Finnish is a plus")
    if closing := closing_label(row, _today()):
        said.append(closing)
    if row.application:
        said.append("on their board already")
    return ", ".join(said)


def place_label(job: Job) -> str:
    where = ", ".join(job.cities[:2]) or ", ".join(country_name(code) for code in job.countries[:2])
    if not where and job.location_scope in ("europe", "global"):
        where = "Europe" if job.location_scope == "europe" else "anywhere"
    mode = {"remote": "remote", "hybrid": "hybrid"}.get(job.work_mode or "")
    return " ".join(filter(None, [where or "place unknown", mode and f"({mode})"]))


def _today() -> date:
    return datetime.now(UTC).date()


# "New" means this, for the agent and for what it may call new.
NEW_DAYS = 30


def is_old(when: datetime) -> bool:
    return (datetime.now(UTC) - when).days > NEW_DAYS


def age_label(when: datetime) -> str:
    days = (datetime.now(UTC) - when).days
    if days < 1:
        return "today"
    for size, name in ((365, "year"), (30, "month"), (7, "week"), (1, "day")):
        if days >= size * (2 if size == 7 else 1):
            count = days // size
            return f"{count} {name}{'s' if count > 1 else ''}"
    return f"{days} days"


def listed_label(job: Job) -> str:
    """ "Listed 5 months ago." """
    age = age_label(job.listed_at)
    return f"Listed {age if age == 'today' else f'{age} ago'}."


def _short(text: str, room: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= room else text[: room - 1].rsplit(" ", 1)[0] + "\u2026"


_MARKS = {"yes": "+", "partly": "~", "no": "-", None: "?"}
# Lines that rules can compare say more than "a team player", so only a few of those get in.
LINES, VAGUE_LINES, DUTIES = 7, 2, 3
# Ads mix what the company thinks of itself into what the work is.
_ABOUT_THEM = re.compile(
    r"^(?:we|our|at|as|join|this|~?\d|if)\b|^(?:title|department|location|reports to|team)\s*:|"
    r"\b(?:values?|believe|benefits?|culture|parental|"
    r"health ?care|salary|holidays?|team members|countries|founded|funding|mission|equal)\b",
    re.IGNORECASE,
)


async def read_jobs(session: AsyncSession, viewer: Viewer, ids: Iterable[int]) -> list[JobRow]:
    """These jobs, in the order asked for. Other people's are left out, and so are those that
    have closed, unless they're on the person's board."""
    wanted = list(dict.fromkeys(ids))
    rows = await session.execute(
        select_jobs(viewer.user_id).where(
            Job.id.in_(wanted), or_(Job.closed_at.is_(None), Application.id.is_not(None))
        )
    )
    by_id = {row[0].id: JobRow(*row) for row in rows}
    return [by_id[job_id] for job_id in wanted if job_id in by_id]


def describe(row: JobRow, viewer: Viewer, parts: ProfileParts) -> str:
    """What an ad asks for, and what the profile has for it."""
    job, found = row.job, row.found
    lines = [
        f"#{job.id} {job.title} at {job.company_name}. {place_label(job)}. {listed_label(job)}"
        + (" It has closed since." if job.closed_at else "")
    ]
    if found is None:
        return f"{lines[0]} We haven't read this ad yet."
    if closing := closing_label(row, _today()):
        lines[0] += f" {closing[0].upper()}{closing[1:]}."
    fit = viewer.fit(row)
    evidence: Evidence | None = None
    if fit and viewer.matcher:
        person = viewer.matcher.person
        points = points_of(person, fit)
        lines.append(
            f"Fit {fit.total} ({strength(fit.total)}): "
            + ", ".join(f"{part} {got}/{most}" for part, (got, most) in points.items())
        )
        if fit.limits:
            lines.append(f"Held down: {limit_label(fit.limits[0], fit)}")
        evidence = Evidence(person, parts)
    for name, asked, room in (("Must have", found.must, LINES), ("A plus", found.nice, 3)):
        answers = [
            (line, evidence.answer(line) if evidence else Answer(None, ())) for line in asked
        ]
        told = [answer for answer in answers if answer[1].met]
        shown = (told + [answer for answer in answers if not answer[1].met][:VAGUE_LINES])[:room]
        if shown:
            lines.append(f"{name}:")
        for line, answer in shown:
            lines.append(f"{_MARKS[answer.met]} {_line(line, found)}{_facts(answer)}")
        if len(asked) > len(shown):
            lines.append(f"and {len(asked) - len(shown)} more")
    if work := work_of(job, DUTIES):
        lines.append("The work: " + "; ".join(_short(text, 120).rstrip(".") for text in work))
    return "\n".join(lines)


def work_of(job: Job, most: int) -> list[str]:
    """What someone in this job does, in the ad's own lines."""
    blocks = [
        block
        for section in split_sections(parse_blocks(job.description_html))
        if section.kind == "duties"
        for block in section.blocks
        if len(block.text) > 25 and not _ABOUT_THEM.search(block.text)
    ]
    # Lists are about the work more often than paragraphs are.
    blocks.sort(key=lambda block: block.kind != "item")
    return [block.text for block in blocks[:most]]


def _line(line: Mapping[str, Any], found: JobRequirements) -> str:
    text: str = line["text"]
    return _short((found.english or {}).get("lines", {}).get(text, text), 150)


def _facts(answer: Answer) -> str:
    said = [
        f"{fact.label}: {_short(fact.text, 90)}" + (f" ({fact.where})" if fact.where else "")
        for fact in answer.facts[:2]
    ]
    return f" [you: {'; '.join(said)}]" if said else ""


# Skills worth learning


@dataclass(frozen=True)
class Gap:
    skill: str
    # Jobs that ask for it as a must, among those looked at.
    asked_by: int
    # How many more of them would be strong matches with it.
    opens: int


@dataclass(frozen=True)
class Gaps:
    """The skills someone lacks that would help most, and how many jobs that's based on."""

    skills: list[Gap]
    jobs: int
    # How many of those are strong matches now.
    strong: int
    notes: Sequence[str] = ()


async def find_gaps(
    session: AsyncSession, viewer: Viewer, work: str | None, places: Sequence[str], most: int = 8
) -> Gaps:
    assert viewer.matcher is not None
    notes: list[str] = []
    conditions = [
        Job.closed_at.is_(None),
        visible_to(viewer.user_id),
        NOT_TURNED_DOWN,
    ]
    if work and (text := _FILLER.sub(" ", work).strip()):
        named, anywhere = _work(text)
        conditions.append(or_(named, anywhere))
    rows = (
        await session.execute(
            with_details(
                select(
                    *AD_COLUMNS,
                    JobRequirements.must_skills,
                    Match.similarity,
                    or_(Match.in_my_places, Job.added_by.is_not(None)).label("in_my_places"),
                ),
                viewer.user_id,
            ).where(*conditions, JobRequirements.job_id.is_not(None))
        )
    ).all()
    in_place = _place_filter(viewer, places, notes)
    matcher = viewer.matcher
    ads: list[tuple[Ad, float | None, frozenset[str], int]] = []
    for row in rows:
        if not in_place(row):
            continue
        ad = ad_from(row)
        fit = matcher.fit(ad, row.similarity)
        # Learning a skill doesn't help with a job in another line of work.
        if not any(limit.certain and limit.name != "skills" for limit in fit.limits):
            missing = frozenset(row.must_skills) - viewer.skills
            ads.append((ad, row.similarity, missing, fit.total))
    counts = Counter(slug for *_, missing, _ in ads for slug in missing - LINES_OF_WORK)
    known = catalog().skills
    gaps: list[Gap] = []
    for slug, asked_by in counts.most_common(most * 2):
        if slug not in known:
            continue
        learned = replace(
            matcher,
            person=replace(matcher.person, skills=viewer.skills | with_implied({slug})),
        )
        opens = sum(
            learned.fit(ad, similarity).total >= STRONG
            for ad, similarity, missing, total in ads
            if slug in missing and total < STRONG
        )
        gaps.append(Gap(known[slug].name, asked_by, opens))
    gaps.sort(key=lambda gap: (gap.opens, gap.asked_by), reverse=True)
    strong = sum(total >= STRONG for *_, total in ads)
    return Gaps(gaps[:most], len(ads), strong, notes)
