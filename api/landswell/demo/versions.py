"""Which version of the story something was made for. What was made for another one is made
again.
"""

import hashlib
from typing import Any

from landswell.demo.story import BOARD, MADE_UP, SAVED_LATELY, SEARCHES, SIGNATURE
from landswell.interviews import coach, wording
from landswell.letters.write import SYSTEM
from landswell.profile import sample

# Raise this when stage.py makes something else of the same story, or when a model's part in it
# would turn out another way now.
STAGE_VERSION = 8


def _version(*told: Any) -> str:
    """Another one when what's told has changed."""
    return hashlib.sha256(repr(told).encode()).hexdigest()[:12]


_PERSON = [getattr(sample, name) for name in sorted(vars(sample)) if name.startswith("SAMPLE")]
# What the agent sees of it. Its runs are recorded again when this changes.
VERSION = _version(STAGE_VERSION, (BOARD, SAVED_LATELY, MADE_UP), _PERSON)
# The same for the letter that visitors can watch being written, and for the questions of her
# next interview, by what a model gets told.
LETTER_VERSION = _version(VERSION, SYSTEM)
INTERVIEW_VERSION = _version(VERSION, wording.SYSTEM, coach.SYSTEM)
ON_STAGE = _version(LETTER_VERSION, INTERVIEW_VERSION, SEARCHES, SIGNATURE)
