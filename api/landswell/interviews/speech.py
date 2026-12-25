"""Writing down an answer that someone says out loud.

The recording goes to a model in memory and isn't kept, neither here nor there. Browsers can
write down speech themselves, but Chrome sends it to Google for that, Firefox can't do it on a
phone, and all of them struggle with accents. So there's one way for everyone.
"""

import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.interviews.topics import Asked
from landswell.letters.claims import Grounds
from landswell.letters.text import as_people_say, words_in
from landswell.llm.grounding import skills_in
from landswell.llm.providers import Heard, Recording
from landswell.llm.router import listen
from landswell.reading.skills import catalog, is_a_kind_of_work

# Vercel takes 4.5 MB at most. Three minutes of speech are under one.
MAX_BYTES = 4_000_000
LONGEST = 200
SECONDS = 45.0
# Whisper reads about 224 tokens of a hint.
MOST_NAMES, MOST_PLACES = 24, 4
FEWEST_WORDS = 2

# A model that hears nobody makes something up. These two numbers tell.
_SILENT, _GUESSED = 0.6, -0.8
# What it likes to make up, because so many of the films it learned from end like this.
_PHANTOM = re.compile(
    r"^(?:thank you(?: (?:so much|very much))?(?: for watching)?|thanks for watching|bye|you|"
    r"subtitles by .*|please subscribe.*|\W*)[.!]*$",
    re.IGNORECASE,
)
_KINDS: tuple[tuple[bytes, int, str, str], ...] = (
    (b"\x1a\x45\xdf\xa3", 0, "webm", "audio/webm"),
    (b"OggS", 0, "ogg", "audio/ogg"),
    (b"ftyp", 4, "m4a", "audio/mp4"),
    (b"RIFF", 0, "wav", "audio/wav"),
)


class NotARecording(Exception):
    """It isn't one of the kinds that browsers make."""


class NothingHeard(Exception):
    """Nobody says anything in it."""


@dataclass(frozen=True)
class Answered:
    text: str
    seconds: int


async def hear(
    session: AsyncSession,
    settings: Settings,
    data: bytes,
    asked: Asked,
    grounds: Grounds,
    *,
    language: str = "en",
    user_id: uuid.UUID | None,
) -> Answered:
    """What someone says. Commits. Raises NotARecording, NothingHeard or NoModelAvailable."""
    found = await listen(
        session, settings, "hear_answer", _as_recording(data),
        language=language, hint=hint_for(asked, grounds), user_id=user_id, seconds=SECONDS,
    )  # fmt: skip
    return Answered(what_was_said(found.value), round(found.value.seconds))


def _as_recording(data: bytes) -> Recording:
    for mark, at, ending, mime_type in _KINDS:
        if data[at : at + len(mark)] == mark:
            return Recording(f"answer.{ending}", mime_type, data)
    raise NotARecording


def what_was_said(heard: Heard) -> str:
    said = [
        each.text
        for each in heard.passages
        if not (each.silence > _SILENT and each.certainty < _GUESSED)
    ]
    text = " ".join(" ".join(said).split())
    if words_in(text) < FEWEST_WORDS or (len(said) <= 1 and _PHANTOM.match(text)):
        raise NothingHeard
    return text


def hint_for(asked: Asked, grounds: Grounds) -> str:
    """The names that may come up, in the kind of sentence people say aloud. With an "um" in it,
    the model leaves theirs in as well."""
    tools = list(_first(_tools(asked, grounds), MOST_NAMES))
    places = [as_people_say(entry.place) for entry in grounds.entries if entry.place]
    places = [as_people_say(grounds.company), *dict.fromkeys(places)][: MOST_PLACES + 1]
    said = f"So, um, at {_and(places)} it's, you know, "
    return f"{said}{', '.join(tools)}, basically." if tools else f"{said}like this, basically."


def _tools(asked: Asked, grounds: Grounds) -> Iterable[str]:
    """Those the question and the profile name, and then the ad's."""
    about = skills_in(asked.question, grounds.about)
    names = catalog().skills
    for slug in [*sorted(about), *sorted(grounds.skills), *sorted(grounds.asked)]:
        if slug in names and not is_a_kind_of_work(names[slug].name):
            yield names[slug].name


def _first(names: Iterable[str], most: int) -> Sequence[str]:
    return list(dict.fromkeys(names))[:most]


def _and(names: Sequence[str]) -> str:
    *others, last = names
    return f"{', '.join(others)} and {last}" if others else last
