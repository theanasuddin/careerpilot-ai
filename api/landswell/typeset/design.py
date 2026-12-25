"""What someone's CV and letters look like: a style, and what they changed about it."""

from dataclasses import dataclass, field, replace
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, StringConstraints

from landswell.cv.wording import Called, Headed, PaperLanguage
from landswell.documents.naming import FileNames
from landswell.profile.shapes import ItemKind

StyleName = Literal["classic", "shoreline", "plain", "timeline", "compact"]
TypefaceName = Literal[
    "latin_modern", "source_serif", "charter", "garamond", "libertinus", "pagella",
    "inter", "source_sans", "plex_sans", "fira_sans", "latin_modern_sans",
]  # fmt: skip
ColourName = Literal["black", "red", "blue", "green", "plum", "slate"]
Spacing = Literal["tight", "normal", "airy"]
Margins = Literal["narrow", "normal", "wide"]
NamePlace = Literal["left", "centre"]
Headings = Literal["small_caps", "capitals", "written"]
Paper = Literal["a4", "letter"]
# The parts of a CV that can change places. The summary always comes first. What people added
# under headings of their own stays together.
Part = Literal["skills", ItemKind, "languages", "own"]
PARTS: tuple[Part, ...] = (
    "skills", "experience", "project", "education", "certificate", "publication",
    "volunteering", "languages", "own",
)  # fmt: skip
HeadingText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
# Half points around the size that suits the typeface.
SMALLEST, LARGEST = -4, 4
# Someone with more than this knows what they're doing, and takes as many as it needs.
MOST_PAGES = 3


@dataclass(frozen=True)
class Typeface:
    # What LaTeX calls the family, and the weight that stands for bold.
    family: str
    bold: str
    # In points. With these, all of them look about equally large.
    size: float
    small_caps: bool
    package: str
    # The closest one that comes with Word.
    word: str


@dataclass(frozen=True)
class Design:
    """Everything that's settled about a document."""

    style: StyleName
    typeface: TypefaceName
    colour: ColourName
    size: int
    spacing: Spacing
    margins: Margins
    name: NamePlace
    headings: Headings
    lines: bool
    # Whether both edges of the text are straight.
    justified: bool
    # Whether the skills stand in a line for each kind, or all in one list.
    skills_by_kind: bool
    # A CV names at most so many. None is all of them.
    most_skills: int | None
    # A CV has at most so many. None is as many as it needs.
    pages: int | None
    paper: Paper
    signature: bool
    # None leaves it to the CV: students begin with their studies.
    order: tuple[Part, ...] | None = None
    # What the headings, dates and names of languages on a CV are in. None is the language of
    # the rest. Letters always go by their text.
    language: PaperLanguage | None = None
    # What someone calls the parts of their CV instead of the usual.
    called: Called = field(default_factory=dict)
    # What the names of the files say.
    file_names: FileNames = "company"


TYPEFACES: dict[TypefaceName, Typeface] = {
    "latin_modern": Typeface("lmr", "bx", 10.5, True, "lm", "Cambria"),
    "source_serif": Typeface("SourceSerifFour-LF", "sb", 10, True, "sourceserif", "Georgia"),
    "charter": Typeface("XCharter-TLF", "b", 10, True, "xcharter", "Cambria"),
    "garamond": Typeface("EBGaramond-LF", "sb", 11.5, True, "ebgaramond", "Garamond"),
    "libertinus": Typeface(
        "LibertinusSerif-LF", "sb", 11, True, "libertinus-type1", "Times New Roman"
    ),
    "pagella": Typeface("qpl", "b", 10, True, "tex-gyre-pagella", "Palatino Linotype"),
    "inter": Typeface("Inter-LF", "sb", 9.5, False, "inter", "Arial"),
    "source_sans": Typeface("SourceSansThree-LF", "sb", 10.5, True, "sourcesans", "Calibri"),
    "plex_sans": Typeface("plxSans-TLF", "sb", 10, False, "plex", "Arial"),
    "fira_sans": Typeface("FiraSans-LF", "medium", 9.5, True, "fira", "Arial"),
    "latin_modern_sans": Typeface("lmss", "bx", 10.5, False, "lm", "Arial"),
}
# All of them are dark enough to read on white, at 4.5 to 1 or more.
COLOURS: dict[ColourName, str] = {
    "black": "000000",
    "red": "D41F1F",
    "blue": "1F4E9E",
    "green": "1B6B45",
    "plum": "7A2E62",
    "slate": "44546A",
}
_USUAL = Design(
    style="classic",
    typeface="latin_modern",
    colour="black",
    size=0,
    spacing="normal",
    margins="normal",
    name="left",
    headings="written",
    lines=True,
    justified=False,
    skills_by_kind=True,
    most_skills=None,
    pages=None,
    paper="a4",
    signature=False,
)
STYLES: dict[StyleName, Design] = {
    "classic": replace(_USUAL, name="centre", headings="small_caps", justified=True),
    "shoreline": replace(_USUAL, style="shoreline", typeface="inter", colour="red"),
    "plain": replace(
        _USUAL, style="plain", typeface="source_serif", headings="capitals", lines=False
    ),
    "timeline": replace(
        _USUAL, style="timeline", typeface="source_sans", colour="red", lines=False
    ),
    "compact": replace(_USUAL, style="compact", typeface="plex_sans", size=-1, headings="capitals"),
}


