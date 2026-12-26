"""What software gets out of a PDF of ours. Many employers put CVs through a system that takes out
the text and never sees the look. The reader for CVs that people upload does the same, so they can
see for themselves whether everything comes through."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from landswell.cv.document import Cv, CvEntry
from landswell.cv.skills import best_of
from landswell.documents.extract import read_pdf
from landswell.typeset.design import Design, Part
from landswell.typeset.paper import (
    CvPaper,
    Languages,
    Own,
    Paper,
    Skills,
    Summary,
    bare,
    in_words_of,
    parts_of,
    roles_in,
    whose_page,
    words_of,
)

type ReadPart = Literal["contact", "summary", "letter"] | Part

# What tells one part of a CV from another. Finnish, Swedish and German have these inside longer
# words, such as "Yrkeserfarenhet".
_TELLING = re.compile(
    r"^about$|\b(?:about me|academic|accomplishments?|achievements?|articles?|awards?|background|"
    r"career|"
    r"certificat(?:es?|ions?)|competenc(?:es?|y|ies)|courses?|coursework|degrees?|education|"
    r"employment|experience|expertise|extracurricular|history|honou?rs|internships?|languages?|"
    r"licen[cs]es?|objective|papers|patents?|positions?|presentations?|professional development|"
    r"proficienc(?:y|ies)|profile|projects?|publications?|qualifications?|research|roles?|"
    r"skills?|statement|studies|summary|talks?|teaching|technolog(?:y|ies)|tools|trainings?|"
    r"volunt(?:ary|eer|eering)|work)\b|"
    r"artikkeli|esittely|julkaisu|järjestötoimin|kiel|kokemu|koulutu|kurssi|luottamus|opinno|"
    r"osaami|palkin|profiili|sertifi|taido|taito|tiivistel|todistu|tutkin|työhistoria|työkalu|"
    r"työura|vapaaehto|yhteenveto|"
    r"anställning|artiklar|certifi|engagemang|erfarenhet|examen|frivillig|färdighet|förening|"
    r"förtroende|ideell|kompeten|kunskap|kurser|meriter|om mig|profil|projekt|publikation|"
    r"sammanfattning|språk|studier|uppdrag|utbildning|utmärkelse|verktyg|"
    r"abschl|artikel|auszeichnung|bildung|ehrenamt|engagement|erfahrung|fähigkeit|freiwillig|"
    r"kenntnis|kompetenz|laufbahn|meiner person|praktik|praxis|qualifikation|schul|sprach|"
    r"studium|tätigkeit|veröffentlich|werdegang|zertifi|zusammenfassung|über mich",
    re.IGNORECASE,
)

# Letters that may stand between a title and its dates, such as the end of another line.
_BETWEEN = 5
# What a typeface may give back as another sign that says the same.
_ALIKE = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u02bc": "'", "\u201c": '"', "\u201d": '"'}
    | dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2212", "-")
)


@dataclass(frozen=True)
class Found:
    """How many things of a kind are in the text, and how many there should be."""

    part: ReadPart
    found: int
    of: int


@dataclass(frozen=True)
class Reading:
    text: str
    parts: list[Found]


def is_odd(heading: str) -> bool:
    """Whether it has none of the words that employers' software goes by."""
    return not _TELLING.search(heading)


def odd_headings(cv: Cv, design: Design) -> list[str]:
    """What someone calls a part of their CV that this software may not know. What they added
    themselves is no part that it looks for."""
    headings = [each.heading for each in parts_of(cv, design) if not isinstance(each, Own)]
    return list(filter(is_odd, headings))


def read_back(pdf: bytes, paper: Paper, design: Design) -> Reading:
    """The parts come in the order they have on paper."""
    text = read_pdf(pdf).text
    # The foot of a page can come in the middle of a sentence.
    foot = f"{re.escape(whose_page(paper, design))} \\d+{re.escape(words_of(paper, design).of)}\\d+"
    seen = _Seen(re.sub(rf"(?m)^{foot}$", "", text))
    parts = [_tally("contact", map(seen.says, _top(paper)))]
    if not isinstance(paper, CvPaper):
        said = (" ".join(lines) for lines in paper.paragraphs)
        return Reading(text, [*parts, _tally("letter", map(seen.says, said))])
    cv = in_words_of(paper.cv, design)
    for part in parts_of(cv, design):
        if isinstance(part, Summary):
            parts.append(_tally("summary", (seen.says(" ".join(said)) for said in part.paragraphs)))
        elif isinstance(part, Skills):
            skills = best_of(cv, design.most_skills)
            parts.append(_tally("skills", map(seen.names, skills)))
            if design.skills_by_kind and cv.languages:
                parts.append(_tally("languages", map(seen.names, cv.languages)))
        elif isinstance(part, Languages):
            parts.append(_tally("languages", map(seen.names, part.names)))
        elif isinstance(part, Own):
            # All of them in one, where the first one is.
            if not any(found.part == "own" for found in parts):
                lines = (line for own in cv.own_sections for line in own.lines)
                parts.append(_tally("own", map(seen.says, lines)))
        else:
            parts.append(_tally(part.kind, map(seen.tells_of, part.entries)))
    return Reading(text, parts)


def _top(paper: Paper) -> list[str]:
    sender = paper.sender
    who = filter(None, [sender.name, *roles_in(paper.headline)])
    ways = (text for text, _ in sender.ways)
    return [*who, *ways, *map(bare, sender.links)]


def _tally(part: ReadPart, seen: Iterable[bool]) -> Found:
    each = list(seen)
    return Found(part, sum(each), len(each))


class _Seen:
    def __init__(self, text: str) -> None:
        self._words, self._letters = _plain(text), _letters(text)

    def says(self, sentence: str) -> bool:
        """Lines can break anywhere, so only letters and digits count."""
        return _letters(sentence) in self._letters

    def names(self, word: str) -> bool:
        """ "C++" isn't there just because a C is."""
        return bool(re.search(rf"(?<!\w){re.escape(_plain(word))}(?!\w)", self._words))

    def tells_of(self, entry: CvEntry) -> bool:
        """All that's said about it. And what it was, where and when, close together."""
        rest = self._letters
        for line in entry.lines:
            if (said := _letters(line.text)) not in rest:
                return False
            # In a CV that's set very close, the dates come after these.
            rest = rest.replace(said, "", 1)
        title, *about = map(_letters, (entry.title, entry.organization, entry.location, entry.when))
        reach = sum(map(len, about)) + len(_letters(bare(entry.url or ""))) + _BETWEEN
        return any(
            all(each in rest[max(0, at.start() - reach) : at.end() + reach] for each in about)
            for at in re.finditer(re.escape(title), rest)
        )


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_ALIKE).casefold()
    return re.sub(r"\s+", " ", text)


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", _plain(text))
