"""A text of someone's own, in a file or pasted, and what to call it."""

import re

from landswell.ads.files import Drawn, UnknownKind, open_files
from landswell.documents.extract import UnreadableFile
from landswell.voice.measure import paragraphs_of

MOST_TITLE = 60
_ENDING = re.compile(r"\.(?:pdf|docx|txt|md|text|eml|html?|mht(?:ml)?)$", re.IGNORECASE)
_BETWEEN = re.compile(r"[\s_]+|(?<=\w)-(?=\w)")


def text_in(data: bytes) -> str:
    """Raises UnreadableFile."""
    try:
        opened = open_files([data])
    except UnknownKind:
        opened = None
    if opened is None or isinstance(opened, Drawn):
        raise UnreadableFile(
            "We can read PDF, Word (.docx) and text files here. You can also paste the text."
        )
    return opened.text


def title_of_file(name: str) -> str:
    """ "Letter_to-Kide.docx" is "Letter to Kide"."""
    return _cut(_BETWEEN.sub(" ", _ENDING.sub("", name)).strip())


def title_of_text(text: str) -> str:
    """Its first words."""
    return _cut(next(iter(paragraphs_of(text)), text).strip())


def _cut(title: str) -> str:
    if len(title) <= MOST_TITLE:
        return title
    return title[:MOST_TITLE].rsplit(" ", 1)[0].rstrip(" ,;:.") + "\u2026"
