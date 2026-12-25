"""Makes a document fit its pages. When someone wants fewer pages than it takes, or a few lines go
over to one of their own, it's set closer than they chose, as far as it's still easy to read."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from careerpilot.cv.document import without
from careerpilot.typeset.design import Design, Squeeze
from careerpilot.typeset.engine import Printed, run
from careerpilot.typeset.paper import CvPaper, LetterPaper, Paper
from careerpilot.typeset.tex import as_tex

# Each is a little closer than the one before.
STEPS = (
    Squeeze(),
    Squeeze(air=0.85),
    Squeeze(air=0.7, leading=0.985),
    Squeeze(air=0.7, leading=0.97, margins=0.9),
    Squeeze(air=0.7, leading=0.97, margins=0.9, size=0.5),
    Squeeze(air=0.6, leading=0.96, margins=0.75, size=0.5),
    Squeeze(air=0.55, leading=0.955, margins=0.65, size=0.5, together=True),
    Squeeze(air=0.5, leading=0.95, margins=0.65, size=1, together=True),
    Squeeze(air=0.45, leading=0.94, margins=0.65, size=1.5, together=True),
)
# Nobody notices the first ones, so these are fine without asking.
_UNASKED = 5
# The last one before the type gets small and the lines stand close together.
_COMFORTABLE = 5
# A last page with less than this on it isn't worth a page.
NEARLY_EMPTY = 0.25
# The last step gets about this many pages on one.
_CLOSEST = 2
# LaTeX takes a moment for each, so what someone could take off gets checked so many times.
_TRIES = 8
# A letter that fills less of its page than this doesn't cling to the top of it. It gets more room.
_SHORT = 0.6
_ROOMY = Squeeze(air=1.6, leading=1.06)


@dataclass(frozen=True)
class Fitted:
    tex: str
    printed: Printed
    squeeze: Squeeze
    # How many pages it takes the way they chose, such as 1.6.
    length: float
    # Whether it takes no more pages than they want.
    fits: bool = True

    @property
    def tighter(self) -> bool:
        """Than they chose."""
        return self.squeeze in STEPS[1:]

    @property
    def crowded(self) -> bool:
        """It would do it good if something went."""
        return not self.fits or self.squeeze in STEPS[_COMFORTABLE + 1 :]


async def fit(paper: Paper, design: Design, room: float = 1) -> Fitted:
    """The room is the share of its pages that it may take, if there's a number to keep to."""
    # A letter that goes on overleaf doesn't get read to the end.
    most = 1 if isinstance(paper, LetterPaper) else design.pages
    chosen = await _set(paper, design, STEPS[0])
    pages, last_page = chosen.printed.pages, chosen.printed.last_page
    found = None
    if isinstance(paper, LetterPaper) and chosen.length < _SHORT and design.spacing != "tight":
        found = await _set(paper, design, _ROOMY)
    elif most and most * room < chosen.length < most * _CLOSEST:
        found = await _closer(paper, design, most, len(STEPS), room)
    if not found and pages > 1 and last_page < NEARLY_EMPTY:
        found = await _closer(paper, design, pages - 1, _UNASKED)
    found = found or chosen
    if (pages := found.printed.pages) > 1:
        # Now that it's known, "page 2 of 3" can stand at the foot.
        found = replace(found, printed=await run(found.tex, pages))
    return replace(found, length=chosen.length, fits=not most or pages <= most)


async def enough(paper: CvPaper, design: Design, pages: int, spare: Sequence[str]) -> list[str]:
    """What has to go so that a CV fits on so many pages: as little as possible, and rather
    what's at the top of the list. In small type only if nothing else helps. Empty when all of it
    together isn't enough."""

    async def fits(gone: Sequence[str], squeeze: Squeeze) -> bool:
        left = replace(paper, cv=without(paper.cv, *gone))
        return (await _set(left, design, squeeze)).length <= pages

    squeeze = STEPS[_COMFORTABLE]
    if not await fits(spare, squeeze):
        squeeze = STEPS[-1]
        if not await fits(spare, squeeze):
            return []
    low, high = 0, len(spare)
    while low < high:
        middle = (low + high) // 2
        if await fits(spare[:middle], squeeze):
            high = middle
        else:
            low = middle + 1
    gone = list(spare[:high])
    # Now that something larger goes, the small things before it may stay.
    for key in reversed(gone[-_TRIES:-1]):
        fewer = [each for each in gone if each != key]
        if await fits(fewer, squeeze):
            gone = fewer
    return gone


async def _closer(
    paper: Paper, design: Design, pages: int, steps: int, room: float = 1
) -> Fitted | None:
    """The first step that takes so few pages, in as few tries as possible."""
    found = tried = None
    low, high = 1, steps
    while low < high:
        middle = (low + high) // 2
        tried = await _set(paper, design, STEPS[middle])
        if tried.length <= pages * room:
            found, high = tried, middle
        else:
            low = middle + 1
    if not found and tried and tried.length <= pages:
        # The last one tried is the closest. It fits, only with less to spare.
        return tried
    return found


async def _set(paper: Paper, design: Design, squeeze: Squeeze) -> Fitted:
    tex = as_tex(paper, design, squeeze)
    printed = await run(tex)
    return Fitted(tex, printed, squeeze, length=printed.pages - 1 + printed.last_page)
