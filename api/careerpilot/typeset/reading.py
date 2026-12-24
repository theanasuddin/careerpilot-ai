"""What software gets out of a PDF of ours. Many employers put CVs through a system that takes out
the text and never sees the look. The reader for CVs that people upload does the same, so they can
see for themselves whether everything comes through."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from careerpilot.cv.document import CvEntry
from careerpilot.cv.skills import best_of
from careerpilot.documents.extract import read_pdf
from careerpilot.typeset.design import Design, Part
from careerpilot.typeset.paper import (
    CvPaper,
    Languages,
    Paper,
    Sender,
    Skills,
    bare,
    paragraphs,
    parts_of,
    roles_in,
)

type ReadPart = Literal["contact", "summary", "letter"] | Part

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


def read_back(pdf: bytes, paper: Paper, design: Design) -> Reading:
    """The parts come in the order they have on paper."""
    text = read_pdf(pdf).text
    seen = _Seen(text, paper.sender)
    parts = [_tally("contact", map(seen.says, _top(paper)))]
    if not isinstance(paper, CvPaper):
        said = (" ".join(lines) for lines in paper.paragraphs)
        return Reading(text, [*parts, _tally("letter", map(seen.says, said))])
    cv = paper.cv
    if summary := paragraphs(cv.summary.text):
        parts.append(_tally("summary", (seen.says(" ".join(lines)) for lines in summary)))
    for part in parts_of(cv, design):
        if isinstance(part, Skills):
            skills = best_of(cv, design.most_skills)
            parts.append(_tally("skills", map(seen.names, skills)))
            if design.skills_by_kind and cv.languages:
                parts.append(_tally("languages", map(seen.names, cv.languages)))
        elif isinstance(part, Languages):
            parts.append(_tally("languages", map(seen.names, part.names)))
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
    def __init__(self, text: str, sender: Sender) -> None:
        # The foot of a page can come in the middle of a sentence.
        foot = f"{re.escape(sender.name)}, p" if sender.name else "P"
        text = re.sub(rf"(?m)^{foot}age \d+ of \d+$", "", text)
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
