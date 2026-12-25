"""Which skills a CV names when someone wants only so many on it."""

import itertools
import re
from collections import Counter
from collections.abc import Callable

from landswell.cv.document import Cv
from landswell.llm.grounding import skills_in
from landswell.reading.skills import meant_by


def best_of(cv: Cv, most: int | None) -> tuple[str, ...]:
    """In the order they have on it. Those that the job asks for stay first, then those that
    the most jobs, projects and studies show, and then the ones at the top of the list."""
    if most is None or len(cv.skills) <= most:
        return cv.skills
    how_often = _shown_by_work(cv)
    by_worth = sorted(cv.skills, key=lambda name: -how_often(name))
    best = set(itertools.islice(dict.fromkeys([*cv.asked, *by_worth]), most))
    return tuple(name for name in cv.skills if name in best)


def _shown_by_work(cv: Cv) -> Callable[[str], int]:
    entries = [
        "\n".join([entry.title, *(line.text for line in entry.lines)])
        for section in cv.sections
        for entry in section.entries
    ]
    shown = Counter(slug for entry in entries for slug in skills_in(entry))

    def how_often(name: str) -> int:
        if meant := meant_by(name):
            return max(shown[slug] for slug in meant)
        # Not every skill is in the catalog.
        word = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.IGNORECASE)
        return sum(word.search(entry) is not None for entry in entries)

    return how_often
