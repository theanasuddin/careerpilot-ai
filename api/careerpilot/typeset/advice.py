"""How many pages suit someone's CV.

In Finland the advice is one page or two: the job service recommends two at most, and so do the
universities. One is usual for people who haven't worked for long. Decision 10 has the sources.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

from careerpilot.db.models import ProfileItem
from careerpilot.matching.person import months_of

MOST_ADVISED = 2
# What takes more than this for each page they'd have would get too small.
_READABLE = 1.7
# Of work, in years.
_EARLY = 5
# So little more than a page that nobody sees what was done to save the second one.
_NEARLY = 1.3


@dataclass(frozen=True)
class Advice:
    # None when only leaving something out would help.
    pages: int | None
    why: Literal["uploaded", "early", "nearly", "long"]


def advise(length: float, uploaded: int | None, years: float) -> Advice | None:
    """For a CV that takes `length` pages in the design they chose, such as 1.6. They made one of
    their own that had `uploaded` pages. None when it's fine the way it is."""
    if 1 < length <= _READABLE:
        if uploaded == 1:
            return Advice(1, "uploaded")
        if years < _EARLY:
            return Advice(1, "early")
        if length <= _NEARLY:
            return Advice(1, "nearly")
    if length > MOST_ADVISED:
        return Advice(MOST_ADVISED if length <= MOST_ADVISED * _READABLE else None, "long")
    return None


def years_of_work(items: Iterable[ProfileItem], today: date) -> float:
    """In any kind of job. Two jobs at once count once."""
    jobs = (item for item in items if item.kind == "experience")
    return len({month for job in jobs for month in range(*months_of(job, today))}) / 12
