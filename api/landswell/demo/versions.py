"""Which version of the story something was made for. What was made for another one is made
again.
"""

import hashlib
from collections.abc import Mapping
from typing import Any

from landswell.demo.story import (
    BOARD,
    HER_TEXTS,
    MADE_UP,
    PAPERS,
    SAVED_LATELY,
    SEARCHES,
    SIGNATURE,
)
from landswell.interviews import coach, wording
from landswell.letters import instructions
from landswell.profile import sample
from landswell.voice.tones import Opening
from landswell.voice.voice import VoiceName
from landswell.voice.writing import Writing

# Raise this when stage.py makes something else of the same story, or when a model's part in it
# would turn out another way now.
STAGE_VERSION = 8


def _version(*told: Any) -> str:
    """Another one when what's told has changed."""
    return hashlib.sha256(repr(told).encode()).hexdigest()[:12]


_PERSON = [getattr(sample, name) for name in sorted(vars(sample)) if name.startswith("SAMPLE")]
# What the agent sees of it. Its runs are recorded again when this changes.
VERSION = _version(STAGE_VERSION, (BOARD, SAVED_LATELY, MADE_UP), _PERSON)
# The same for the questions of her next interview, by what a model gets told.
INTERVIEW_VERSION = _version(VERSION, wording.SYSTEM, coach.SYSTEM)


def _letter_version(tone: VoiceName, opens: Opening) -> str:
    voice = Writing(samples=tuple(text for _, text in HER_TEXTS)).voice(tone)
    told = instructions.for_a_letter(voice, opens), instructions.for_a_fix(voice)
    return _version(VERSION, told)


_THE_OTHERS: tuple[VoiceName, ...] = ("warm", "confident", "formal", "lively")
# The letters that visitors can watch being written, in the order they're recorded. Her own
# reason for wanting a job is something only she could say.
_LETTERS: tuple[tuple[VoiceName, Opening], ...] = (
    ("plain", "them"),
    ("own", "them"),
    ("own", "work"),
    ("plain", "work"),
    *((tone, "them") for tone in _THE_OTHERS),
    *((tone, "work") for tone in _THE_OTHERS),
)
LETTER_VERSIONS: Mapping[tuple[VoiceName, Opening], str] = {
    each: _letter_version(*each) for each in _LETTERS
}
ON_STAGE = _version(LETTER_VERSIONS, INTERVIEW_VERSION, SEARCHES, SIGNATURE, HER_TEXTS, PAPERS)
