"""Makes Mira's documents for the demo, and writes down next to them what the app reads in each:

    uv run python -m landswell.scripts.demo_papers

So nobody has to read them again when the stage is set, and visitors still see what they'd see with
a file of their own. The people and employers on them don't exist, and every paper says so.
"""

import asyncio
import hashlib
import io
import json
import textwrap
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date

import pypdfium2 as pdfium
from PIL import Image, ImageChops, ImageFilter

from landswell.attachments.reader import is_clear
from landswell.attachments.recognise import recognise
from landswell.attachments.service import DEMO_FOLDER, take_in, what_we_note
from landswell.db.models import ProfileItem
from landswell.profile.sample import SAMPLE_ITEMS, SAMPLE_NAME
from landswell.typeset.design import STYLES, ColourName, TypefaceName
from landswell.typeset.engine import run
from landswell.typeset.tex import HEAD, preamble

READ = DEMO_FOLDER / "read.json"
# The youngest of them is from November 2026.
TODAY = date(2026, 12, 26)
# Real codes don't have a 9 at the start of their three digits. The tax office's test people do.
CODE = "140300A946Y"

type Point = tuple[float, float]


@dataclass(frozen=True)
class Paper:
    # What the file is called here, and what it was called when she added it.
    name: str
    called: str
    typeface: TypefaceName
    colour: ColourName
    body: str
    landscape: bool = False
    photographed: bool = False


# Drawing, in the words of a PDF


def _numbers(*numbers: float) -> str:
    return " ".join(f"{number:.1f}" for number in numbers)


def _through(points: Sequence[Point]) -> str:
    """A smooth line through all of them."""
    steps = [f"{_numbers(*points[0])} m"]
    around = [points[0], *points, points[-1]]
    for before, start, end, after in zip(around, around[1:], around[2:], around[3:], strict=False):
        one = start[0] + (end[0] - before[0]) / 6, start[1] + (end[1] - before[1]) / 6
        two = end[0] - (after[0] - start[0]) / 6, end[1] - (after[1] - start[1]) / 6
        steps.append(f"{_numbers(*one, *two, *end)} c")
    return " ".join(steps)


def _circle(x: float, y: float, r: float) -> str:
    k = 0.5523 * r
    return (
        f"{_numbers(x + r, y)} m {_numbers(x + r, y + k, x + k, y + r, x, y + r)} c "
        f"{_numbers(x - k, y + r, x - r, y + k, x - r, y)} c "
        f"{_numbers(x - r, y - k, x - k, y - r, x, y - r)} c "
        f"{_numbers(x + k, y - r, x + r, y - k, x + r, y)} c h"
    )


def _inked(colour: str, *, fill: bool = False) -> str:
    red, green, blue = (int(colour[at : at + 2], 16) / 255 for at in (0, 2, 4))
    return f"{red:.3f} {green:.3f} {blue:.3f} {'rg' if fill else 'RG'}"


def _line(points: Sequence[Point], colour: str, width: float) -> str:
    return f"{_inked(colour)} {width} w {_through(points)} S"


def _drawing(width: float, height: float, *shapes: str) -> str:
    """The corner at the bottom left is 0, 0, and everything counts in points."""
    drawn = "\n".join(textwrap.fill(shape, 96) for shape in shapes)
    return (
        rf"\leavevmode\hbox to {width}bp{{\vrule width 0pt height {height}bp"
        rf"\pdfliteral{{q 1 J 1 j {drawn} Q}}\hss}}"
    )


def _signature(*strokes: Sequence[Point]) -> str:
    return _drawing(130, 38, *(_line(stroke, "1F2A44", 1.3) for stroke in strokes))


# The papers


def _made_up(who: str, what: str) -> str:
    return (
        r"\vfill{\cvfont{.8}\color{quiet}"
        rf"{who} doesn't exist. This {what} was made up for the Landswell demo.\par}}"
    )


_FACT = r"""
\newcommand{\fact}[2]{\hbox to\linewidth{\hbox to 13em{\color{quiet}#1\hss}#2\hfil}\cvskip{5pt}}"""

