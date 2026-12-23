"""The day on which someone applied, in their own words: "yesterday", "last Friday", "3 December".

Models leave the day out now and then, or count wrong. What the person wrote decides.
"""

import re
from collections.abc import Iterable, Iterator
from datetime import date, timedelta

from careerpilot.letters.text import sentences_of
from careerpilot.reading.dates import days_in

_NUMBERS = ("a", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_AGO = re.compile(
    r"\b(?:(?P<today>today|just now|this (?:morning|afternoon|evening))|"
    r"(?P<earlier>the day before yesterday)|(?P<yesterday>yesterday|last night)|"
    rf"(?P<count>\d{{1,2}}|one|{'|'.join(_NUMBERS)}) (?P<unit>day|week)s? ago|"
    rf"(?P<weekday>{'|'.join(_WEEKDAYS)}))\b",
    re.IGNORECASE,
)
_APPLIED = re.compile(r"\b(?:applied|submitted|sent)\b", re.IGNORECASE)
# Where the next thing begins: "I applied yesterday, and they called me on Monday".
_NEXT = re.compile(
    r"[;:]|,? (?:and|but|so) (?:I|I'm|I've|we|they|the|my|there|have|had|got|now|next)\b",
    re.IGNORECASE,
)
# "Yesterday I finally applied"
_CLOSE = 25


def applied_when(texts: Iterable[str], today: date) -> date | None:
    """None when they don't say, or name more than one day."""
    for text in texts:
        found = {
            day
            for line in text.splitlines()
            for sentence in sentences_of(line)
            for day in _in_sentence(sentence, today)
        }
        if found:
            return found.pop() if len(found) == 1 else None
    return None


def _in_sentence(sentence: str, today: date) -> Iterator[date]:
    named = [(start, end, day) for start, end, day in _named(sentence, today) if day <= today]
    for verb in _APPLIED.finditer(sentence):
        ends = _NEXT.search(sentence, verb.end())
        after = [day for start, _, day in named if verb.end() <= start < _start(ends, sentence)]
        before = [day for _, end, day in named if 0 <= verb.start() - end <= _CLOSE]
        yield from after or before


def _start(found: re.Match[str] | None, sentence: str) -> int:
    return found.start() if found else len(sentence)


def _named(sentence: str, today: date) -> Iterator[tuple[int, int, date]]:
    for found in _AGO.finditer(sentence):
        if found["today"]:
            days = 0
        elif found["yesterday"]:
            days = 1
        elif found["earlier"]:
            days = 2
        elif weekday := found["weekday"]:
            days = (today.weekday() - _WEEKDAYS.index(weekday.lower())) % 7 or 7
        else:
            days = _count(found["count"].lower()) * (7 if found["unit"].lower() == "week" else 1)
        yield found.start(), found.end(), today - timedelta(days=days)
    for named in days_in(sentence):
        day = named.in_year(named.year or today.year)
        if day and day > today and not named.year:
            day = named.in_year(today.year - 1)
        if day:
            yield named.start, named.end, day


def _count(said: str) -> int:
    if said.isdigit():
        return int(said)
    return 1 if said == "one" else _NUMBERS.index(said) + 1
