"""Make web/public/design: a small picture of each style, and the name of each typeface set in
that typeface. Run it after a change to either (it needs pdftocairo, from poppler-utils):

    uv run python -m careerpilot.scripts.design_pictures ../web/public/design
"""

import asyncio
import re
import subprocess
import sys
import tempfile
from dataclasses import replace
from datetime import date
from pathlib import Path

from careerpilot.typeset.design import STYLES, TYPEFACES, TypefaceName
from careerpilot.typeset.engine import run
from careerpilot.typeset.example import example_cv
from careerpilot.typeset.fit import fit
from careerpilot.typeset.pages import pictures
from careerpilot.typeset.tex import HEAD, preamble

NAMES: dict[TypefaceName, str] = {
    "latin_modern": "Latin Modern",
    "source_serif": "Source Serif",
    "charter": "Charter",
    "garamond": "EB Garamond",
    "libertinus": "Libertinus",
    "pagella": "Pagella",
    "inter": "Inter",
    "source_sans": "Source Sans",
    "plex_sans": "IBM Plex Sans",
    "fira_sans": "Fira Sans",
    "latin_modern_sans": "Latin Modern Sans",
}
# Three times as many dots as they're wide on the page, for the sharpest phones.
WIDTH = 480
# All names stand on the same line of a box of this size, so that one size of picture does. The
# longest one just fits in.
BOX, BASELINE = (130, 24), 17
# The day of the pictures. Another one would change the dates of the made-up person.
TODAY = date(2026, 12, 24)


async def make(folder: Path) -> None:
    cv = example_cv(TODAY)
    for style, design in STYLES.items():
        printed = (await fit(cv, design)).printed
        first, *_ = await pictures(printed.pdf, WIDTH)
        (folder / f"{style}.png").write_bytes(first)
    symbols = [await _symbol(name) for name in TYPEFACES]
    text = "\n".join(['<svg xmlns="http://www.w3.org/2000/svg">', *symbols, "</svg>", ""])
    (folder / "typefaces.svg").write_text(text)


async def _symbol(name: TypefaceName) -> str:
    """The outlines of a typeface's name, for <use> to take."""
    face = TYPEFACES[name]
    size = face.size * 1.7
    text = rf"\noindent\fontsize{{{size}}}{{{size}}}\selectfont {NAMES[name]}"
    tex = [HEAD, preamble(replace(STYLES["plain"], typeface=name)), r"\pagestyle{empty}"]
    printed = await run("\n".join([*tex, r"\begin{document}", text, r"\end{document}"]))
    drawn = await asyncio.to_thread(_as_svg, printed.pdf)
    outlines = dict(re.findall(r'<g id="(glyph[\d-]+)">\s*<path d="([^"]*)"/>', drawn))
    places = re.findall(r'<use xlink:href="#(glyph[\d-]+)" x="([\d.]+)" y="[\d.]+"/>', drawn)
    start = float(places[0][1])
    letters = [
        f'<path transform="translate({float(x) - start:.2f} {BASELINE})" d="{_short(d)}"/>'
        for glyph, x in places
        if (d := outlines[glyph])
    ]
    return f'<symbol id="{name}" viewBox="0 0 {BOX[0]} {BOX[1]}">{"".join(letters)}</symbol>'


def _as_svg(pdf: bytes) -> str:
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "name.pdf"
        file.write_bytes(pdf)
        done = subprocess.run(  # noqa: S603
            ["/usr/bin/env", "pdftocairo", "-svg", str(file), "-"], capture_output=True, check=True
        )
    return done.stdout.decode()


def _short(outline: str) -> str:
    """Hundredths of a point are plenty."""
    return re.sub(r"\d+\.\d+", lambda number: f"{float(number[0]):.2f}", outline).strip()


if __name__ == "__main__":
    into = Path(sys.argv[1])
    into.mkdir(parents=True, exist_ok=True)
    asyncio.run(make(into))
