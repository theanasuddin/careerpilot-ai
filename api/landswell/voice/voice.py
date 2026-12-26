"""How a text is to sound: one of the five tones or the person's own way, and what holds for each
of them.

The writer gets it as instructions and the checks as rules, so that nobody is told off for the way
they write.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Literal

from landswell.letters.text import contracted, in_good_english, names_of, written_out
from landswell.voice.measure import Manner
from landswell.voice.spelling import Spelling, spelled
from landswell.voice.tones import PLANS, SAID, TONES, Opening, Tone, ToneName

VoiceName = Literal["plain", "warm", "confident", "formal", "lively", "own"]
# "Dear Enfuce team" is friendlier than "Dear hiring team", as long as the name is short.
MAX_NAME_WORDS = 3
# Longer sentences than this get a remark, unless someone writes long ones.
LONG, LONGEST = 32, 42


@dataclass(frozen=True)
class Voice:
    # "own" only comes with what was measured.
    name: VoiceName = "plain"
    manner: Manner | None = None
    # Their own words, for a model to hear how they write.
    passages: tuple[str, ...] = ()
    # What holds in every tone.
    spelling: Spelling | None = None
    avoided: tuple[str, ...] = ()
    greeting: str | None = None
    goodbye: str | None = None
    # The words in their own texts. A letter may have them, whatever we think of them.
    familiar: frozenset[str] = frozenset()

    @property
    def is_own(self) -> bool:
        return self.name == "own" and self.manner is not None

    @cached_property
    def tone(self) -> Tone:
        """The tone, or the one that comes closest to how they write."""
        if self.name != "own":
            return TONES[self.name]
        return TONES[closest(self.manner) if self.manner else "plain"]

    @property
    def longest(self) -> int:
        """How many words a sentence may have before it gets a remark."""
        return min(max(LONG, self._manner.long + 4), LONGEST) if self._manner else LONG

    @property
    def _manner(self) -> Manner | None:
        return self.manner if self.is_own else None

    @property
    def uses_dashes(self) -> bool:
        return self._manner is not None and self._manner.dashes

    @property
    def begins_with_i(self) -> bool:
        """Whether every other sentence of theirs begins with "I"."""
        return self._manner is not None and self._manner.begins_with_i >= 0.5

    @property
    def exclaims(self) -> bool:
        return self._manner is not None and self._manner.exclaims

    @property
    def writes_out(self) -> bool:
        """Whether "I've" looks wrong in it."""
        return self._manner.contracts == "never" if self._manner else not self.tone.contracts

    def said(self, sentence: str) -> str:
        """A sentence from a model, with what a rule can put right about the way it sounds."""
        sentence = in_good_english(sentence)
        if self.writes_out:
            sentence = written_out(sentence)
        elif not self._manner or self._manner.contracts != "some":
            sentence = contracted(sentence)
        return spelled(sentence, self.spelling) if self.spelling else sentence

    # What a model hears

    @property
    def manners(self) -> Sequence[str]:
        """What's special about it, a line for each thing."""
        return _sound_of(self._manner) if self._manner else self.tone.sound

    @property
    def a_fix_has(self) -> int:
        """How many words a sentence that's written again may have."""
        return min(max(25, self._manner.long), 36) if self._manner else 25

    @property
    def sound(self) -> str:
        """The part of the instructions that says how it sounds."""
        *others, last = self.manners
        no = f"None of these: {_NEVER}."
        if self.avoided:
            no += f" And nothing that they never say themselves: {', '.join(self.avoided)}."
        lines = [*_FOR_ALL, *others, f"{last} {no}", self._marks, _NO_STOCK]
        return "\n".join(["How it sounds:", *(f"- {line}" for line in lines)])

    @property
    def _marks(self) -> str:
        """What stands between words."""
        manner = self._manner
        asks = manner.asks if manner else self.name in ("warm", "lively")
        fine = ["commas", "full stops", *(["question marks"] if asks else [])]
        never = []
        for is_theirs, what in (
            (manner and manner.dashes, "dashes"),
            (manner and manner.brackets, "brackets"),
            (manner and manner.semicolons, "semicolons"),
            (manner and manner.exclaims, "exclamation marks"),
        ):
            if is_theirs:
                fine.append(what)
            elif what != "semicolons":
                never.append(what)
        said = f"{_listed(fine)} only." if len(fine) == 2 else f"{_listed(fine)}, and no others."
        return f"{said[0].upper()}{said[1:]} No {', '.join([*never, 'lists'])} or bold."

    def examples(self, opens: Opening) -> str:
        """Two letters by hand. Two, because a model with one of them writes that one again."""
        parts = [_LIKE_THESE if not self.is_own else _WHAT_GOES_WHERE]
        for number, (plan, said, letter) in enumerate(
            zip(PLANS, SAID, self.tone.letters, strict=True), 1
        ):
            if opens == "reason":
                plan += f"\nSAID ABOUT THIS JOB: {said}"
            parts.append(f"PLAN {number}\n{plan}\n\nLETTER {number}\n{letter.text(opens)}")
        if self.their_own:
            parts.append(self.their_own)
        return "\n\n".join(parts)

    @property
    def their_own(self) -> str:
        """Their own passages, with what to make of them. Empty in another tone."""
        if not self.is_own or not self.passages:
            return ""
        many = "Two passages" if len(self.passages) > 1 else "A passage"
        return "\n\n".join(
            [
                f"THEIR OWN WRITING\n{many} this person wrote, about something else. {_ONE_HAND}",
                *(f'"{passage}"' for passage in self.passages),
            ]
        )

    # How it begins and ends

    def hello(self, company: str) -> str:
        word = self.greeting or (self._manner and self._manner.greeting) or self.tone.greeting
        names = [name for name in names_of(company) if len(name.split()) <= MAX_NAME_WORDS]
        return f"{word} {names[-1]} team," if names else f"{word} hiring team,"

    def bye(self, name: str | None) -> str:
        said = self.goodbye or (self._manner and self._manner.goodbye) or self.tone.goodbye
        return f"{said},\n{name}" if name else f"{said},"


