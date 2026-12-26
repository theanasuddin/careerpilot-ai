"""Both checks over a whole letter or answer, with what each sentence rests on.

Nothing of this is stored. It's worked out again whenever someone looks, so a sentence is
fine as soon as the profile says what it says.
"""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from landswell.letters.claims import (
    ASKED,
    NOT_YET,
    Grounds,
    check_claims,
    has_the_numbers,
    says_again,
)
from landswell.letters.everyday import in_common
from landswell.letters.plan import Plan
from landswell.letters.sides import (
    Side,
    claims_something,
    only_about_them,
    parts_of,
    speaks_as_them,
    speaks_past_them,
)
from landswell.letters.style import (
    ANOTHER_GAP,
    GUESSES,
    LEADS_NOWHERE,
    MANY_GAPS,
    NOT_ASKED,
    SAID_TWICE,
    SAME_NUMBERS,
    SAME_START_HABIT,
    Habit,
    habits_in,
    office_words,
    same_starts,
    says_ours,
    says_the_name,
)
from landswell.letters.text import LineKind, lines_of, words_in
from landswell.llm.grounding import Line
from landswell.reading.skills import find_skills
from landswell.reading.spelling import Typo, is_english, typos_in
from landswell.voice.tones import Opening
from landswell.voice.voice import Voice

# How many lines to show under a sentence, from each side.
MOST_LINES = 2
LONG_LETTER, SHORT_LETTER = 300, 60
# How many tools a letter may say someone hasn't used.
MOST_GAPS = 2


@dataclass(frozen=True)
class RestsOn:
    ad: tuple[Line, ...] = ()
    profile: tuple[Line, ...] = ()


@dataclass(frozen=True)
class Sentence:
    text: str
    # Claims that nothing backs up. The person can say that one is true all the same.
    doubts: tuple[str, ...] = ()
    vouched: bool = False
    # What sounds like a machine. The person can keep it as it is.
    habits: tuple[Habit, ...] = ()
    # Keeping it settles these as well.
    typos: tuple[Typo, ...] = ()
    kept: bool = False
    rests_on: RestsOn = RestsOn()
    # What the doubts are about that could be on the profile, once they say it's true.
    skills: tuple[str, ...] = ()

    @property
    def in_doubt(self) -> bool:
        return bool(self.doubts) and not self.vouched

    @property
    def could_be_plainer(self) -> bool:
        return bool(self.habits) and not self.kept

    @property
    def is_misspelt(self) -> bool:
        return bool(self.typos) and not self.kept


@dataclass(frozen=True)
class ReviewedLine:
    kind: LineKind
    # Whether an empty line comes before it.
    gap: bool
    sentences: tuple[Sentence, ...]


@dataclass(frozen=True)
class Review:
    lines: tuple[ReviewedLine, ...]
    words: int
    # Whether anything held it to the ad and the profile.
    checked: bool = True

    @property
    def sentences(self) -> list[Sentence]:
        """Those that were checked, which leaves out the greeting and the end."""
        return [each for line in self.lines if line.kind == "text" for each in line.sentences]

    @property
    def in_doubt(self) -> int:
        return sum(sentence.in_doubt for sentence in self.sentences)

    @property
    def could_be_plainer(self) -> int:
        return sum(sentence.could_be_plainer for sentence in self.sentences)

    @property
    def misspelt(self) -> int:
        return sum(sentence.is_misspelt for sentence in self.sentences)


def review(
    text: str,
    grounds: Grounds,
    *,
    named: Mapping[str, RestsOn] | None = None,
    vouched: Collection[str] = (),
    kept: Collection[str] = (),
    plan: Plan | None = None,
    voice: Voice = Voice(),  # noqa: B008
    opens: Opening = "them",
) -> Review:
    """`named` has the lines that a model said it wrote a sentence from, and `plan` is what it had
    to say. Only a model gets held to that. People may tell what they like. `voice` is how it's
    meant to sound, and `opens` what a letter was to begin with."""
    lines: list[ReviewedLine] = []
    earlier: list[str] = []
    # A form may ask which tools someone hasn't used, or what they know about the employer. A
    # letter tells one gap, if any.
    told_a_gap = False
    in_a_form = any(line.where == ASKED for line in grounds.whole_ad)
    their_words = [line.text for line in grounds.whole_ad]
    my_words = [line.text for line in [*grounds.whole_profile, *grounds.own]]
    typos = _Typos(text, grounds)
    begins = True
    for line in lines_of(text):
        if line.kind != "text":
            plain = tuple(Sentence(text) for text in line.sentences)
            lines.append(ReviewedLine(line.kind, line.gap, plain))
            continue
        in_a_row = same_starts(line.sentences)
        side: Side | None = None
        found: list[Sentence] = []
        for index, sentence in enumerate(line.sentences):
            misspelt = typos.of(sentence)
            claims = check_claims(_as_meant(sentence, misspelt), grounds, side)
            side = claims.side
            habits = habits_in(sentence, ad=their_words, own=my_words, voice=voice)
            if ours := speaks_as_them(sentence, their_words, my_words):
                habits.append(says_ours(*ours))
            if index in in_a_row and not voice.begins_with_i:
                habits.append(SAME_START_HABIT)
            if claims.guesses:
                # That's a claim, which says more than a word on how it sounds.
                habits = [habit for habit in habits if habit.say != GUESSES]
            if says_again(sentence, earlier):
                habits.append(SAID_TWICE)
            elif has_the_numbers(sentence, earlier):
                habits.append(SAME_NUMBERS)
            # A letter may begin with the reader, and has to go on from there anywhere else. One
            # that begins with the person leads over to the reader.
            ends = index == len(line.sentences) - 1 and (
                (index > 0 and opens == "them") or not begins
            )
            if ends and not in_a_form and only_about_them(sentence, grounds.company):
                habits.append(LEADS_NOWHERE)
            if not in_a_form and (name := speaks_past_them(sentence, grounds.company)):
                habits.append(says_the_name(name))
            if plan and plan.has_no_such_gap(sentence, grounds.said):
                habits.append(NOT_ASKED)
            elif (
                NOT_YET.search(sentence)
                and not in_a_form
                and (names := find_skills(sentence, about=grounds.about))
            ):
                if told_a_gap:
                    habits.append(ANOTHER_GAP)
                elif len(names) > MOST_GAPS:
                    habits.append(MANY_GAPS)
                told_a_gap = True
            earlier.append(sentence)
            basis = (named or {}).get(sentence, RestsOn())
            found.append(
                Sentence(
                    sentence,
                    doubts=claims.doubts,
                    vouched=sentence in vouched,
                    habits=tuple(habits),
                    typos=misspelt,
                    kept=sentence in kept,
                    rests_on=RestsOn(
                        lines_behind(sentence, [*basis.ad, *claims.ad], grounds.theirs),
                        lines_behind(sentence, [*basis.profile, *claims.profile], grounds.mine),
                    ),
                    skills=claims.skills,
                )
            )
        lines.append(ReviewedLine("text", line.gap, tuple(found)))
        begins = False
    return Review(tuple(lines), words_in(text))


