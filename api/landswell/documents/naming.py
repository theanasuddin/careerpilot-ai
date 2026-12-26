"""What a file is called when someone takes it along: "Mira-Lind-CV-Kaarnavene-Labs.pdf".

They attach it the way it is. So the name says whose it is, what it is and who it's for, and it has
only plain letters, numbers and hyphens. Some forms and mail programs stumble over anything else.
"""

import re
import unicodedata
from typing import Literal

from landswell.cv.wording import PaperLanguage

# What comes after whose it is and what it is: nothing more, the employer, or the job as well.
FileNames = Literal["short", "company", "job"]

# Each part of a name gets at most so many letters, and ends with a whole word.
_ROOM = 48
# These don't come apart into a letter and its mark.
_LETTERS = str.maketrans(
    {"ß": "ss", "æ": "ae", "Æ": "Ae", "ø": "o", "Ø": "O", "œ": "oe", "Œ": "Oe", "ł": "l"}
    | {"Ł": "L", "đ": "d", "Đ": "D", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th", "\u0131": "i"}
)
# People in Germany write them this way when they have to do without the dots.
_IN_GERMAN = str.maketrans(
    {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue"},
)
_MARKED = re.compile(r"([A-Za-z])[\u0300-\u036f]+")
# Without its sign, C++ would be C.
_WITH_SIGNS = (
    (re.compile(r"\bC\+\+", re.I), "Cpp"),
    (re.compile(r"\b([CF])#", re.I), r"\1-Sharp"),
)
# "R&D" and "Domino's" stay one word.
_WITHIN = re.compile(r"(?<=\w)['\u2019&](?=\w)")
# "Developer (m/f/d)" is any developer.
_FOR_ANYONE = re.compile(
    r"\(\s*(?:all genders|(?:[a-zåäö*]{1,3}\s*[/|,]\s*)+[a-zåäö*]{1,3})\s*\)", re.I
)
_SMALL = {"a", "an", "and", "at", "for", "in", "of", "on", "the", "to", "with"}


def name_of_file(*parts: str, written: PaperLanguage = "en") -> str:
    """Without its ending. Parts that say nothing are left out."""
    return "-".join(word for part in parts for word in _words(part, written))


def _words(text: str, written: PaperLanguage) -> list[str]:
    text = _FOR_ANYONE.sub(" ", text)
    for sign, word in _WITH_SIGNS:
        text = sign.sub(word, text)
    text = _plain(_WITHIN.sub("", text), written)
    # Letters of any script stay, with the marks that belong to them.
    apart = "".join(" " if unicodedata.category(each)[0] in "PSZC" else each for each in text)
    words = [word if word in _SMALL else _with_capital(word) for word in apart.split()]
    while len("-".join(words)) > _ROOM and len(words) > 1:
        words.pop()
    return [word[:_ROOM] for word in words]


def _with_capital(word: str) -> str:
    """Whoever writes a capital somewhere else means it: iLOQ stays iLOQ."""
    return word[0].upper() + word[1:] if word.islower() else word


def _plain(text: str, written: PaperLanguage) -> str:
    """Mäkinen is Makinen, and Müller is Mueller in German."""
    text = unicodedata.normalize("NFC", text)
    if written == "de":
        text = text.translate(_IN_GERMAN)
    apart = unicodedata.normalize("NFKD", text.translate(_LETTERS))
    return unicodedata.normalize("NFC", _MARKED.sub(r"\1", apart))
