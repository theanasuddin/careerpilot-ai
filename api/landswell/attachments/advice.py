"""What goes out with an application, in which order, and what's better left at home.

Most employers want a letter and a CV: of 1,403 ads, some twenty asked for anything else by name. In
Finland certificates are for the interview, as Job Market Finland and Duunitori say. In Germany they
belong to a complete application, work certificates first, and ten pages in all are enough
(Karrierebibel). So only what the ad asks for, what's usual there, and what proves something that
the ad can't do without is suggested.
"""

import re
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from landswell.attachments.asked import Ask, Asked, Wanted
from landswell.attachments.kinds import AttachmentKind, Called, joined, label
from landswell.attachments.recognise import language_tested, level_of_degree
from landswell.db.models import Attachment
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.reading.skills import find_skills, with_implied
from landswell.sources.text import fold

# In the order they go out, and how many of each are enough.
AT_MOST: Mapping[AttachmentKind, int] = {
    "work_certificate": 3,
    "diploma": 1,
    "transcript": 1,
    "reference": 2,
    "language": 2,
    "certificate": 3,
    "work_sample": 3,
    "other": 1,
}
# What answers each thing that an ad can ask for.
_ANSWERS: Mapping[Wanted, tuple[AttachmentKind, ...]] = {
    "work_sample": ("work_sample",),
    "transcript": ("transcript",),
    "diploma": ("diploma",),
    "work_certificate": ("work_certificate",),
    "certificate": ("work_certificate", "diploma", "certificate"),
    "reference": ("reference",),
}
# Where a complete application has certificates in it
_WITH_CERTIFICATES = frozenset({"DE", "AT", "CH"})
_USUAL_THERE: Collection[AttachmentKind] = ("work_certificate", "diploma")
_A_CERTIFICATION = re.compile(r"certif|sertifi|zertifi", re.IGNORECASE)

MOST_PAGES = 10
# Many forms and mailboxes stop here.
MOST_BYTES = 5_000_000


@dataclass(frozen=True)
class Job:
    """What of a job counts here."""

    countries: Collection[str]
    # The language of its ad
    language: str | None
    must: Sequence[Mapping[str, Any]] = ()
    languages: Sequence[Mapping[str, Any]] = ()

    @property
    def wants_certificates(self) -> bool:
        there = set(self.countries)
        return bool(there & _WITH_CERTIFICATES) and "FI" not in there


@dataclass(frozen=True)
class Said:
    """What we'd do with one document, and why."""

    paper: Attachment
    suggested: bool
    why: str


@dataclass(frozen=True)
class Missing:
    """Something the ad asks for that isn't here."""

    what: Wanted
    line: str
    optional: bool
    how: str


def called(paper: Attachment) -> Called:
    return Called(
        paper.kind,  # type: ignore[arg-type]
        title=paper.title,
        issuer=paper.issuer,
        issued_on=paper.issued_on,
    )


def sorted_out(asked: Asked, job: Job, papers: Collection[Attachment]) -> list[Said]:
    """All of them, in the order in which they'd go out."""
    wanted: dict[str, Ask] = {}
    for ask in asked.documents:
        for kind in _ANSWERS.get(ask.what, ()):
            wanted.setdefault(kind, ask)
    seen: Counter[str] = Counter()
    result: list[Said] = []
    for paper in in_order(papers):
        seen[paper.kind] += 1
        enough = seen[paper.kind] > AT_MOST[paper.kind]  # type: ignore[index]
        ask = wanted.get(paper.kind)
        if ask and enough:
            said = Said(paper, False, "The ones above it say more, and nobody reads them all.")
        elif ask:
            why = "The ad says you can add it." if ask.optional else "The ad asks for it."
            said = Said(paper, True, why)
        elif why := _proves(paper, job):
            said = Said(paper, True, why)
        elif job.wants_certificates and paper.kind in _USUAL_THERE:
            why = "It's an older one, and the newer ones say more."
            said = Said(paper, not enough, why if enough else _usual_there(job))
        else:
            said = Said(paper, False, _WHY_NOT.get(paper.kind, _LATER))
        result.append(said)
    return result


def in_order(papers: Collection[Attachment]) -> list[Attachment]:
    """Work certificates first, then studies, and the newest of each kind in front."""
    kinds = list(AT_MOST)
    newest = sorted(papers, key=lambda paper: paper.issued_on or "", reverse=True)
    # A master's degree says more than a course certificate from last week.
    degrees = sorted(
        newest,
        key=lambda paper: level_of_degree(paper.title or "") if paper.kind == "diploma" else 0,
        reverse=True,
    )
    return sorted(degrees, key=lambda paper: kinds.index(paper.kind))  # type: ignore[arg-type]