WORK = Paper(
    "work.pdf",
    "saunavuoro cert mira (1).pdf",
    "source_sans",
    "black",
    _FACT
    + r"""
{\cvfont{1.6}\bfseries Saunavuoro Oy\par}
{\color{quiet}Tampere, Finland\par}
\vskip 46pt
{\cvfont{2}\bfseries Certificate of employment\par}
\vskip 22pt
\fact{Name}{Mira Lind}
\fact{Personal identity code}{CODE}
\fact{Position}{Software Developer}
\fact{Employed since}{1 August 2024, permanent and full-time}
\vskip 14pt
Mira builds and looks after our booking service for shared saunas and laundry rooms. She works
in Python and FastAPI, with PostgreSQL for the bookings and Redis for the free times that
everyone looks at on Friday afternoons. The page where residents change their bookings is
hers too, in React and TypeScript.
\vskip 8pt
She takes turns with two colleagues at answering the residents, and she keeps the tests and
the Docker setup of four services in order.
\vskip 8pt
We wrote this at her request. Her employment continues.
\vskip 30pt
Tampere, 20 November 2026
\vskip 12pt
SIGNATURE\par
Satu Vuorela\par
{\color{quiet}Head of Development\par}
""".replace("CODE", CODE).replace(
        "SIGNATURE",
        _signature(
            [(16, 28), (10, 34), (3, 29), (9, 21), (15, 14), (9, 6), (1, 10)],
            [(18, 12), (23, 16), (24, 9), (30, 16), (32, 9), (38, 17), (39, 9), (47, 13)],
            [(52, 30), (58, 8), (68, 32)],
            [(66, 14), (72, 17), (74, 10), (81, 16), (84, 10), (92, 15), (97, 10), (126, 14)],
        ),
    )
    + _made_up("Saunavuoro Oy", "certificate"),
)

COURSE = Paper(
    "course.pdf",
    "certificate_8841.pdf",
    "plex_sans",
    "blue",
    r"""
\centering\cvragged\leftskip=0pt plus 1fil \rightskip=0pt plus 1fil \parfillskip=0pt
SHIP\par
\vskip 4pt
{\cvfont{1.3}\bfseries\color{accent}Pilvilaiva Academy\par}
\vskip 34pt
{\cvfont{2.6}\bfseries Certificate of completion\par}
\vskip 26pt
Mira Lind\par
has completed the course\par
\vskip 10pt
{\cvfont{1.7}\bfseries Kubernetes in Practice\par}
\vskip 14pt
24 hours in five evenings, 13 October to 10 November 2026\par
\vskip 8pt
{\color{quiet}Deployments and services, Helm charts, health checks,\par
and what to do when a machine goes away in the middle of the night\par}
\vskip 30pt
SIGNATURE\par
Otso Rinne, teacher\par
Helsinki, 10 November 2026\par
""".replace(
        "SHIP",
        # A cloud with a sail on it
        _drawing(
            64, 52,
            f"{_inked('1F4E9E', fill=True)} {_circle(16, 12, 10)} {_circle(32, 14, 13)} "
            f"{_circle(48, 12, 10)} f 14 2 36 10 re f",
            f"{_inked('1F4E9E', fill=True)} 34 50 m 34 30 l 50 30 l h f",
            f"{_inked('9DB6DC', fill=True)} 31 46 m 31 30 l 20 30 l h f",
        ),
    ).replace(
        "SIGNATURE",
        _signature(
            [(48, 22), (40, 30), (32, 20), (40, 8), (50, 18), (46, 28), (38, 25)],
            [(52, 14), (57, 20), (58, 11), (64, 19), (68, 12), (73, 18), (78, 12), (100, 17)],
        ),
    )
    + _made_up("Pilvilaiva Academy", "certificate"),
    landscape=True,
)  # fmt: skip

