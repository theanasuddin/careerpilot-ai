"""The kinds of documents someone can keep here, and what each is called.

A file goes to an employer under a name that says whose it is, what it is and where it's from:
"Mira-Lind-Work-Certificate-Saunavuoro.pdf".
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Literal, get_args

from landswell.cv.wording import PaperLanguage
from landswell.documents.naming import name_of_file
from landswell.letters.text import as_people_say

AttachmentKind = Literal[
    "work_certificate",
    "diploma",
    "transcript",
    "certificate",
    "language",
    "reference",
    "work_sample",
    "other",
]
KINDS: tuple[AttachmentKind, ...] = get_args(AttachmentKind)

WORDS: dict[AttachmentKind, dict[PaperLanguage, str]] = {
    "work_certificate": {
        "en": "Work certificate",
        "fi": "Työtodistus",
        "sv": "Arbetsintyg",
        "de": "Arbeitszeugnis",
    },
    "diploma": {
        "en": "Degree certificate",
        "fi": "Tutkintotodistus",
        "sv": "Examensbevis",
        "de": "Abschlusszeugnis",
    },
    "transcript": {
        "en": "Transcript of records",
        "fi": "Opintosuoritusote",
        "sv": "Studieutdrag",
        "de": "Notenspiegel",
    },
    "certificate": {"en": "Certificate", "fi": "Todistus", "sv": "Intyg", "de": "Zertifikat"},
    "language": {
        "en": "Language certificate",
        "fi": "Kielitodistus",
        "sv": "Språkintyg",
        "de": "Sprachzertifikat",
    },
    "reference": {
        "en": "Reference letter",
        "fi": "Suosituskirje",
        "sv": "Rekommendationsbrev",
        "de": "Empfehlungsschreiben",
    },
    "work_sample": {
        "en": "Work sample",
        "fi": "Työnäyte",
        "sv": "Arbetsprov",
        "de": "Arbeitsprobe",
    },
    "other": {"en": "Document", "fi": "Asiakirja", "sv": "Dokument", "de": "Dokument"},
}
# Who it's from says more than what it's about: people had one job there, and the employer reads
# the title on the page anyway.
_BY_ISSUER: Collection[AttachmentKind] = ("work_certificate", "transcript", "reference")


@dataclass(frozen=True)
class Called:
    """What someone's document is, as far as a name needs to know."""

    kind: AttachmentKind
    title: str | None = None
    issuer: str | None = None
    issued_on: str | None = None


def joined(names: Sequence[str]) -> str:
    """ "Germany, Austria and Switzerland"."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def says_what(called: Called) -> str | None:
    """What sets it apart from others of its kind: "Saunavuoro", "MSc Computer Science"."""
    issuer = as_people_say(called.issuer) if called.issuer else None
    return (issuer or called.title) if called.kind in _BY_ISSUER else (called.title or issuer)


def label(called: Called, written: PaperLanguage = "en") -> str:
    """ "Work certificate, Saunavuoro"."""
    word, what = WORDS[called.kind][written], says_what(called)
    return f"{word}, {what}" if what else word


def file_names(
    person: str, documents: Collection[Called], written: PaperLanguage = "en"
) -> list[str]:
    """One for each, without its ending, and no two the same."""
    names: list[str] = []
    for each in documents:
        word, what = WORDS[each.kind][written], says_what(each) or ""
        name = name_of_file(person, word, what, written=written)
        year = (each.issued_on or "")[:4]
        others = [name_of_file(name, year)] if year else []
        others += [f"{name}-{number}" for number in range(2, len(documents) + 2)]
        names.append(next(free for free in [name, *others] if free not in names))
    return names