def to_take_along(papers: Collection[Attachment]) -> list[Attachment]:
    """What to have on paper at an interview, whatever went out with the application."""
    seen: Counter[str] = Counter()
    result: list[Attachment] = []
    for paper in in_order(papers):
        seen[paper.kind] += 1
        # Nobody knows yet what the others are.
        if paper.kind != "other" and seen[paper.kind] <= AT_MOST[paper.kind]:  # type: ignore[index]
            result.append(paper)
    return result


_LATER = "The ad doesn't ask for it. Have it with you at the interview."
_WHY_NOT: Mapping[str, str] = {
    "work_sample": "The ad doesn't ask for it. A link on your CV does the same.",
    "reference": "The ad doesn't ask for it. Offer it when you talk.",
    "other": "Say what it is, and we can tell whether it helps.",
}


def _usual_there(job: Job) -> str:
    names = {"DE": "Germany", "AT": "Austria", "CH": "Switzerland"}
    there = [name for code, name in names.items() if code in job.countries]
    return f"Employers in {joined(there)} expect it."


def _proves(paper: Attachment, job: Job) -> str | None:
    """Why it helps, when it shows something that the ad can't do without."""
    text = "\n".join(filter(None, (paper.title, paper.plain_text)))
    if paper.kind == "language":
        code = language_tested(text)
        needed = any(
            each.get("code") == code and each.get("need") == "required" for each in job.languages
        )
        # Whoever reads a letter in English needs no paper about it.
        if code and code != "en" and needed:
            return f"The ad asks for {LANGUAGE_NAMES[code]}, and this shows yours."
    if paper.kind == "certificate" and paper.title:
        shown = {found.skill.slug for found in find_skills(paper.title)}
        for line in job.must:
            words = str(line.get("text", ""))
            asks = {found.skill.slug for found in find_skills(words)}
            if _A_CERTIFICATION.search(words) and with_implied(shown) & asks:
                return "The ad asks for this certification."
    return None


# What isn't there

_AT_HOME_IN_FINLAND = (
    "My Studyinfo (opintopolku.fi) gives you a link to your studies in Finland that anyone can "
    "open, and your university's own system has them as a PDF."
)
_HOW: Mapping[Wanted, str] = {
    "transcript": "Your university's study office or its online system can give you one.",
    "diploma": "Take a photo of each page of yours and add them here.",
    "work_certificate": "Ask the employer you worked for. In Finland you can do that for ten years "
    "after you left.",
    "certificate": "Add the ones that show what this ad asks for.",
    "reference": "Ask someone you've worked with. On your profile, their name and number can go "
    "under a heading of their own.",
    "work_sample": "Put a link to your work on your profile, or add a sample here.",
}


def missing(
    asked: Asked,
    papers: Collection[Attachment],
    *,
    in_finland: bool,
    links: Sequence[str],
    headings: Sequence[str],
) -> list[Missing]:
    """`links` and `headings` are on their CV, and can answer a question for a portfolio or for
    references. More of it helps then, but nothing is missing."""
    kinds = {paper.kind for paper in papers}
    named = any(re.search(r"referen|suosittel", fold(heading)) for heading in headings)
    result: list[Missing] = []
    for ask in asked.documents:
        answers = _ANSWERS.get(ask.what)
        if answers is None or kinds & set(answers):
            continue
        optional = ask.optional
        how = _AT_HOME_IN_FINLAND if ask.what == "transcript" and in_finland else _HOW[ask.what]
        if ask.what == "work_sample" and links:
            optional, how = True, "The links on your CV show some already."
        elif ask.what == "reference" and named:
            optional, how = True, "Your CV names some already."
        result.append(Missing(ask.what, ask.line, optional, how))
    return result


# What to look at before it goes out


def warnings(chosen: Sequence[Attachment], *, one_file: bool) -> list[str]:
    result: list[str] = []
    pages = sum(paper.pages for paper in chosen)
    if pages > MOST_PAGES:
        result.append(
            f"The attachments have {pages} pages. Ten are enough for most people who read them."
        )
    size = sum(paper.covered_bytes or paper.size_bytes for paper in chosen)
    if size > MOST_BYTES:
        result.append(
            f"Together they have {size / 1_000_000:.1f} MB. Many forms and mailboxes stop at "
            f"{MOST_BYTES // 1_000_000} MB."
        )
    signed = [label(called(paper)) for paper in chosen if paper.signed]
    if signed and one_file:
        result.append(
            f"{joined(signed)} {'has' if len(signed) == 1 else 'have'} a digital signature, which "
            "gets lost in one PDF. Send it as a file of its own, if it matters."
        )
    return result
