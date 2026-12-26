"""Two short passages of someone's own, for a model to hear how they write.

More than two help little, and picking those closest to the job makes the result worse, because a
model then writes about what's in them. So these are chosen for having few facts: no names, no
numbers and no addresses. That also keeps other people's names away from the model.
"""

import re
from collections.abc import Iterable, Sequence
from itertools import accumulate

from landswell.letters.text import sentences_of, words_in
from landswell.voice.measure import paragraphs_of

FEWEST_WORDS, MOST_WORDS = 40, 110
HOW_MANY = 2
# What people can pick from.
MOST_TO_SHOW = 6

_ADDRESS = re.compile(r"\S@\S|https?:|www\.|\b\w+\.(?:com|fi|org|net|io|eu)\b", re.IGNORECASE)
_NUMBER = re.compile(r"\d")
# Two in a row, "Sanna Virtanen", are somebody. One can be a town, a tool or a month.
_FULL_NAME = re.compile(r"\b[A-Z\u00c0-\u00de][\w'-]+ [A-Z\u00c0-\u00de][\w'-]+")
_CAPITAL = re.compile(r"(?<=[\w,;:] )(?!I\b)[A-Z\u00c0-\u00de][\w'-]+")
_ABOUT_THEM = re.compile(r"\b(?:I|my|me|we|our)\b", re.IGNORECASE)


def passages_in(texts: Iterable[str], most: int = MOST_TO_SHOW) -> list[str]:
    """The best ones first, none of which has a sentence of another in it. The second comes from
    another text than the first, if there is one."""
    found = [
        (_worth(passage), number, passage)
        for number, text in enumerate(texts)
        for passage in _windows(text)
    ]
    found.sort(key=lambda each: -each[0])
    kept: list[tuple[int, str]] = []
    for _, number, passage in found:
        there = {sentence for _, each in kept for sentence in sentences_of(each)}
        if there.isdisjoint(sentences_of(passage)):
            kept.append((number, passage))
    if kept and (other := next((each for each in kept if each[0] != kept[0][0]), None)):
        kept.remove(other)
        kept.insert(1, other)
    return [passage for _, passage in kept[:most]]


def _windows(text: str) -> Iterable[str]:
    """Whole sentences next to each other, up to the length of a paragraph."""
    for paragraph in paragraphs_of(text):
        sentences = sentences_of(paragraph)
        if _ADDRESS.search(paragraph):
            sentences = [each for each in sentences if not _ADDRESS.search(each)]
        for start in range(len(sentences)):
            for end in _ends(sentences[start:]):
                yield " ".join(sentences[start : start + end])


def _ends(sentences: Sequence[str]) -> Iterable[int]:
    counted = accumulate(map(words_in, sentences))
    return [end for end, words in enumerate(counted, 1) if FEWEST_WORDS <= words <= MOST_WORDS]


def _worth(passage: str) -> float:
    """Few facts, some length, and somebody who speaks."""
    words = words_in(passage)
    facts = (
        len(_NUMBER.findall(passage))
        + 6 * len(_FULL_NAME.findall(passage))
        + 1.5 * len(_CAPITAL.findall(passage))
    )
    speaks = min(len(_ABOUT_THEM.findall(passage)), 4)
    # Seventy words are enough to hear someone.
    return speaks + min(words, 70) / 20 - facts