# A sentence that's put right doesn't need many more words than it had.
_LONGER, _ENOUGH_WORDS = 1.25, 16
_WE = re.compile(r"\b(?:we|us|ours?)\b", re.IGNORECASE)
_BACK_THEN = re.compile(
    r"\b(?:(?:was|were|had|did|could)(?:n't)?|"
    r"(?:everyone|everybody|nobody|people|they|teams?|users|colleagues|customers) \w+ed)\b",
    re.IGNORECASE,
)


def is_another(new: str, old: str, company: str) -> bool:
    """Whether a sentence that was only to be put right has become another one. Asked to correct
    "Your harbours are full in July", a model wrote "I built the service that handles July"."""
    return (
        (claims_something(new, company) and not claims_something(old, company))
        or bool(_WE.search(new) and not _WE.search(old))
        or (_tells_of_back_then(new, company) and not _tells_of_back_then(old, company))
        or not office_words(new) <= office_words(old)
        or words_in(new) > max(words_in(old) * _LONGER, _ENOUGH_WORDS)
    )


def _tells_of_back_then(sentence: str, company: str) -> bool:
    """ "Nobody had to wait after that": something that came of their work, without an "I"."""
    sides = [part.side for part in parts_of(sentence, company)]
    return not any(sides) and _BACK_THEN.search(sentence) is not None


def unchecked(text: str, grounds: Grounds) -> Review:
    """For what only the person can know, where there's nothing to hold it to but the spelling. And
    for other languages than English: the checks would take every German noun for a name."""
    typos = _Typos(text, grounds)
    lines = [
        ReviewedLine(
            line.kind,
            line.gap,
            tuple(Sentence(each, typos=typos.of(each)) for each in line.sentences),
        )
        for line in lines_of(text)
    ]
    return Review(tuple(lines), words_in(text), checked=False)


class _Typos:
    """The typos in each sentence of a text, when that's in English."""

    def __init__(self, text: str, grounds: Grounds) -> None:
        names = [grounds.company, *(name for entry in grounds.entries for name in entry.known_as)]
        self._known = frozenset(re.findall("[a-z]+", " ".join(names).lower()))
        self._english = is_english(text)

    def of(self, sentence: str) -> tuple[Typo, ...]:
        return tuple(typos_in(sentence, self._known)) if self._english else ()


def _as_meant(sentence: str, typos: Iterable[Typo]) -> str:
    """A claim about "Kubernetse" is one about Kubernetes."""
    for typo in sorted(typos, key=lambda typo: -typo.start):
        after = sentence[typo.start + len(typo.word) :]
        sentence = sentence[: typo.start] + typo.meant[0] + after
    return sentence


def lines_behind(sentence: str, named: Iterable[Line], every: Sequence[Line]) -> tuple[Line, ...]:
    """The lines behind a sentence, the closest first. A model names lines but loses count of
    them, and the checks find the first one with the same skill, which isn't always the best."""
    close = {line: in_common(sentence, line) for line in every}
    lines = [line for line in dict.fromkeys(named) if close.get(line, 0) >= 1]
    best = max((close[line] for line in lines), default=0.9)
    closest = max(close, key=lambda line: close[line], default=None)
    if closest is not None and close[closest] > best:
        lines.append(closest)
        best = close[closest]
    lines.sort(key=lambda line: -close[line])
    return tuple(line for line in lines if close[line] >= best / 2)[:MOST_LINES]


def advice_on(found: Review, *, letter: bool) -> list[str]:
    """What to say about the whole of it."""
    if not letter or not found.words:
        return []
    said: list[str] = []
    if found.words > LONG_LETTER:
        said.append(
            f"It has {found.words} words. Letters under 250 get read to the end more often."
        )
    elif found.words < SHORT_LETTER:
        said.append(
            f"It has {found.words} words, so there's room for more. Why you want this job is "
            "something only you can tell."
        )
    if found.checked and not any(sentence.rests_on.ad for sentence in found.sentences):
        said.append("Nothing in it is about this job yet. Name something from the ad.")
    return said
