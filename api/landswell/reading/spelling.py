"""Typing mistakes in what people wrote, such as "recieved".

To doubt a word that's right is worse than to miss one that's wrong. So a word only counts as a
typo when none of our lists has it, and one that everybody uses is a single slip away. Names and
other languages stay out of it. `words/README.md` says where the lists come from.
"""

import itertools
import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path
from string import ascii_lowercase
from typing import Literal

from landswell.reading.skills import catalog

WORDS = Path(__file__).parent / "words"
# In shorter words one letter makes too much of a difference, and many are abbreviations.
SHORTEST, SHORTEST_NAME = 5, 6
# So long, a word can also be a typo of one that's less common, or have two slips in it.
LONG, VERY_LONG = 8, 9
MOST_MEANT = 2
# A word that's less usual is as likely as one with a slip of the next kind but one.
LESS_USUAL = 1.5
# So many of the kinds of slips happen all the time. The others tell apart names, too.
LIKELY_KINDS = 3
# Of the words in a text, so many are English if it is.
MOST = 0.5

_NOT_WORDS = re.compile(r"(?<!\S)\S*(?:://|www\.|@|\\|\w\.\w)\S*|`[^`]*`")
_WORD = re.compile(r"(?<![\w'\u2019&#+/])[A-Za-z]+(?![\w&#+/]|['\u2019](?!s\b))")
_BEGINS = re.compile(r"(?:^|[.!?\n])[\s\"'(\u201c\u2018\u2022*-]*$")
# Not "is" and "it": "What it is is up to them."
_TWICE = re.compile(
    r"(?<![\w-])(?:(a|an|and|are|as|at|by|for|from|in|of|on|or|our|the|to|was|were|with)[ \n]+\1"
    # At the start of a sentence, but not in "Sign In in the app".
    r"|(The|And|Our|From|With)[ \n]+(?i:\2))(?![\w-])"
)
_VOWELS = tuple("aeiouy")


# "title" is the name of a job, a degree or a certificate, or the line under someone's name. "name"
# is what someone chose to call a school or a project.
Kind = Literal["text", "title", "name", "skill"]


@dataclass(frozen=True)
class Typo:
    # The way they wrote it.
    word: str
    # What they may have meant, the likeliest first.
    meant: tuple[str, ...]
    start: int

    @property
    def what(self) -> str:
        """What's wrong with it, for the person to read."""
        first = self.meant[0].lower()
        if self.word.lower().split() == [first, first]:
            return f"\u201c{first}\u201d stands there twice in a row."
        return f"\u201c{self.word}\u201d looks like a typo."


def typos_in(text: str, known: Collection[str] = (), kind: Kind = "text") -> list[Typo]:
    """`known` are names that belong to them, in small letters: where they worked or studied."""
    plain = _NOT_WORDS.sub(lambda match: " " * len(match[0]), text)
    # The one word in "Backend develper" can't tell the language.
    alone = kind != "text" and len(_in_small_letters(plain)) == 1
    if not alone and not is_english(plain):
        return []
    # "Problem Solving" is more than a name, and "Directus" may be nothing but one.
    of_words = kind == "skill" and " " in text
    found = [Typo(it[0], (it[1] or it[2],), it.start()) for it in _TWICE.finditer(text)]
    for match in _WORD.finditer(plain):
        word, small = match[0], match[0].lower()
        in_a_compound = "-" in plain[max(match.start() - 1, 0) : match.end() + 1]
        if small in known or (in_a_compound and small in typos()):
            continue
        if kind != "text" and small in words("titles-abroad"):
            continue
        meant: tuple[str, ...] = ()
        if word.islower() and not alone:
            meant = what_was_meant(small)
        elif word.islower() or word.istitle():
            if kind != "text":
                meant = title_meant(small)
            begins = kind in ("text", "title") and _BEGINS.search(plain, 0, match.start())
            if not meant and (of_words or (begins and word.istitle())):
                meant = what_was_meant(small, may_be_a_name=True)
            if word.istitle():
                meant = tuple(each[0].upper() + each[1:] for each in meant)
        # "getOps" isn't meant to be a word.
        if kind != "name" and (word[0].isupper() or word.islower()):
            meant = meant or name_meant(small)
        if meant:
            found.append(Typo(word, meant, match.start()))
    return sorted(found, key=lambda typo: typo.start)


def is_english(text: str) -> bool:
    """Whether it has English words, or none in small letters that would tell."""
    small = _in_small_letters(_NOT_WORDS.sub(" ", text))
    return sum(map(_is_listed, small)) >= MOST * len(small)


def _in_small_letters(text: str) -> list[str]:
    """Every language has an "a", and none of our lists has the halves of "don't"."""
    found = re.findall(r"[\w'\u2019]+", text)
    return [word for word in found if len(word) > 1 and word.isalpha() and word.islower()]


@cache
def words(name: str) -> frozenset[str]:
    lines = (WORDS / f"{name}.txt").read_text(encoding="ascii").splitlines()
    return frozenset(word for line in lines if not line.startswith("#") for word in line.split())


@cache
def typos() -> dict[str, tuple[str, ...]]:
    """Those that a list can't tell, with what they stand for."""
    lines = (WORDS / "typos.txt").read_text(encoding="ascii").splitlines()
    pairs = [line.split(" ", 1) for line in lines if line and not line.startswith("#")]
    return {word: tuple(meant.split(", ")) for word, meant in pairs}