REFERENCE = Paper(
    "reference.pdf",
    "IMG_2291.jpg",
    "libertinus",
    "black",
    r"""
\cvfont{1.12}
{\cvfont{1.7}\bfseries Rändkivi Guest Harbour\par}
12 September 2019\par
\vskip 40pt
{\cvfont{1.3}\bfseries Letter of recommendation\par}
\vskip 18pt
To whoever reads this,
\vskip 9pt
Mira Lind worked at our harbour for four summers, from 2016 to 2019. She took the mooring
fees, helped the boats to their places, and kept the book of who lay where.
\vskip 9pt
In the third summer she had enough of the book and wrote a program for it. It lost two boats
in the first week. Mira told both captains herself, and by Sunday it was right. We still use it.
\vskip 9pt
She asks before she promises. She stays calm when five boats arrive at once, and the guests
trusted her. So did I. If you have work for her, give it to her.
\vskip 9pt
With best wishes,
\vskip 24pt
SIGNATURE\par
Aksel Rannik\par
Harbour master\par
""".replace(
        "SIGNATURE",
        _signature(
            [(2, 4), (12, 32), (22, 5)],
            [(4, 14), (20, 16), (30, 15)],
            [(28, 30), (28, 6), (38, 20), (30, 14), (42, 6)],
            [(46, 10), (52, 16), (55, 7), (60, 15), (66, 8), (74, 30), (76, 7), (110, 12)],
        ),
    )
    + _made_up("Rändkivi", "letter"),
    photographed=True,
)


def _map() -> str:
    """Two lakes, the rapids between them, and three lines with their buses. It's nowhere."""
    wide, high = 470, 236
    water, ground, street = "CBDDE8", "EFF1EC", "FFFFFF"
    red, blue, green = "D41F1F", "1F4E9E", "1B6B45"
    lines: dict[str, list[Point]] = {
        green: [(20, 60), (90, 84), (170, 92), (236, 118), (320, 150), (452, 168)],
        blue: [(60, 196), (110, 150), (170, 120), (236, 118), (300, 84), (372, 70), (450, 40)],
        red: [(210, 200), (226, 160), (236, 118), (252, 76), (300, 44), (380, 26)],
    }
    buses: list[tuple[str, Point]] = [
        (green, (90, 84)), (green, (320, 150)), (green, (400, 162)),
        (blue, (110, 150)), (blue, (372, 70)),
        (red, (226, 160)), (red, (300, 44)),
    ]  # fmt: skip
    north = [
        (0, 236), (0, 214), (80, 222), (150, 206), (200, 214), (290, 204), (380, 224),
        (470, 210), (470, 236),
    ]  # fmt: skip
    south = [(0, 0), (0, 34), (70, 30), (140, 48), (196, 40), (226, 20), (240, 0)]
    streets: list[list[Point]] = [
        [(30, 0), (52, 90), (40, 236)], [(120, 0), (140, 120), (128, 236)],
        [(196, 0), (190, 110), (170, 236)], [(292, 0), (280, 120), (300, 236)],
        [(352, 0), (346, 110), (360, 236)], [(424, 0), (412, 120), (430, 236)],
        [(0, 112), (120, 124), (236, 118), (352, 116), (470, 104)],
        [(0, 164), (110, 176), (230, 170), (340, 184), (470, 178)],
        [(0, 72), (100, 60), (230, 70), (350, 50), (470, 70)],
    ]  # fmt: skip
    return _drawing(
        wide, high,
        f"0 0 {wide} {high} re W n {_inked(ground, fill=True)} 0 0 {wide} {high} re f",
        *(_line(each, street, 3) for each in streets),
        *(
            f"{_inked(water, fill=True)} {_through(shore)} h f"
            for shore in (north, south)
        ),
        _line([(214, 214), (204, 170), (212, 118), (200, 76), (196, 30)], water, 13),
        *(_line(points, colour, 2.6) for colour, points in lines.items()),
        *(
            f"{_inked(colour, fill=True)} {_inked(street)} 2 w {_circle(*place, 6.5)} B"
            for colour, place in buses
        ),
    )  # fmt: skip


