"""What a letter may draw on: the ad and the profile, line by line.

A model gets a selection of both as numbered lines. The checks get everything, so a sentence
isn't in doubt because of a line that was left out.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from functools import cached_property
from urllib.parse import urlsplit

from sqlalchemy.ext.asyncio import AsyncSession

from landswell.cv.document import is_on_cv
from landswell.cv.wording import Called, PaperLanguage
from landswell.db.models import (
    Application,
    Job,
    JobRequirements,
    Preferences,
    Profile,
    ProfileItem,
)
from landswell.documents.redact import redact
from landswell.letters.claims import Entry, Grounds
from landswell.letters.plan import gap_in
from landswell.letters.stories import stories_of, that_fits
from landswell.letters.text import names_of
from landswell.llm.grounding import Line
from landswell.matching.evidence import Evidence
from landswell.matching.explain import duties_of, in_english, profile_lines, that_fit, time_of
from landswell.matching.person import Person, describe_person, months_of
from landswell.profile.store import ProfileParts, read_parts
from landswell.reading.blocks import Section, parse_blocks, split_sections
from landswell.sources.text import fold
from landswell.voice.spelling import Spelling, spelling_of
from landswell.voice.store import read_writing
from landswell.voice.suggest import Suggestion, suggested
from landswell.voice.voice import Voice, VoiceName
from landswell.voice.writing import Writing

MAX_AD, MAX_PROFILE = 5_000, 6_000
ABOUT_LINES, DUTY_LINES = 3, 8
MUST = "Must have"
# Headings above the part of an ad that says who the employer is.
_ABOUT = re.compile(
    r"^about (?!you\b|your\b)|who (?:we are|are we)|what we do|^the (?:team|company)\b|"
    r"\bour (?:mission|story|product|team)\b|why this role|why we"
)
# How many years ago something ended that has no date.
UNDATED = 2.0
# A project's title is a name for it when it's short.
MAX_NAME_WORDS = 5
_SITES = {
    "github.com": "GitHub", "gitlab.com": "GitLab", "linkedin.com": "LinkedIn",
    "kaggle.com": "Kaggle", "huggingface.co": "Hugging Face", "medium.com": "Medium",
    "stackoverflow.com": "Stack Overflow",
}  # fmt: skip


@dataclass(frozen=True)
class BothSides:
    """The job and the person as they are now."""

    job: Job
    found: JobRequirements
    person: Person
    profile: Profile
    parts: ProfileParts
    # How many pages and skills their CV may have, and what its headings are in and say, when
    # they've said so.
    pages: int | None = None
    most_skills: int | None = None
    language: PaperLanguage | None = None
    called: Called | None = None
    # How they write, and how they want it to sound.
    writing: Writing = field(default_factory=Writing)

    @cached_property
    def grounds(self) -> Grounds:
        return grounds_of(self.job, self.found, self.person, self.profile, self.parts)

    @cached_property
    def suits(self) -> Suggestion:
        """The tone that goes with the ad."""
        job = self.job
        return suggested(job.title, job.company_name, job.description_text, job.language)

    def voice(self, name: VoiceName | None = None) -> Voice:
        """A tone the way this person wants it. Without a name, it's what a new text gets."""
        return self.writing.voice(name or self.writing.tone_for(self.suits), self._spelling)

    def _spelling(self) -> Spelling | None:
        """The ad's, because a letter that goes to Boston doesn't need two spellings."""
        return spelling_of(self.job.description_text)


async def read_both_sides(session: AsyncSession, application: Application) -> BothSides:
    job = await session.get_one(Job, application.job_id)
    found = await session.get(JobRequirements, application.job_id)
    profile = await session.get_one(Profile, application.user_id)
    preferences = await session.get_one(Preferences, application.user_id)
    parts = await read_parts(session, application.user_id)
    person = describe_person(profile, parts, preferences)
    design = preferences.document_design
    return BothSides(
        job, found or JobRequirements(must=[], nice=[]), person, profile, parts,
        pages=design.get("pages"), most_skills=design.get("most_skills"),
        language=design.get("language"), called=design.get("called"),
        writing=await read_writing(session, preferences),
    )  # fmt: skip


