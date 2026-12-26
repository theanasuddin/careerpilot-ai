"""What we know about how someone writes: their own texts, what the rules measured in them, and
what they said about it."""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from landswell.voice.measure import (
    MOST_FAVOURITES,
    Contracts,
    Corrections,
    Length,
    Manner,
    corrected,
    measure,
)
from landswell.voice.passages import HOW_MANY, passages_in
from landswell.voice.spelling import Spelling
from landswell.voice.suggest import Suggestion
from landswell.voice.voice import Voice, VoiceName, familiar_words

# "ad" is whatever suits the ad.
ToneChoice = Literal["ad", "plain", "warm", "confident", "formal", "lively", "own"]
SpellingChoice = Literal["ad", "british", "american"]
Greeting = Literal["Dear", "Hello", "Hi"]
Goodbye = Literal[
    "Kind regards", "Best regards", "Warm regards", "Best wishes", "Yours sincerely", "Best"
]
Word = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=40)]
Passage = Annotated[str, StringConstraints(max_length=2_000)]
MOST_AVOIDED = 20
# More texts than this show nothing new.
MOST_SAMPLES = 5


class Says(BaseModel):
    """Where what we measured isn't how they see it."""

    length: Length | None = None
    contracts: Contracts | None = None
    links: bool | None = None
    asks: bool | None = None
    exclaims: bool | None = None
    dashes: bool | None = None
    favourites: Annotated[list[Word] | None, Field(max_length=MOST_FAVOURITES)] = None


class WritingChoices(BaseModel):
    # Without a choice it's their own way, as soon as there's enough to go by.
    tone: ToneChoice | None = None
    # These hold in every tone.
    spelling: SpellingChoice = "ad"
    avoided: Annotated[list[Word], Field(max_length=MOST_AVOIDED)] = []
    greeting: Greeting | None = None
    goodbye: Goodbye | None = None
    # These are about their own way.
    says: Says = Says()
    # What a model gets to read. Without a choice it's what shows it best.
    passages: Annotated[list[Passage] | None, Field(max_length=HOW_MANY)] = None


@dataclass(frozen=True)
class Writing:
    choices: WritingChoices = field(default_factory=WritingChoices)
    samples: tuple[str, ...] = ()

    @cached_property
    def found(self) -> Manner | None:
        """What the rules measured. None when there's too little to go by."""
        return measure(self.samples)

    @cached_property
    def manner(self) -> Manner | None:
        """The same with what they put right."""
        if self.found is None:
            return None
        says = self.choices.says.model_dump(exclude={"favourites"})
        words = self.choices.says.favourites
        favourites = None if words is None else tuple(words)
        return corrected(self.found, Corrections(**says, favourites=favourites))

    @cached_property
    def all_passages(self) -> tuple[str, ...]:
        """What they can pick from."""
        return tuple(passages_in(self.samples)) if self.found else ()

    @cached_property
    def passages(self) -> tuple[str, ...]:
        """What a model gets to read."""
        picked = [each for each in self.all_passages if each in (self.choices.passages or ())]
        return tuple(picked or self.all_passages[:HOW_MANY])

    @property
    def usual(self) -> ToneChoice:
        """What a new letter gets when nobody says anything."""
        if self.found is None:
            return "ad" if self.choices.tone in (None, "own") else self.choices.tone
        return self.choices.tone or "own"

    def tone_for(self, ad: Suggestion) -> VoiceName:
        return ad.tone if self.usual == "ad" else self.usual

    def voice(
        self, name: VoiceName, spelling_of_ad: Callable[[], Spelling | None] = lambda: None
    ) -> Voice:
        """A tone with everything that holds for this person."""
        choices = self.choices
        own = self.manner if name == "own" else None
        spelling = (
            choices.spelling
            if choices.spelling != "ad"
            else (own.spelling if own else None) or spelling_of_ad()
        )
        return Voice(
            name="plain" if name == "own" and own is None else name,
            manner=own,
            passages=self.passages if own else (),
            spelling=spelling,
            avoided=tuple(choices.avoided),
            greeting=choices.greeting,
            goodbye=choices.goodbye,
            familiar=familiar_words(self.samples) if own else frozenset(),
        )
