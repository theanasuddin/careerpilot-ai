"""How well the checks read letters.

Each letter in `data/letters` goes from one of the made-up people in `data/people` to one of the
made-up ads. Every sentence is marked by hand: some are made up, the way models do it, some are
worn out, and the rest are fine and should be left alone.
"""

import tomllib
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from pathlib import Path

from careerpilot.db.models import (
    JobRequirements,
    Preferences,
    Profile,
    ProfileItem,
    ProfileLanguage,
    ProfileSkill,
)
from careerpilot.jobs.reading import read_ad
from careerpilot.letters.claims import Grounds
from careerpilot.letters.review import Sentence, review
from careerpilot.letters.sources import grounds_of
from careerpilot.matching.person import describe_person
from careerpilot.profile.shapes import ProfileItemIn, tidy_skills
from careerpilot.profile.store import ProfileParts
from evals.ads import ADS, read_ad_file

LETTERS = Path(__file__).parent / "data" / "letters"
PEOPLE = Path(__file__).parent / "data" / "people"
# The day they're all written, because the years on a profile are counted up to it.
TODAY = date(2026, 12, 15)


@dataclass(frozen=True)
class Checked:
    """A sentence, what we know about it and what the checks said."""

    text: str
    # What's wrong with it, when nothing on the profile or in the ad backs it up.
    made_up: str | None
    # Whether it's a phrase from every other letter.
    worn: bool
    found: Sentence

    @property
    def fine(self) -> bool:
        return not self.made_up and not self.worn

    @property
    def doubted(self) -> bool:
        return bool(self.found.doubts)

    @property
    def called_worn(self) -> bool:
        return bool(self.found.habits)

    @property
    def says(self) -> str:
        return " ".join(self.found.doubts)


@dataclass(frozen=True)
class Letter:
    name: str
    person: str
    ad: str
    paragraphs: tuple[tuple[dict[str, str | bool], ...], ...]

    @cached_property
    def sentences(self) -> list[Checked]:
        text = "\n\n".join(
            " ".join(str(each["says"]) for each in paragraph) for paragraph in self.paragraphs
        )
        found = review(text, _grounds(self.person, self.ad)).sentences
        given = [each for paragraph in self.paragraphs for each in paragraph]
        if [each.text for each in found] != [each["says"] for each in given]:
            raise ValueError(f"{self.name} doesn't come apart into the sentences it's made of")
        return [
            Checked(one.text, str(each.get("made_up") or "") or None, bool(each.get("worn")), one)
            for one, each in zip(found, given, strict=True)
        ]


def read_letters() -> list[Letter]:
    letters: list[Letter] = []
    for path in sorted(LETTERS.glob("*.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        paragraphs = tuple(tuple(paragraph) for paragraph in data["paragraphs"])
        letters.append(Letter(path.stem, data["person"], data["ad"], paragraphs))
    return letters


def _grounds(person: str, ad: str) -> Grounds:
    """What the app would hold the letter to."""
    job = read_ad_file(ADS / f"{ad}.toml").job
    profile, parts, preferences = _read_person(PEOPLE / f"{person}.toml")
    described = describe_person(profile, parts, preferences, TODAY)
    return grounds_of(job, JobRequirements(**read_ad(job)), described, profile, parts, TODAY)


def _read_person(path: Path) -> tuple[Profile, ProfileParts, Preferences]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    items = [
        ProfileItem(kind=kind, position=position, **ProfileItemIn(**item).model_dump())
        for kind in ("experience", "project", "education")
        for position, item in enumerate(data.get(kind, []))
    ]
    skills = [ProfileSkill(slug=slug, name=name) for slug, name in tidy_skills(data["skills"])]
    languages = [
        ProfileLanguage(code=code, level=level) for code, level in data["languages"].items()
    ]
    profile = Profile(
        headline=data["headline"], summary=data["summary"], city=data["city"],
        country=data["country"], links=[],
    )  # fmt: skip
    preferences = Preferences(job_titles=[], locations=[], work_modes=[], employment_types=[])
    return profile, ProfileParts(items, skills, languages), preferences
