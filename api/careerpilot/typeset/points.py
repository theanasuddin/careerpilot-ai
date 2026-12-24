"""The points of a CV all end the same way: with a full stop, or without one.

A CV grows over the years, so most have some of each, and a reader with an eye for detail sees
it. What most of the points do decides. Where one has several sentences, it keeps its full stops.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import replace

from careerpilot.cv.document import CvSection, CvText
from careerpilot.letters.text import sentences_of

# "etc." and "U.S." end in a full stop of their own.
_SHORT_FORM = re.compile(
    r"(?:\b(?:etc|approx|incl|inc|ltd|corp|co|vs|jr|sr)|\.[a-z]{1,3})\.$", re.IGNORECASE
)
_ENDED = re.compile(r"[.!?\u2026:;,][\"'\u201d\u2019)]*$")
# A full stop right after one would look like a part of it.
_LINK = re.compile(r"(?:://|\bwww\.|\w\.\w+/)\S*$")


def ending_alike(sections: Sequence[CvSection]) -> Iterator[CvSection]:
    entries = [entry for section in sections for entry in section.entries]
    points = [line.text for entry in entries for line in entry.lines]
    single = [point for point in points if not _has_several_sentences(point)]
    # Only those that could be the other way.
    have_one = sum(_without(point) != point for point in single)
    have_none = sum(_with_a_stop(point) != point for point in single)
    # When it's a tie, points with several sentences decide.
    all_get_one = have_one + (len(points) > len(single)) > have_none

    def ended(line: CvText) -> CvText:
        gets_one = all_get_one or _has_several_sentences(line.text)
        return replace(line, text=_with_a_stop(line.text) if gets_one else _without(line.text))

    for section in sections:
        yield replace(
            section,
            entries=tuple(
                replace(entry, lines=tuple(map(ended, entry.lines))) for entry in section.entries
            ),
        )


def _has_several_sentences(point: str) -> bool:
    return len(sentences_of(point)) > 1


def _with_a_stop(point: str) -> str:
    return point if _ENDED.search(point) or _LINK.search(point) else f"{point}."


def _without(point: str) -> str:
    return point if point.endswith("..") or _SHORT_FORM.search(point) else point.removesuffix(".")