@cache
def _names() -> dict[str, str]:
    """The names of skills by their small letters, as long as they have nothing but letters."""
    forms = [form for same in catalog().forms.values() for form in same]
    names = [form.written for form in forms if re.fullmatch(r"[A-Za-z ]+", form.written)]
    return {name.lower(): name for name in reversed(names)}


def _is_listed(word: str) -> bool:
    return any(word in words(name) for name in ("often", "usual", "field")) or word in _names()


def is_word(word: str) -> bool:
    """One of ours, or more than one of it: "lakehouses"."""
    more = re.fullmatch(r"(\w+(?:[^\Wshxzy]|[aeiou]y|(?<![cs])h))s", word)
    return _is_listed(word) or word in words("rare") or bool(more and _is_listed(more[1]))


@lru_cache(4096)
def what_was_meant(word: str, *, may_be_a_name: bool = False) -> tuple[str, ...]:
    """The likeliest first, for a word in small letters. Nothing when it's fine, or when there's
    no telling. Any word at the start of a sentence has a capital, so there it may be a name:
    "Trustly", "Metropolia"."""
    if word in typos():
        return typos()[word]
    if len(word) < SHORTEST or is_word(word):
        return ()
    if re.search(r"[^aeiou]ys$", word) and _is_listed(word[:-1]):
        return (f"{word[:-2]}ies",)
    costs: dict[str, float] = {}
    kinds = list(_by_kind(word))
    if may_be_a_name and len(word) < LONG:
        kinds = kinds[:LIKELY_KINDS]
    for kind, slips in enumerate(kinds):
        for slip in slips:
            if may_be_a_name and slip[-1] != word[-1]:
                continue
            if slip in words("often") or slip in words("field"):
                costs.setdefault(slip, kind)
            elif len(word) >= LONG and slip in words("usual"):
                costs.setdefault(slip, kind + LESS_USUAL)
    if costs:
        least = min(costs.values())
        likely = [slip for slip, cost in costs.items() if cost == least]
        return tuple(sorted(likely, key=lambda slip: slip not in words("often")))[:MOST_MEANT]
    if len(word) >= VERY_LONG and not may_be_a_name:
        twice = (it for slip in _misspelt(word) for it in _misspelt(slip))
        return tuple(dict.fromkeys(it for it in twice if it in words("often")))[:1]
    return ()


def title_meant(word: str) -> tuple[str, ...]:
    """The word in the name of a job, a degree or a school: "Univeristy". Every word in it has a
    capital, so one that isn't close to these is probably a name."""
    if len(word) < SHORTEST_NAME or is_word(word):
        return ()
    found = (slip for kind in _by_kind(word) for slip in kind if slip in words("titles"))
    # In other languages it's mostly the end that's different: "Digitale", "Studenti".
    return tuple(dict.fromkeys(slip for slip in found if slip[-1] == word[-1]))[:1]


def name_meant(word: str) -> tuple[str, ...]:
    """The skill, for a name that isn't one, in small letters: "kuberntes", "github acitons"."""
    # "JUnit5" is JUnit in one of its versions.
    if len(word) < SHORTEST_NAME or is_word(word) or re.search(r"\d", word):
        return ()
    *kinds, one_is_wrong = _by_kind(word)
    # "Cambus" may be a person, and not a CAN bus.
    close = itertools.chain(*kinds, one_is_wrong if len(word) >= LONG else ())
    names = _names()
    found = [
        names[slip]
        for slip in close
        if len(slip) >= SHORTEST and slip in names and not _is_another(word, slip)
    ]
    return tuple(dict.fromkeys(found))[:1]


def _is_another(name: str, slip: str) -> bool:
    """Whether it's no typo that tells two names of several words apart, but a short word, as in
    "Amazon SES" and "Amazon SQS", or that it's more than one: "Protocol Buffer"."""
    mine, theirs = name.split(), slip.split()
    if len(mine) == 1 or len(mine) != len(theirs):
        return False
    pairs = zip(mine, theirs, strict=True)
    return any(a != b and (len(a) < SHORTEST or f"{a}s" == b or f"{b}s" == a) for a, b in pairs)


def _by_kind(word: str) -> Iterator[Iterator[str]]:
    """What was meant, if it's a typo, with the likeliest kinds of slips first. The first letter
    is nearly always right."""
    cuts = [(word[:at], word[at:]) for at in range(1, len(word) + 1)]
    # One letter stands where there should be two: "sucess". Or the other way round: "comming".
    yield itertools.chain(
        (a + a[-1] + b for a, b in cuts), (a + b[1:] for a, b in cuts if a[-1] == b[:1])
    )
    # Two letters changed places: "recieved".
    yield (a + b[1] + b[0] + b[2:] for a, b in cuts if len(b) > 1)
    # One is missing: "managment".
    yield (a + letter + b for a, b in cuts for letter in ascii_lowercase)
    # There's one too many: "developement".
    yield (a + b[1:] for a, b in cuts if b)
    # One is wrong: "seperate". But "Reaktor" and "Projekt" are names, or another language.
    yield (
        a + letter + b[1:]
        for a, b in cuts
        for letter in ascii_lowercase
        if b and {letter, b[0]} != {"c", "k"}
    )


def _misspelt(word: str) -> Iterator[str]:
    """The slips of people who aren't sure how a word is spelled."""
    for at in range(1, len(word) + 1):
        a, b = word[:at], word[at:]
        yield a + a[-1] + b
        if a[-1] == b[:1]:
            yield a + b[1:]
        if len(b) > 1:
            yield a + b[1] + b[0] + b[2:]
        if b[:1] in _VOWELS:
            yield from (a + vowel + b[1:] for vowel in _VOWELS)