def styles_for(written: PaperLanguage) -> dict[StyleName, Design]:
    """The styles for a text in that language. Finnish, Swedish and German have long words, and we
    cut none of them in two. With two straight edges they'd leave gaps between the others."""
    if written == "en":
        return STYLES
    return {name: replace(style, justified=False) for name, style in STYLES.items()}


@dataclass(frozen=True)
class Squeeze:
    """How much closer things are set than someone chose, to save a page. A short letter gets a
    little more room instead."""

    # In points. The others are shares of what it was.
    size: float = 0
    leading: float = 1
    air: float = 1
    margins: float = 1
    # The skills run on from one kind to the next, and so does what's said about small things.
    together: bool = False


@dataclass(frozen=True)
class Measures:
    """What a design comes to."""

    # Of the text, and the way from line to line, in points.
    size: float
    leading: float
    # The space between the parts, as a share of what's usual.
    air: float
    # The margins at the sides, and above and below, in centimetres.
    sides: float
    ends: float


@dataclass(frozen=True)
class _Room:
    """What a style gives to the page: the way from line to line at the usual text size, and
    the margins."""

    leading: float
    sides: float
    ends: float


_ROOM: dict[StyleName, _Room] = {
    "classic": _Room(12.9, 1.8, 1.5),
    "shoreline": _Room(13.4, 2.0, 1.7),
    "plain": _Room(13.9, 2.3, 2.0),
    "timeline": _Room(13.6, 1.9, 1.6),
    "compact": _Room(12.6, 1.6, 1.3),
}
_LEADING: dict[Spacing, float] = {"tight": 0.96, "normal": 1.0, "airy": 1.05}
_AIR: dict[Spacing, float] = {"tight": 0.7, "normal": 1.0, "airy": 1.35}
_MARGINS: dict[Margins, float] = {"narrow": 0.75, "normal": 1.0, "wide": 1.3}
# Saving a page never goes beyond these.
_LEAST_LEADING, _LEAST_AIR, _LEAST_MARGINS = 0.92, 0.4, 0.6


def measures(design: Design, squeeze: Squeeze | None = None) -> Measures:
    face, room, less = TYPEFACES[design.typeface], _ROOM[design.style], squeeze or Squeeze()
    size = max(face.size + design.size / 2 - less.size, face.size + SMALLEST / 2)
    leading = max(_LEADING[design.spacing] * less.leading, _LEAST_LEADING)
    margins = max(_MARGINS[design.margins] * less.margins, _LEAST_MARGINS)
    return Measures(
        size=size,
        leading=leading * room.leading * size / face.size,
        air=max(_AIR[design.spacing] * less.air, _LEAST_AIR),
        sides=room.sides * margins,
        ends=room.ends * margins,
    )


def headings_of(design: Design) -> Headings:
    """Not every typeface has small capitals. Capitals come closest."""
    if design.headings == "small_caps" and not TYPEFACES[design.typeface].small_caps:
        return "capitals"
    return design.headings


def _all_of_them(order: tuple[Part, ...] | None) -> tuple[Part, ...] | None:
    """Someone's order may be from before we had one of the parts. It goes last."""
    if order is None:
        return None
    if len(set(order)) < len(order):
        raise ValueError("Name every part of the CV once")
    return (*order, *(part for part in PARTS if part not in order))


def _by_its_new_name(style: object) -> object:
    # Shoreline was called Pilot while the app was called CareerPilot, and some choices say so.
    return "shoreline" if style == "pilot" else style


class Choices(BaseModel):
    """What someone chose. The rest stays the way the style has it, also when they change to
    another style."""

    style: Annotated[StyleName, BeforeValidator(_by_its_new_name)] = "classic"
    typeface: TypefaceName | None = None
    colour: ColourName | None = None
    size: Annotated[int, Field(ge=SMALLEST, le=LARGEST)] | None = None
    spacing: Spacing | None = None
    margins: Margins | None = None
    name: NamePlace | None = None
    headings: Headings | None = None
    lines: bool | None = None
    justified: bool | None = None
    skills_by_kind: bool | None = None
    most_skills: Annotated[int, Field(ge=10, le=100)] | None = None
    pages: Annotated[int, Field(ge=1, le=MOST_PAGES)] | None = None
    paper: Paper | None = None
    signature: bool | None = None
    order: Annotated[tuple[Part, ...] | None, AfterValidator(_all_of_them)] = None
    language: PaperLanguage | None = None
    called: dict[PaperLanguage, dict[Headed, HeadingText]] | None = None
    file_names: FileNames | None = None

    def design(self, written: PaperLanguage) -> Design:
        """For a text in that language."""
        return replace(styles_for(written)[self.style], **self.model_dump(exclude_none=True))
