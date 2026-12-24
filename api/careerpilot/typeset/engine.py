"""pdfTeX: a LaTeX file goes in, and a PDF comes out.

The program and all it needs are in the folder `tex`, which `scripts/tex_folder.py` makes. It
runs in an empty folder of its own, knows none of our secrets, and can't start other programs.
"""

import asyncio
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from careerpilot.typeset.tex import HEAD

FOLDER = Path(__file__).with_name("tex")
# A page takes a tenth of a second.
SECONDS = 20
# Told to LaTeX from outside, so the files people download don't have it: at the end, say which
# page it's on and how much of that is used.
_HOW_FULL = (
    r"\AddToHook{enddocument}{\par\immediate\write16{"
    r"[page \number\value{page}, used \number\pagetotal\space of \number\textheight]}}"
)
# "Page 2 of 3". By itself LaTeX learns the 3 from the first of two runs.
_HOW_MANY = r"\expandafter\def\csname @abspage@last\endcsname{%d}"


class LatexFailed(Exception):
    """LaTeX couldn't make a PDF. The message is what it said, for our logs."""


@dataclass(frozen=True)
class Printed:
    pdf: bytes
    pages: int
    # How much of the last page has something on it, from 0 to 1.
    last_page: float


async def run(tex: str, pages: int | None = None) -> Printed:
    """`pages` is how many there will be, when that's known, for the line at their foot."""
    return await asyncio.to_thread(_run, tex, pages)


def _run(tex: str, pages: int | None) -> Printed:
    program, env = _program()
    command = [program, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape"]
    # Nobody clicks from the PDF to the source. To prepare for that, it looks up the path of the
    # folder it's in, and gives up when another document's folder disappears beside it meanwhile.
    command.append("-synctex=0")
    if env:
        # Our own program has the beginning of every document loaded already.
        command.append("-fmt=careerpilot")
        tex = tex.replace(HEAD, "", 1)
    first = _HOW_FULL + (_HOW_MANY % pages if pages else "") + r"\input{document}"
    with tempfile.TemporaryDirectory(prefix="careerpilot-tex-") as folder:
        Path(folder, "document.tex").write_text(tex, encoding="utf-8")
        try:
            done = subprocess.run(  # noqa: S603
                [*command, "-jobname=document", first],
                cwd=folder,
                env=env or None,
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise LatexFailed(str(exc)) from exc
        said = done.stdout.decode("utf-8", "replace")
        if done.returncode:
            raise LatexFailed(_what_went_wrong(said))
        pdf = Path(folder, "document.pdf").read_bytes()
    made = re.search(r"\((\d+) pages?,", said)
    end = re.search(r"\[page (\d+), used (-?\d+) of (\d+)\]", said)
    if not made or not end:
        raise LatexFailed(said[-500:])
    pages, last_page = int(made[1]), int(end[2]) / int(end[3])
    if pages > int(end[1]):
        # What was too much for the page went on to another one.
        last_page -= 1
    return Printed(pdf, pages, min(max(last_page, 0), 1))


@cache
def _program() -> tuple[str, dict[str, str]]:
    """The program, and the environment it runs in. Our copy is for Linux on x86-64. On other
    computers it's the pdflatex of a TeX Live or MiKTeX that's installed there."""
    ours = FOLDER / "bin" / "pdftex"
    if not _runs_here():
        installed = shutil.which("pdflatex")
        if installed is None:
            raise LatexFailed("There's no pdflatex on this computer")
        return installed, {}
    if not os.access(ours, os.X_OK):
        ours = _made_to_run(ours)
    return str(ours), {
        "TEXMFCNF": str(FOLDER),
        "TEXDIR": str(FOLDER),
        "LD_LIBRARY_PATH": str(FOLDER / "lib"),
    }


def _runs_here() -> bool:
    system = os.uname() if hasattr(os, "uname") else None
    return system is not None and (system.sysname, system.machine) == ("Linux", "x86_64")


def _made_to_run(program: Path) -> Path:
    """Some hosts forget which files are programs, and don't let us change the ones we came with."""
    copy = Path(tempfile.mkdtemp(prefix="careerpilot-")) / program.name
    shutil.copyfile(program, copy)
    copy.chmod(0o700)
    return copy


def _what_went_wrong(said: str) -> str:
    lines = said.splitlines()
    first = next((at for at, line in enumerate(lines) if line.startswith("!")), len(lines) - 5)
    return "\n".join(lines[max(first, 0) : first + 6])
