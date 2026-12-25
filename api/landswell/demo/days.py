"""The days of the demo's story, counted from today, so that it always ends today.

An employer who'd have called on a Saturday did so on Friday.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Helsinki")
# Employers call on workdays between these. The rest of her search happens in the evening.
OFFICE_HOURS = range(9, 18)
# Finland's holidays that don't move, and the day before Christmas.
_HOLIDAYS = {(1, 1), (1, 6), (5, 1), (12, 6), (12, 24), (12, 25), (12, 26)}


def moment(today: date, days: int, at: time) -> datetime:
    """So many days ago."""
    day = today - timedelta(days=days)
    if at.hour in OFFICE_HOURS:
        day = _workday(day, -1)
    return datetime.combine(day, at, ZONE)


def soon(today: date, days: int) -> date:
    """A workday in so many days or a little earlier. When there's none left, it's later."""
    day = today + timedelta(days=days)
    before = _workday(day, -1)
    return before if before > today else _workday(day, 1)


def _workday(day: date, step: int) -> date:
    """This day if people work on it, or else the last one before it or the first one after."""
    while day.weekday() > 4 or (day.month, day.day) in _HOLIDAYS:
        day += timedelta(days=step)
    return day
