"""Numbers the way people write them: "300", "12,000", "10k", "2.5 million", "twenty-five".

Two of them say the same when `digits_of` gives the same.
"""

import re
from decimal import Decimal
from functools import lru_cache

_UP_TO_NINE = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9,
}  # fmt: skip
_TEENS = {
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}  # fmt: skip
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90,
}  # fmt: skip
_WORDS = _UP_TO_NINE | _TEENS | _TENS
_SMALL_SCALES = {"dozen": 12, "hundred": 100}
_LARGE_SCALES = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
_SHORT_SCALES = {"k": 1_000, "m": 1_000_000, "bn": 1_000_000_000}
_SCALES = _SMALL_SCALES | _LARGE_SCALES


def _one_of(words: dict[str, int]) -> str:
    return f"(?:{'|'.join(words)})"


_A_SCALE = rf"{_one_of(_SCALES)}\b"
_UP_TO_99 = (
    rf"(?:{_one_of(_TENS)}(?:[- ]{_one_of(_UP_TO_NINE)})?|{_one_of(_TEENS)}|"
    # "One of them" counts nothing.
    rf"(?!one\b){_one_of(_UP_TO_NINE)})\b"
)
# These are pieces of patterns that ignore case. "A few hundred" isn't a number, and the
# "million" of "2.5 million" belongs to the digits.
IN_WORDS = (
    rf"(?:(?:{_UP_TO_99}(?: and a half(?= {_A_SCALE}))?|(?:half )?an?(?= {_A_SCALE})|"
    rf"one(?= {_A_SCALE}))(?:(?: {_A_SCALE})+(?:(?: and)? {_UP_TO_99}(?: {_A_SCALE})*)*)?|"
    rf"(?<!few )(?<!several )(?<!couple of )(?<!couple )(?<!\d ){_A_SCALE})"
)
_GROUPED = r"\d{1,3}(?:[, \u00a0\u202f]\d{3})+(?!\d)"
# "2.5", and "3.12.1" for a version.
IN_DIGITS = rf"(?:{_GROUPED}|\d+(?:[.,]\d+)*)(?: ?{_A_SCALE}|(?:k|bn|(?-i:M))\b)?"
_WITH_DIGITS = re.compile(IN_DIGITS, re.IGNORECASE)
_NUMBER = re.compile(rf"{IN_DIGITS}|\b{IN_WORDS}", re.IGNORECASE)


def written_in_digits(text: str) -> list[str]:
    """Those of a text that begin with a digit, the way they stand there."""
    return _WITH_DIGITS.findall(text)


@lru_cache(maxsize=4096)
def numbers_in(text: str) -> frozenset[str]:
    """The numbers of a text by their digits: {"300", "2500000"}."""
    return frozenset(map(digits_of, _NUMBER.findall(text)))


def digits_of(number: str) -> str:
    """ "12000" for "12,000", "12k" and "twelve thousand"."""
    said = re.match(rf"{_GROUPED}|\d[\d.,]*", number)
    if said is None:
        return _as_digits(_counted(number))
    digits, scale = said[0], number[said.end() :].strip().lower()
    digits = re.sub(r"\D", "", digits) if re.fullmatch(_GROUPED, digits) else digits
    digits = digits.replace(",", ".")
    return _as_digits(Decimal(digits) * (_SCALES | _SHORT_SCALES)[scale]) if scale else digits


def _counted(number: str) -> Decimal:
    total = part = Decimal(0)
    for word in re.findall(r"[a-z]+", number.lower()):
        if word in _LARGE_SCALES:
            total += (part or 1) * _LARGE_SCALES[word]
            part = Decimal(0)
        elif word in _SMALL_SCALES:
            part = (part or 1) * _SMALL_SCALES[word]
        elif word == "half":
            part += Decimal("0.5")
        else:
            part += _WORDS.get(word, 0)
    return total + part


def _as_digits(value: Decimal) -> str:
    return f"{value.normalize():f}"