SAMPLE = Paper(
    "sample.pdf",
    "bus map v3 FINAL.pdf",
    "inter",
    "black",
    r"""
{\cvfont{2.1}\bfseries Bus times on a map\par}
{\color{quiet}Mira Lind, 2024\par}
\vskip 20pt
MAP\par
\vskip 20pt
After I moved to Hervanta I kept missing my bus. The city gives out the positions of all its
buses, so I put them on a map. That took one evening. Making it work on my old phone took
three weeks.
\cvsection{How it works}
A small program asks the city for all positions every ten seconds, and the page moves only the
buses that have moved. It's written in React and TypeScript, and the map itself is Leaflet. When
the answer is late, the buses turn grey, because an old position is worse than none.
\cvsection{What went wrong}
For a week, line 3 ran on the wrong side of the river. A driver told me. I'd mixed up two
numbers, so there's a test now that knows where the water is.
\cvsection{Who uses it}
My neighbours, a few drivers, and about 200 people on a rainy Monday.
""".replace("MAP", _map())
    + r"\vfill{\cvfont{.8}\color{quiet}Mira doesn't exist, and the map shows no real town. "
    r"This page was made up for the Landswell demo.\par}",
)

PAPERS = (WORK, COURSE, REFERENCE, SAMPLE)


async def _printed(paper: Paper) -> bytes:
    design = replace(STYLES["plain"], typeface=paper.typeface, colour=paper.colour, size=2)
    return (
        await run(
            "\n".join(
                [
                    HEAD,
                    preamble(design),
                    r"\geometry{margin=2.2cm, footskip=1cm"
                    + (", landscape}" if paper.landscape else "}"),
                    rf"\hypersetup{{pdfauthor={{{SAMPLE_NAME}}}}}",
                    r"\pagestyle{empty}",
                    r"\begin{document}",
                    paper.body,
                    r"\end{document}",
                ]
            )
        )
    ).pdf


def _photographed(pdf: bytes) -> bytes:
    """As it looks when someone puts it on a table and holds a phone over it."""
    with pdfium.PdfDocument(pdf) as document:
        sheet = document[0].render(scale=2).to_pil().convert("RGB")
    paper = ImageChops.multiply(sheet, Image.new("RGB", sheet.size, (250, 246, 236)))
    wide, high = paper.size[0] + 170, paper.size[1] + 170
    table = Image.new("RGB", (wide, high), (92, 70, 54))
    shadow = Image.new("L", (wide, high), 0)
    shadow.paste(150, (96, 100, 96 + paper.size[0], 100 + paper.size[1]))
    table.paste((40, 28, 20), mask=shadow.filter(ImageFilter.GaussianBlur(14)))
    table.paste(paper, (82, 80))
    turned = table.rotate(-0.9, Image.Resampling.BICUBIC, fillcolor=(92, 70, 54))
    # The lamp is at the top left. What rotate() leaves empty is outside of what we cut out.
    gradient = (
        Image.linear_gradient("L").rotate(35, Image.Resampling.BICUBIC).crop((52, 52, 204, 204))
    )
    light = ImageChops.invert(gradient).point([185 + each // 4 for each in range(256)])
    light = light.resize((wide, high), Image.Resampling.BICUBIC)
    shown = ImageChops.multiply(turned, Image.merge("RGB", (light, light, light)))
    out = io.BytesIO()
    shown.filter(ImageFilter.GaussianBlur(0.6)).save(out, "JPEG", quality=72)
    return out.getvalue()


def _items() -> list[ProfileItem]:
    """What's on her profile, as it comes from the database."""
    items = [(kind, item) for kind, some in SAMPLE_ITEMS.items() for item in some]
    return [
        ProfileItem(id=number, kind=kind, position=number, **item.model_dump(exclude={"kind"}))
        for number, (kind, item) in enumerate(items)
    ]


async def main() -> None:
    DEMO_FOLDER.mkdir(exist_ok=True)
    read: dict[str, dict[str, object]] = {}
    for paper in PAPERS:
        file = await _printed(paper)
        taken = take_in([_photographed(file) if paper.photographed else file])
        found = recognise(taken.text, paper.called, _items(), TODAY, SAMPLE_NAME)
        # In the app a model would be asked, and nobody can say what it answers.
        assert is_clear(found), f"The rules aren't sure about {paper.name}: {found}"
        (DEMO_FOLDER / paper.name).write_bytes(taken.data)
        digest = hashlib.sha256(taken.data).hexdigest()
        read[paper.name] = {**what_we_note(taken, found, paper.called), "sha256": digest}
        print(paper.name, len(taken.data), "bytes:", found.kind, found.title, found.issuer)
    READ.write_text(json.dumps(read, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
