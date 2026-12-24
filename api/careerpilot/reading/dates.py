"""Days that a text names: "7 January", "January 6th, 2027", "31.1.2027", "31. tammikuuta"."""

import calendar
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Self

_MONTHS: dict[str, int] = {
    name: number
    for number, names in enumerate(
        (
            "january jan tammikuuta tammikuun januari januar",
            "february feb helmikuuta helmikuun februari februar",
            "march mar maaliskuuta maaliskuun mars marts märz",
            "april apr huhtikuuta huhtikuun",
            "may toukokuuta toukokuun maj mai",
            "june jun kesäkuuta kesäkuun juni",
            "july jul heinäkuuta heinäkuun juli",
            "august aug elokuuta elokuun augusti",
            "september sep sept syyskuuta syyskuun",
            "october oct lokakuuta lokakuun oktober okt",
            "november nov marraskuuta marraskuun",
            "december dec joulukuuta joulukuun dezember dez",
        ),
        1,
    )
    for name in names.split()
}
_MONTH = rf"(?P<month>{'|'.join(sorted(_MONTHS, key=len, reverse=True))})\b\.?"
_DAY = r"(?P<day>\d{1,2})"
_YEAR = r"(?:\s*,?\s*(?P<year>20\d\d)\b)?"
_DATES = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        # "7 January", "31st of December, 2026", "31. tammikuuta"
        rf"(?<![\d.,]){_DAY}(?:st|nd|rd|th|\.)?\s*(?:of\s+)?{_MONTH}{_YEAR}",
        # "January 6th, 2027"
        rf"\b{_MONTH}\s+{_DAY}(?:st|nd|rd|th)?\b(?!\s*(?:-|\u2013|:)?\s*\d{{1,2}}\b(?!\s*,?\s*20)){_YEAR}",
        # "31.1.2027", and "31.1." as Finnish ads write it
        r"(?<![\d.,])(?P<day>\d{1,2})\.\s?(?P<month>\d{1,2})\.(?:\s?(?P<year>20\d\d)\b|(?!\s?\d))",
        r"\b(?P<year>20\d\d)-(?P<month>\d{2})-(?P<day>\d{2})\b",
        r"(?<![\d/])(?P<day>\d{1,2})/(?P<month>\d{1,2})/(?P<year>20\d\d)\b",
    )
)


# "The end of January", "tammikuun loppuun"
_MONTHS_END = re.compile(
    rf"\bend of (?P<month>{'|'.join(sorted(_MONTHS, key=len, reverse=True))})\b\.?{_YEAR}|"
    r"\b(?P<kuu>\w+kuun) (?:(?P<vuosi>20\d\d) )?lop(?:puun|ussa)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NamedDay:
    """A day in a text, from `start` to `end`. Many leave out the year. The last day of a month
    has no number of its own."""

    start: int
    end: int
    month: int
    day: int | None
    year: int | None

    def same_as(self, other: Self) -> bool:
        """Whether both can be the same day. "The end of January" is the 31st."""
        if self.year and other.year and self.year != other.year:
            return False
        year = self.year or other.year or 2028  # which has a 29 February
        return (day := self.in_year(year)) is not None and day == other.in_year(year)

    def in_year(self, year: int) -> date | None:
        """None for the 31st of February."""
        try:
            return date(year, self.month, self.day or calendar.monthrange(year, self.month)[1])
        except ValueError:
            return None


def days_in(text: str) -> Iterator[NamedDay]:
    """Those with the month's name come first."""
    for pattern in _DATES:
        for found in pattern.finditer(text):
            month = found["month"].lower()
            yield NamedDay(
                found.start(),
                found.end(),
                int(month) if month.isdigit() else _MONTHS[month],
                int(found["day"]),
                int(found["year"]) if found["year"] else None,
            )
    for found in _MONTHS_END.finditer(text):
        name, year = found["month"] or found["kuu"], found["year"] or found["vuosi"]
        if month := _MONTHS.get(name.lower()):
            yield NamedDay(found.start(), found.end(), month, None, int(year) if year else None)