def grounds_of(
    job: Job,
    found: JobRequirements,
    person: Person,
    profile: Profile,
    parts: ProfileParts,
    today: date | None = None,
) -> Grounds:
    sections = split_sections(parse_blocks(job.description_html))
    selected = [*_about_job(job, found), *_about_employer(sections), *_asked_for(job, found)]
    known = [*_about_person(profile), *profile_lines(person, parts)]
    evidence = Evidence(person, parts)
    missing = {in_english(line, found) for line in found.must if evidence.answer(line).met == "no"}
    ad = that_fit(selected, MAX_AD)
    stories = stories_of(profile.stories or ())
    told = that_fits(stories, ad)
    return Grounds(
        ad=ad,
        whole_ad=tuple(_whole_ad(job, found, sections)),
        profile=that_fit([*(told.lines if told else ()), *known], MAX_PROFILE),
        whole_profile=(
            *known,
            *(line for story in stories for line in story.lines),
            *_own_sections(profile),
        ),
        stories=stories,
        told=(told,) if told else (),
        missing=tuple(line for line in ad if line.where == MUST and line.text in missing),
        gap=gap_in(found.must, person.skills, ad),
        skills=person.skills,
        asked=frozenset([*(found.must_skills or ()), *(found.nice_skills or ())]),
        languages=person.languages,
        entries=tuple(_entry(item, today or date.today()) for item in parts.items),
        years=person.years,
        company=job.company_name,
    )


# The ad


def _about_job(job: Job, found: JobRequirements) -> Iterable[Line]:
    title = (found.english or {}).get("title") or job.title
    where = f" in {job.location_text}" if job.location_text else ""
    yield Line(f"{title} at {job.company_name}{where}")
    if summary := (found.english or {}).get("summary"):
        yield Line(summary, "In short")


def _about_employer(sections: Sequence[Section]) -> Iterable[Line]:
    """The first lines on who they are, from the parts before the list of requirements."""
    left = ABOUT_LINES
    for section in sections:
        if section.kind == "must" or not left:
            return
        heading = fold(section.heading)
        if section.kind != "other" or (heading and not _ABOUT.search(heading)):
            continue
        for block in section.blocks[:left]:
            if block.kind == "paragraph" and len(block.text) > 40:
                yield Line(block.text, "The employer")
                left -= 1


def _asked_for(job: Job, found: JobRequirements) -> Iterable[Line]:
    for text in duties_of(job, DUTY_LINES)[:DUTY_LINES]:
        yield Line(text, "The work")
    for name, lines in ((MUST, found.must), ("A plus", found.nice)):
        for line in lines:
            yield Line(in_english(line, found), name)


def _whole_ad(job: Job, found: JobRequirements, sections: Sequence[Section]) -> Iterable[Line]:
    yield from _about_job(job, found)
    yield Line(", ".join(filter(None, [job.title, job.department, *job.cities, *job.countries])))
    for section in sections:
        if section.heading:
            yield Line(section.heading)
        for block in section.blocks:
            yield Line(block.text)
    for text in (found.english or {}).get("lines", {}).values():
        yield Line(text)


# The person


def _about_person(profile: Profile) -> Iterable[Line]:
    if place := ", ".join(filter(None, [profile.city, profile.country])):
        yield Line(place, "Lives in")
    for text in redact([profile.headline or "", *(profile.summary or "").splitlines()]):
        if text.strip():
            yield Line(text.strip(), "In their own words")
    sites = {urlsplit(link if "//" in link else f"//{link}").netloc for link in profile.links}
    named = [name for host, name in _SITES.items() if any(site.endswith(host) for site in sites)]
    if named:
        yield Line(", ".join(named), "Has a page on")


def _own_sections(profile: Profile) -> Iterable[Line]:
    """Interests and the like. No model gets these, but what someone writes about them is true."""
    for own in profile.own_sections or ():
        for text in redact(list(own["lines"])):
            yield Line(text, own["heading"])


def _entry(item: ProfileItem, today: date) -> Entry:
    place = (item.organization or "").split(",")[0].strip()
    names = names_of(place)
    if item.kind in ("project", "publication") and len(item.title.split()) <= MAX_NAME_WORDS:
        names.append(item.title)
    lines = [item.title, *redact(list(item.highlights))]
    start, end = months_of(item, today)
    now = today.year * 12 + today.month
    return Entry(
        name=", ".join(filter(None, [item.title, place])),
        known_as=tuple(names),
        lines=tuple(Line(text) for text in lines),
        years=(end - start) / 12 if item.kind == "experience" else 0.0,
        title=item.title,
        place=place,
        kind=item.kind,
        when=time_of(item),
        began=(now - start) / 12 if start else UNDATED,
        ended=(now - end) / 12 if end else UNDATED,
        on_cv=is_on_cv(item),
    )
