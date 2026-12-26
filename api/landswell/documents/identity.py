"""Personal identity codes and birth dates in a text.

Work certificates and diplomas often carry them, and no employer needs one before there's a
contract. A file with an identity code never goes to a model, so what only looks like one counts as
one when it stands behind a name such as "henkilötunnus", or has the shape that nothing else has.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Literal

PrivateKind = Literal["identity_code", "birth_date"]


@dataclass(frozen=True)
class Private:
    kind: PrivateKind
    start: int
    end: int


# Finland's has the day, a sign for the century, three digits, and a character that's worked out
# from the rest: 131052-308T. Since 2023 the sign can be one of these letters, too.
_FINNISH = re.compile(r"(?<![\w-])(\d{6})([-+A-FU-Y])(\d{3})([0-9A-Y])(?![\w-])")
_FINNISH_CHECK = "0123456789ABCDEFHJKLMNPRSTUVWXY"
# Sweden's and Denmark's: 850709-9805, 19850709-9805 and 010190-1236
_WITH_HYPHEN = re.compile(r"(?<![\w-])((?:19|20)?\d{6})[-+](\d{4})(?![\w-])")
_TWELVE = re.compile(r"(?<![\w-])((?:19|20)\d{6})(\d{4})(?![\w-])")
# Norway's, Estonia's and Lithuania's have eleven digits.
_ELEVEN = re.compile(r"(?<![\w-])(\d{6})\s?(\d{5})(?![\w-])")

_LABEL = re.compile(
    r"(?:\b(?:personal )?identity (?:code|number)|\b(?:personal|national) (?:id|identification|"
    r"identity)(?: card)?(?: (?:code|number|no\.?))?|\bpersonal code|\bnid(?: no\.?)?|"
    r"\bpassport(?: (?:no\.?|number|nr\.?))|\bsocial security (?:no\.?|number)|\bssn\b|"
    r"\bhenkilötunnus|\bhetu\b|\bsosiaaliturvatunnus|\bsotu\b|\bpassin numero|"
    r"\bperson(?:nummer|beteckning)|\bsamordningsnummer|\bpassnummer|"
    r"\bfødselsnummer|\bpersonnummer|\bcpr(?:-?(?:nr\.?|nummer))?\b|\bisikukood|\basmens kodas|"
    r"\bsteuer(?:liche )?[- ]?(?:id(?:entifikationsnummer)?|nummer)\b|\bpersonalausweis(?:nummer)?|"
    r"\b(?:sozial|renten)versicherungsnummer|\bpesel\b|\bburgerservicenummer|\bbsn\b)"
    r"\s*[:.#\u2013-]*\s*",
    re.IGNORECASE,
)
# What stands behind such a name: at least five digits, with letters or signs in between.
_LABELLED = re.compile(
    r"(?=[A-Z]{0,3} ?(?:[^\d\n]?\d){5})[A-Z]{0,3} ?\d[\dA-Z]*"
    r"(?:[ .+/-](?:\d[\dA-Z]*|[A-Z](?= \d))){0,6}"
)

_MONTH = r"[^\W\d_]{3,12}"
_DATE = (
    r"(?:\d{1,2}\s?[./-]\s?\d{1,2}\s?[./-]\s?\d{2,4}|\d{4}-\d{2}-\d{2}|"
    rf"\d{{1,2}}\.?(?:st|nd|rd|th)?\s{_MONTH},?\s\d{{4}}|{_MONTH}\s\d{{1,2}},?\s\d{{4}}|\d{{4}})"
)
BIRTH_DATE = re.compile(
    r"(?:\b(?:born|date of birth|birth ?date|birthday|d\.?o\.?b\.?|syntynyt|syntymäaika|synt\.|"
    r"född|födelsedatum|født|fødselsdato|geboren|geburtsdatum)|(?<![\w.])s\.)"
    rf"\s*:?\s*(?:(?:on|am|den|in)\s)?{_DATE}",
    re.IGNORECASE,
)


def private_in(text: str) -> list[Private]:
    """In the order they stand there, without two at the same place."""
    result: list[Private] = []
    codes = sorted(_codes(text), key=lambda span: (span[0], -span[1]))
    births = [birth.span() for birth in BIRTH_DATE.finditer(text)]
    found: list[tuple[PrivateKind, tuple[int, int]]] = [
        *(("identity_code", span) for span in codes),
        *(("birth_date", span) for span in births),
    ]
    for kind, (start, end) in found:
        if all(end <= each.start or start >= each.end for each in result):
            result.append(Private(kind, start, end))
    return sorted(result, key=lambda each: each.start)


def has_identity_code(text: str) -> bool:
    return next(_codes(text), None) is not None


def without_codes(text: str) -> str:
    """The same text, with "[identity code]" for each. The number of lines stays."""
    for each in reversed(private_in(text)):
        if each.kind == "identity_code":
            text = f"{text[: each.start]}[identity code]{text[each.end :]}"
    return text


def _codes(text: str) -> Iterator[tuple[int, int]]:
    for name in _LABEL.finditer(text):
        # The code can stand on the next line, as in a form.
        if code := _LABELLED.match(text, name.end()):
            yield code.span()
    for code in _FINNISH.finditer(text):
        day, _, number, check = code.groups()
        finnish = check.isalpha() or _finnish(day, number, check)
        if _is_day(day[:2], day[2:4]) and finnish:
            yield code.span()
    for pattern in (_WITH_HYPHEN, _TWELVE):
        for code in pattern.finditer(text):
            if _swedish_or_danish(*code.groups()):
                yield code.span()
    for code in _ELEVEN.finditer(text):
        digits = code[1] + code[2]
        if _norwegian(digits) or _baltic(digits):
            yield code.span()


def _is_day(day: str, month: str, year: str | None = None) -> bool:
    try:
        date(int(year) if year else 2000, int(month), int(day))
    except ValueError:
        return False
    return True


def _finnish(day: str, number: str, check: str) -> bool:
    return _FINNISH_CHECK[int(day + number) % 31] == check


def _swedish_or_danish(day: str, number: str) -> bool:
    six = day[-6:]
    # People without a number of their own get one with 60 added to the day.
    born = int(six[4:]) % 60
    if _is_day(str(born), six[2:4]) and _luhn(six + number):
        return True
    weights = (4, 3, 2, 7, 6, 5, 4, 3, 2, 1)
    whole = six + number
    return (
        len(day) == 6
        and _is_day(six[:2], six[2:4])
        and sum(int(digit) * weight for digit, weight in zip(whole, weights, strict=True)) % 11 == 0
    )


def _luhn(digits: str) -> bool:
    doubled = (int(digit) * (2 - place % 2) for place, digit in enumerate(digits))
    return sum(each // 10 + each % 10 for each in doubled) % 10 == 0


def _norwegian(digits: str) -> bool:
    # Forty is added to the day for people who are there for a while.
    if not _is_day(str(int(digits[:2]) % 40), digits[2:4]):
        return False
    numbers = [int(digit) for digit in digits]
    return all(
        sum(number * weight for number, weight in zip(numbers, weights, strict=False)) % 11 == 0
        for weights in ((3, 7, 6, 1, 8, 9, 4, 5, 2, 1), (5, 4, 3, 2, 7, 6, 5, 4, 3, 2, 1))
    )


def _baltic(digits: str) -> bool:
    """One digit for the century, the day as YYMMDD, a number, and a check."""
    if digits[0] not in "123456" or not _is_day(digits[5:7], digits[3:5]):
        return False
    numbers = [int(digit) for digit in digits]
    for weights in ((1, 2, 3, 4, 5, 6, 7, 8, 9, 1), (3, 4, 5, 6, 7, 8, 9, 1, 2, 3)):
        check = sum(n * weight for n, weight in zip(numbers[:10], weights, strict=True)) % 11
        if check < 10:
            return check == numbers[10]
    return numbers[10] == 0
