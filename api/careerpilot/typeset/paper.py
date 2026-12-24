"""What goes on paper, whichever program writes it: a CV or a letter, and whose it is."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date

from careerpilot.cv.document import Cv, CvSection
from careerpilot.cv.skills import best_of
from careerpilot.db.models import Profile
from careerpilot.reading.skills import skill_named
from careerpilot.typeset.design import Design
from careerpilot.typeset.ink import Ink
from careerpilot.typeset.points import ending_alike

# Kinds of skills that have a longer name in the catalog.
_KINDS = {
    "Programming languages": "Programming",
    "AI and machine learning": "AI and ML",
    "Embedded and hardware": "Embedded",
}
_OTHER = "Other"
# With so many kinds that have only one skill, they share a line.
_LONELY = 3


@dataclass(frozen=True)
class Sender:
    """What stands at the top: a name, and how to reach the person."""

    name: str
    place: str
    phone: str
    email: str
    links: tuple[str, ...]

    @property
    def ways(self) -> list[tuple[str, str]]:
        """All but the links, each with the address behind it. A place has none."""
        ways = [
            (self.place, ""),
            (self.phone, f"tel:{re.sub(r'[^\d+]', '', self.phone)}"),
            (self.email, f"mailto:{self.email}"),
        ]
        return [way for way in ways if way[0]]


@dataclass(frozen=True)
class CvPaper:
    cv: Cv
    sender: Sender
    # The employer it's for, if it's for one.
    company: str = ""

    @property
    def headline(self) -> str:
        return self.cv.headline.text

    @property
    def title(self) -> str:
        return ", ".join(filter(None, [self.sender.name, "CV", self.company]))


@dataclass(frozen=True)
class LetterPaper:
    text: str
    sender: Sender
    headline: str
    job: str
    company: str
    place: str
    on: date
    # With the CV behind it in the same file, it's an application.
    called: str = "cover letter"
    # Their signature, if they drew one.
    ink: Ink | None = None

    @property
    def title(self) -> str:
        return ", ".join(filter(None, [self.sender.name, self.called, self.company]))

    @property
    def date(self) -> str:
        return f"{self.on.day} {self.on:%B %Y}"

    @property
    def paragraphs(self) -> list[list[str]]:
        """With the lines of each. An empty line ends a paragraph, a single break doesn't."""
        return paragraphs(self.text)


type Paper = CvPaper | LetterPaper


@dataclass(frozen=True)
class Line:
    """Skills of one kind. With all of them in one list, the kind is empty."""

    kind: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class Skills:
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class Languages:
    names: tuple[str, ...]


def sender_of(profile: Profile) -> Sender:
    return Sender(
        name=profile.full_name or "",
        place=", ".join(filter(None, [profile.city, profile.country])),
        phone=profile.phone or "",
        email=profile.email or "",
        links=tuple(profile.links),
    )


def parts_of(cv: Cv, design: Design) -> Iterator[Skills | CvSection | Languages]:
    """What comes after the summary, in the order someone wants it in."""
    skills = best_of(cv, design.most_skills)
    by_kind = design.skills_by_kind and bool(skills)
    lines = _by_kind(skills, cv.languages) if by_kind else (Line("", skills),) if skills else ()
    parts = {
        "skills": Skills(lines) if lines else None,
        **{section.kind: section for section in ending_alike(cv.sections)},
        "languages": Languages(cv.languages) if cv.languages and not by_kind else None,
    }
    order = design.order or ("skills", *(section.kind for section in cv.sections), "languages")
    for part in order:
        if found := parts.get(part):
            yield found


def _by_kind(skills: Sequence[str], languages: Sequence[str]) -> tuple[Line, ...]:
    kinds: dict[str, list[str]] = {}
    for skill in skills:
        kinds.setdefault(_kind_of(skill), []).append(skill)
    lonely = [kind for kind, names in kinds.items() if len(names) == 1]
    if len(lonely) >= _LONELY:
        others = [skill for kind in lonely if kind != _OTHER for skill in kinds.pop(kind)]
        kinds[_OTHER] = others + kinds.get(_OTHER, [])
    # What doesn't belong anywhere goes last, and the languages people speak close the list.
    kinds[_OTHER] = kinds.pop(_OTHER, [])
    kinds["Languages"] = list(languages)
    return tuple(Line(kind, tuple(names)) for kind, names in kinds.items() if names)


def _kind_of(skill: str) -> str:
    known = skill_named(skill)
    return _KINDS.get(known.group, known.group) if known else _OTHER


def takes_a_line_each(section: CvSection) -> bool:
    """Certificates and talks, when there's nothing more to say about any of them."""
    said = any(entry.lines or entry.url for entry in section.entries)
    return section.kind in ("certificate", "publication") and not said


def takes_two_lines(section: CvSection) -> bool:
    """Jobs and studies, with where it was below what it was. The rest says that beside it."""
    return section.kind in ("experience", "education")


def sentence(point: str) -> str:
    """A point that another one can follow in the same line."""
    return point if re.search(r"[.!?\u2026][\"'\u201d\u2019)]*$", point) else f"{point}."


def paragraphs(text: str) -> list[list[str]]:
    found = [
        [line.strip() for line in paragraph.splitlines() if line.strip()]
        for paragraph in re.split(r"\n\s*\n", text)
    ]
    return [lines for lines in found if lines]


def roles_in(headline: str) -> list[str]:
    """ "Data engineer | Team lead" """
    return re.split(r"\s+[|\u2022\u00b7]\s+", headline)


def bare(link: str) -> str:
    """A web address the way people write it: "github.com/mira"."""
    return re.sub(r"^https?://(?:www\.)?|/$", "", link, flags=re.IGNORECASE)
