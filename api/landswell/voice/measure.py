"""How someone writes, measured from texts of their own.

Rules count it: how long their sentences are and how they begin, whether they write "I'm" or "I
am", what they put between words, and which small words they like. No model is asked, so nothing
leaves the server for it, and it works in the demo too. The person reads the same findings that a
model gets, and can put each of them right.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from landswell.letters.text import contracted, lines_of, sentences_of, words_in
from landswell.voice.spelling import Spelling, spelling_of

Length = Literal["short", "medium", "long"]
Contracts = Literal["always", "some", "never"]

# With less than this, two unusual sentences would count as a habit.
ENOUGH_WORDS, ENOUGH_SENTENCES = 120, 8
# The words of a sentence in the middle, of a short one and of a long one, for people who say
# that we've got theirs wrong.
LENGTHS: Mapping[Length, tuple[int, int, int]] = {
    "short": (10, 5, 17), "medium": (15, 7, 24), "long": (21, 11, 32),
}  # fmt: skip
# Up to so many words in the middle one, they write short sentences or medium ones.
_SHORT, _MEDIUM = 12, 18
MOST_FAVOURITES = 5


@dataclass(frozen=True)
class Manner:
    """What was found in someone's texts."""

    words: int
    sentences: int
    # Words in a sentence: the one in the middle, and what a short and a long one of theirs has.
    usual: int
    short: int
    long: int
    # How many of their sentences begin with "I", from 0 to 1.
    begins_with_i: float = 0.0
    # Whether they write "I'm". None when there was no place for it.
    contracts: Contracts | None = None
    # What comes up often enough to be a habit.
    links: bool = False
    asks: bool = False
    exclaims: bool = False
    dashes: bool = False
    brackets: bool = False
    semicolons: bool = False
    favourites: tuple[str, ...] = ()
    spelling: Spelling | None = None
    greeting: str | None = None
    goodbye: str | None = None

    @property
    def length(self) -> Length:
        return length_of(self.usual)

    @property
    def is_mixed(self) -> bool:
        """Whether short sentences stand next to long ones."""
        return self.long - self.short >= 0.9 * self.usual


def length_of(usual: int) -> Length:
    return "short" if usual <= _SHORT else "medium" if usual <= _MEDIUM else "long"


def still_missing(texts: Iterable[str]) -> int:
    """About how many more words we need to tell how someone writes."""
    sentences = _sentences_in(texts)
    of_sentences = (ENOUGH_SENTENCES - len(sentences)) * LENGTHS["medium"][0]
    return max(ENOUGH_WORDS - sum(map(words_in, sentences)), of_sentences, 0)


def _sentences_in(texts: Iterable[str]) -> list[str]:
    prose = (paragraph for text in texts for paragraph in paragraphs_of(text))
    return [each for paragraph in prose for each in sentences_of(paragraph) if words_in(each) > 1]


def measure(texts: Iterable[str]) -> Manner | None:
    """None when there's too little to go by."""
    texts = list(texts)
    if still_missing(texts):
        return None
    sentences = _sentences_in(texts)
    words = sum(map(words_in, sentences))
    lengths = sorted(map(words_in, sentences))
    whole = _straight(" ".join(sentences))
    often = _Often(len(sentences))
    return Manner(
        words=words,
        sentences=len(sentences),
        usual=_at(lengths, 0.5),
        short=_at(lengths, 0.15),
        long=_at(lengths, 0.85),
        begins_with_i=sum(bool(_I_FIRST.match(each)) for each in sentences) / len(sentences),
        contracts=_contracts(sentences),
        links=often(sum(bool(_LINK_FIRST.match(each)) for each in sentences)),
        asks=often(sum("?" in each for each in sentences)),
        exclaims=often(sum("!" in each for each in sentences)),
        dashes=often(len(_DASH.findall(whole))),
        brackets=often(len(re.findall(r"\([^)]+\)", whole))),
        semicolons=often(whole.count(";")),
        favourites=favourites_in(whole, words),
        spelling=spelling_of(whole),
        greeting=next(filter(None, map(_greeting_of, texts)), None),
        goodbye=next(filter(None, map(_goodbye_of, texts)), None),
    )


# What they've corrected


@dataclass(frozen=True)
class Corrections:
    """What the person says about the way they write, where it isn't what we found."""

    length: Length | None = None
    contracts: Contracts | None = None
    links: bool | None = None
    asks: bool | None = None
    exclaims: bool | None = None
    dashes: bool | None = None
    favourites: tuple[str, ...] | None = None


def corrected(found: Manner, says: Corrections) -> Manner:
    if says.length and says.length != found.length:
        usual, short, long = LENGTHS[says.length]
        found = replace(found, usual=usual, short=short, long=long)
    changes = {
        name: value
        for name in ("contracts", "links", "asks", "exclaims", "dashes", "favourites")
        if (value := getattr(says, name)) is not None
    }
    return replace(found, **changes)


# Taking a text apart

_QUOTED = re.compile(r"^\s*>|^On .{5,80} wrote:$|^-{2,}\s*(?:Original|Forwarded)", re.IGNORECASE)
_ENDS = re.compile(r"[.!?:][\"')\u2019\u201d]*$")
# A line of a file that ends where the page did, and goes on in the next.
_A_FULL_LINE = 45
# "Work experience" and "Tampere, 12 May" aren't sentences.
_A_SENTENCE = 6


