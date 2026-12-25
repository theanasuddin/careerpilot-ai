"""What goes on paper, whichever program writes it: a CV or a letter, and whose it is."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date

from landswell.cv.document import Cv, CvSection, in_language
from landswell.cv.skills import best_of
from landswell.cv.wording import WORDINGS, PaperLanguage, Wording
from landswell.db.models import Profile
from landswell.documents.naming import FileNames, name_of_file
from landswell.letters.text import as_people_say
from landswell.reading.skills import group_of
from landswell.typeset.design import Design, Part
from landswell.typeset.ink import Ink
from landswell.typeset.points import ending_alike

_OTHER, _SPOKEN = "Other", "Languages"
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
    # The job and the employer it's for, if it's for one.
    job: str = ""
    company: str = ""

    @property
    def headline(self) -> str:
        return self.cv.headline.text

    @property
    def written(self) -> PaperLanguage:
        return self.cv.written

    @property
    def kind(self) -> str:
        return WORDINGS[self.written].cv


@dataclass(frozen=True)
class LetterPaper:
    text: str
    sender: Sender
    headline: str
    job: str
    company: str
    place: str
    on: date
    # What it's written in. The line above it and the date are in that language, too.
    written: PaperLanguage = "en"
    # Whether the CV comes behind it in the same file.
    with_cv: bool = False
    # Their signature, if they drew one.
    ink: Ink | None = None

    @property
    def words(self) -> Wording:
        return WORDINGS[self.written]

    @property
    def kind(self) -> str:
        return self.words.both if self.with_cv else self.words.letter

    @property
    def subject(self) -> str:
        return f"{self.words.application} {self.job}"

    @property
    def date(self) -> str:
        return self.words.day(self.on)

    @property
    def paragraphs(self) -> list[list[str]]:
        """With the lines of each. An empty line ends a paragraph, a single break doesn't."""
        return paragraphs(self.text)


@dataclass(frozen=True)
class DayLine:
    text: str
    # What stands in front of it in bold, and behind it in a quiet voice.
    lead: str = ""
    aside: str = ""


@dataclass(frozen=True)
class DayPart:
    heading: str
    lines: tuple[DayLine, ...]


@dataclass(frozen=True)
class DayPaper:
    """The page for the day of an interview. It's for the person, and nobody else gets it."""

    sender: Sender
    # "Technical interview"
    name: str
    job: str
    company: str
    # "Monday 28 December 2026, 13:00 to 14:00"
    when: str
    # An address, or "Microsoft Teams" with the link to the call behind it.
    place: str
    address: str
    # "28 December", for the file.
    day: str
    parts: tuple[DayPart, ...]
    written: PaperLanguage = "en"

    @property
    def kind(self) -> str:
        return "interview"

    @property
    def heading(self) -> str:
        return f"Interview at {as_people_say(self.company)}"


type Paper = CvPaper | LetterPaper
type Printable = Paper | DayPaper


def title_of(paper: Printable) -> str:
    """What stands at the top of the window that shows it: "Mira Lind, CV, Kaarnavene Labs"."""
    title = ", ".join(filter(None, (paper.sender.name, paper.kind, paper.company)))
    return title[0].upper() + title[1:]


def file_name(paper: Printable, says: FileNames) -> str:
    """Without its ending: "Mira-Lind-CV-Kaarnavene-Labs"."""
    if isinstance(paper, DayPaper):
        # Nobody has to see from the name whose it is.
        return name_of_file(paper.kind, as_people_say(paper.company), paper.day)
    job = paper.job if says == "job" else ""
    company = "" if says == "short" else as_people_say(paper.company)
    return name_of_file(paper.sender.name, paper.kind, job, company, written=paper.written)


@dataclass(frozen=True)
class Summary:
    heading: str
    # With the lines of each.
    paragraphs: list[list[str]]


@dataclass(frozen=True)
class Line:
    """Skills of one kind. With all of them in one list, the kind is empty."""

    kind: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class Skills:
    heading: str
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class Languages:
    heading: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class Own:
    """What someone added under a heading of their own."""

    heading: str
    lines: tuple[str, ...]


type CvPart = Summary | Skills | CvSection | Languages | Own


def sender_of(profile: Profile) -> Sender:
    return Sender(
        name=profile.full_name or "",
        place=", ".join(filter(None, [profile.city, profile.country])),
        phone=profile.phone or "",
        email=profile.email or "",
        links=tuple(profile.links),
    )


def words_of(paper: Printable, design: Design) -> Wording:
    if isinstance(paper, CvPaper):
        return in_words_of(paper.cv, design).words
    return WORDINGS[paper.written]


def whose_page(paper: Printable, design: Design) -> str:
    """ "Mira Lind, page", for the foot of every page but the first."""
    name, page = paper.sender.name, words_of(paper, design).page
    return f"{name}, {page}" if name else page.capitalize()


def in_words_of(cv: Cv, design: Design) -> Cv:
    """The CV with the headings that someone wants: in another language than the rest, or with
    other words."""
    return in_language(cv, design.language or cv.written, design.called)


def parts_of(cv: Cv, design: Design) -> Iterator[CvPart]:
    """What comes below the top, in the order someone wants it in. The summary is the first."""
    cv = in_words_of(cv, design)
    if said := paragraphs(cv.summary.text):
        yield Summary(cv.headings["summary"], said)
    skills = best_of(cv, design.most_skills)
    by_kind = design.skills_by_kind and bool(skills)
    lines = _by_kind(skills, cv) if by_kind else (Line("", skills),) if skills else ()
    parts: dict[Part, Sequence[CvPart]] = {
        "skills": [Skills(cv.headings["skills"], lines)] if lines else [],
        **{section.kind: [section] for section in ending_alike(cv.sections)},
        "languages": [_spoken(cv)] if cv.languages and not by_kind else [],
        "own": [Own(own.heading, own.lines) for own in cv.own_sections],
    }
    usual: list[Part] = ["skills", *(each.kind for each in cv.sections), "languages", "own"]
    for part in design.order or usual:
        yield from parts.get(part, ())


def _spoken(cv: Cv) -> Languages:
    """Finnish and Swedish write them small, but a line begins with a capital."""
    first, *others = cv.languages
    return Languages(cv.headings["languages"], (first[:1].upper() + first[1:], *others))


def _by_kind(skills: Sequence[str], cv: Cv) -> tuple[Line, ...]:
    kinds: dict[str, list[str]] = {}
    for skill in skills:
        kinds.setdefault(group_of(skill) or _OTHER, []).append(skill)
    lonely = [kind for kind, names in kinds.items() if len(names) == 1]
    if len(lonely) >= _LONELY:
        others = [skill for kind in lonely if kind != _OTHER for skill in kinds.pop(kind)]
        kinds[_OTHER] = others + kinds.get(_OTHER, [])
    # What doesn't belong anywhere goes last, and the languages people speak close the list.
    kinds[_OTHER] = kinds.pop(_OTHER, [])
    kinds[_SPOKEN] = list(cv.languages)
    return tuple(Line(cv.words.kind(kind), tuple(names)) for kind, names in kinds.items() if names)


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
