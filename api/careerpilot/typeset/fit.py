"""Makes a document fit its pages. When a few lines go over to a new page, or someone wants a
single one, it's set a little tighter than they chose, as far as it still looks good."""

from dataclasses import dataclass, replace

from careerpilot.typeset.design import Design, Squeeze
from careerpilot.typeset.engine import Printed, run
from careerpilot.typeset.paper import LetterPaper, Paper
from careerpilot.typeset.tex import as_tex

# Each is a little tighter than the one before.
STEPS = (
    Squeeze(),
    Squeeze(air=0.85),
    Squeeze(air=0.7, leading=0.985),
    Squeeze(air=0.7, leading=0.97, margins=0.9),
    Squeeze(air=0.7, leading=0.97, margins=0.9, size=0.5),
    Squeeze(air=0.65, leading=0.96, margins=0.85, size=0.75),
    Squeeze(air=0.6, leading=0.955, margins=0.8, size=1),
    Squeeze(air=0.55, leading=0.95, margins=0.75, size=1.5),
)
# Nobody notices the first ones, so these are fine without asking.
_UNASKED = 5
# A last page with less than this on it isn't worth a page.
NEARLY_EMPTY = 0.25
# What's longer than this many pages doesn't fit on one, however tight it is.
_HOPELESS = 1.5


@dataclass(frozen=True)
class Fitted:
    tex: str
    printed: Printed
    squeeze: Squeeze
    # Whether it takes one page, if that's what they want.
    fits: bool

    @property
    def tighter(self) -> bool:
        """Than they chose."""
        return self.squeeze != STEPS[0]


async def fit(paper: Paper, design: Design) -> Fitted:
    # A letter that goes on overleaf doesn't get read to the end.
    one_page = design.one_page or isinstance(paper, LetterPaper)
    chosen = await _set(paper, design, STEPS[0])
    pages, last_page = chosen.printed.pages, chosen.printed.last_page
    if pages == 1:
        return chosen
    if one_page and pages - 1 + last_page < _HOPELESS:
        found = await _tighter(paper, design, 1, len(STEPS))
    else:
        found = None
    if not found and last_page < NEARLY_EMPTY:
        found = await _tighter(paper, design, pages - 1, _UNASKED)
    found = found or chosen
    if (pages := found.printed.pages) > 1:
        # Now that it's known, "page 2 of 3" can stand at the foot.
        found = replace(found, printed=await run(found.tex, pages))
    return replace(found, fits=not one_page or pages == 1)


async def _tighter(paper: Paper, design: Design, pages: int, steps: int) -> Fitted | None:
    """The first step that takes so few pages, in as few tries as possible."""
    found = None
    low, high = 1, steps
    while low < high:
        middle = (low + high) // 2
        tried = await _set(paper, design, STEPS[middle])
        if tried.printed.pages <= pages:
            found, high = tried, middle
        else:
            low = middle + 1
    return found


async def _set(paper: Paper, design: Design, squeeze: Squeeze) -> Fitted:
    tex = as_tex(paper, design, squeeze)
    return Fitted(tex, await run(tex), squeeze, fits=True)