def paragraphs_of(text: str) -> list[str]:
    """What someone wrote in whole sentences, without greetings, headings, lists of words and what
    they quote. Lines that were broken to fit a page are put together again."""
    found: list[str] = []
    for line in lines_of(text):
        if line.kind != "text":
            continue
        said = " ".join(line.sentences)
        if _QUOTED.match(said):
            continue
        goes_on = found and not line.gap and not _ENDS.search(found[-1])
        if goes_on and (len(found[-1]) >= _A_FULL_LINE or said[:1].islower()):
            found[-1] += f" {said}"
        else:
            found.append(said)
    return [
        paragraph
        for paragraph in found
        if _ENDS.search(paragraph) or words_in(paragraph) >= 2 * _A_SENTENCE
        if words_in(paragraph) >= _A_SENTENCE or paragraph[-1] in "?!"
    ]


def _at(lengths: Sequence[int], share: float) -> int:
    return lengths[min(int(len(lengths) * share), len(lengths) - 1)]


def _straight(text: str) -> str:
    return text.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')


class _Often:
    """Whether something comes up so often that it's a habit: twice at least, and in one of 25
    sentences."""

    def __init__(self, sentences: int) -> None:
        self._least = max(2, sentences / 25)

    def __call__(self, count: int) -> bool:
        return count >= self._least


_I_FIRST = re.compile(r"I(?:['\u2019]\w+)?\b")
_LINK_FIRST = re.compile(r"(?:And|But|So|Or)\b(?! (?:far|long)\b)")
_DASH = re.compile(r"\u2014|\s\u2013\s|\w--\w|\s--?\s")
SHORT_FORM = re.compile(
    r"\b(?:\w+n't|I'm|(?:I|you|we|they|it|he|she|that|there|what|who)'(?:ve|re|ll|d)|"
    r"(?:it|that|there|what|who|he|she|here|let)'s)\b",
    re.IGNORECASE,
)


def _contracts(sentences: Iterable[str]) -> Contracts | None:
    """How often they write "I'm" where they could."""
    short, long = 0, 0
    for sentence in map(_straight, sentences):
        there = len(SHORT_FORM.findall(sentence))
        short += there
        long += len(SHORT_FORM.findall(contracted(sentence))) - there
    if short + long < 2:
        return None
    share = short / (short + long)
    return "always" if share >= 0.7 else "some" if share >= 0.2 else "never"


# How often small words come up in a thousand words that anyone writes, by rule of thumb. Only
# those that do no harm in an application: "hopefully" and "to be honest" aren't here.
_USUALLY: Mapping[str, float] = {
    "a bit": 0.2, "a lot": 0.3, "actually": 0.3, "almost": 0.2, "already": 0.5, "also": 1.6,
    "although": 0.2, "always": 0.5, "anyway": 0.05, "as well": 0.2, "at least": 0.25,
    "at the moment": 0.05, "at the same time": 0.05, "because": 1.0, "besides": 0.05, "both": 0.4,
    "especially": 0.2, "even": 0.8, "for example": 0.2, "for instance": 0.05, "from scratch": 0.02,
    "however": 0.5, "in addition": 0.05, "in fact": 0.1, "in particular": 0.1, "in practice": 0.05,
    "in the end": 0.05, "indeed": 0.1, "instead": 0.25, "just": 1.2, "mainly": 0.05, "mostly": 0.1,
    "nowadays": 0.02, "of course": 0.15, "often": 0.4, "perhaps": 0.15, "quite": 0.3,
    "rather": 0.2, "really": 0.6, "simply": 0.15, "so far": 0.05, "still": 0.8, "therefore": 0.15,
    "though": 0.4, "thus": 0.1, "together": 0.4, "usually": 0.2, "while": 0.7, "yet": 0.2,
}  # fmt: skip


def favourites_in(text: str, words: int) -> tuple[str, ...]:
    """Small words that come up much more often than one would expect."""
    plain = text.lower()
    found: Counter[str] = Counter()
    for word, rate in _USUALLY.items():
        count = len(re.findall(rf"\b{word}\b", plain))
        expected = rate * words / 1000
        if count >= 2 and count >= 3 * expected + 1.5:
            found[word] = round(100 * count / (expected + 0.2))
    return tuple(word for word, _ in found.most_common(MOST_FAVOURITES))


# How letters begin and end

GREETINGS = ("Dear", "Hello", "Hi")
GOODBYES = (
    "Kind regards", "Best regards", "Warm regards", "Best wishes", "Yours sincerely", "Best",
)  # fmt: skip


def _greeting_of(text: str) -> str | None:
    first = next((line for line in lines_of(text) if line.sentences), None)
    if first is None or first.kind != "greeting":
        return None
    said = first.sentences[0].lower()
    return next((each for each in GREETINGS if re.match(rf"{each}\b", said, re.IGNORECASE)), None)


def _goodbye_of(text: str) -> str | None:
    ends = next((line for line in lines_of(text) if line.kind == "closing"), None)
    if ends is None:
        return None
    said = ends.sentences[0].strip(" ,.!").lower().removeprefix("with ")
    return next((each for each in GOODBYES if each.lower() == said), None)