def closest(manner: Manner) -> ToneName:
    """The tone whose letters show best what goes where for someone who writes like this."""
    if manner.contracts == "never":
        return "formal"
    if manner.length == "short" and (manner.asks or manner.exclaims):
        return "lively"
    return "plain"


_FOR_ALL = (
    "Each sentence grows out of the one before it. What something was for comes with what it was, "
    "and facts that belong together share a sentence. A row of short sentences that begin with "
    '"I" is a CV.',
    'Their numbers stay in. A reader remembers "from five hours to two" and forgets "much faster".',
    'What they did once says more than how they work in general, so leave out "I like clean code".',
    'What comes after a "because" explains what came before it. If it doesn\'t, leave it out.',
    "Nobody says that anything matches, fits, aligns, is relevant or is the same kind of work. The "
    "reader sees it.",
)
_NEVER = (
    "excited, passionate, thrilled, proven, extensive, strong, leverage, robust, seamless, ensure, "
    "impact, role, profile"
)
_NO_STOCK = (
    'No "I am writing to apply", no thanks, no praise for anyone, and no conclusion hung on a '
    'comma, such as ", which keeps the code reliable" or ", so nobody has to wait".'
)
_LIKE_THESE = (
    "Here are two for other people and other jobs. Write like this, and take over none of their "
    "facts."
)
_WHAT_GOES_WHERE = (
    "Here are two for other people and other jobs. They show what goes where. Take over none of "
    "their facts, and take how it sounds from the person's own writing below them."
)

_ONE_HAND = (
    "Write as if the same hand had written this one: sentences as long as these, the same small "
    "words, and the same way from one sentence to the next. Take over none of the facts and no "
    "whole phrase."
)


# Notes to a colleague can have six words in a sentence. A letter like that is a row of notes.
_SHORTEST = 9


def _sound_of(manner: Manner) -> list[str]:
    """What a model hears about someone's own way of writing."""
    usual = f"Sentences of about {max(manner.usual, _SHORTEST)} words"
    if manner.is_mixed:
        short, long = max(manner.short, _SHORTEST // 2), max(manner.long, 2 * _SHORTEST)
        usual += f", and never all alike: some have {short} and some {long}"
    said = [f"{usual}. That's how this person writes."]
    if manner.links:
        said.append("Now and then a sentence begins with And, But or So, because theirs do.")
    if manner.asks:
        said.append("They like to ask, so a question to the reader is welcome.")
    if manner.favourites:
        words = _listed([f'"{word}"' for word in manner.favourites])
        said.append(f"They often say {words}. That can be in it once or twice, where it fits.")
    match manner.contracts:
        case "never":
            said.append("Everyday words, each of them written out: I have, I do not, you are.")
        case "some":
            said.append('Everyday words. Both "I\'ve" and "I have" sound like them.')
        case _:
            said.append("Everyday words and contractions: I've, I haven't, you're.")
    return said


def familiar_words(texts: Sequence[str]) -> frozenset[str]:
    return frozenset(
        word.lower() for text in texts for word in re.findall(r"[A-Za-z][a-z'\u2019-]+", text)
    )


def _listed(words: Sequence[str]) -> str:
    return f"{', '.join(words[:-1])} and {words[-1]}" if len(words) > 1 else words[0]
