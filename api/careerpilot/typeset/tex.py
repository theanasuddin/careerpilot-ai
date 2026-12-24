"""A CV or a letter as one LaTeX file, which anyone can also compile and change by hand."""

import json
import re
from collections.abc import Iterable
from dataclasses import asdict
from functools import cache
from pathlib import Path

from careerpilot.cv.document import CvEntry, CvSection
from careerpilot.typeset.design import COLOURS, TYPEFACES, Design, Squeeze, measures
from careerpilot.typeset.paper import (
    CvPaper,
    Languages,
    LetterPaper,
    Line,
    Paper,
    Sender,
    Skills,
    bare,
    paragraphs,
    parts_of,
    roles_in,
    takes_a_line_each,
)
from careerpilot.typeset.words import latex, link, unprintable

_STYLES = Path(__file__).with_name("styles")
_ABOUT = """\
% {title}
% Made with CareerPilot, https://careerpilot-fi.vercel.app
% pdfLaTeX makes a PDF of this file, on Overleaf too.

"""
# Every document begins with this. The program has it loaded already, which saves half the time.
HEAD = r"""\documentclass{article}
\usepackage[T1]{fontenc}
\usepackage{geometry, microtype, xcolor}
\usepackage[hidelinks]{hyperref}
\input{glyphtounicode}
\pdfgentounicode=1 % so that the text can be searched and copied, and read by software
"""


def as_tex(paper: Paper, design: Design, squeeze: Squeeze | None = None) -> str:
    title, name = latex(paper.title), latex(paper.sender.name)
    return "\n".join(
        [
            _ABOUT.format(title=" ".join(paper.title.split())) + HEAD,
            preamble(design, squeeze),
            rf"\hypersetup{{pdftitle={{{title}}}, pdfauthor={{{name}}}, pdflang={{en}}}}",
            rf"\cvfoot{{{f'{name}, page' if name else 'Page'}}}",
            r"\begin{document}",
            _header(paper.sender, paper.headline),
            _cv(paper, design) if isinstance(paper, CvPaper) else _letter(paper, design),
            r"\end{document}",
            "",
        ]
    )


def left_out(paper: Paper) -> list[str]:
    """The characters on it that LaTeX's typefaces don't have."""
    return unprintable(json.dumps(asdict(paper), ensure_ascii=False, default=str))


def preamble(design: Design, squeeze: Squeeze | None = None) -> str:
    """What a design means in LaTeX."""
    settings = _settings(design, squeeze)
    return "\n".join([settings, _style("shared", design), _style(design.style, design)])


def _settings(design: Design, squeeze: Squeeze | None) -> str:
    face, page = TYPEFACES[design.typeface], measures(design, squeeze)
    quiet, faint = ("000000", "000000") if design.style == "classic" else ("595959", "B3B3B3")
    small_caps = design.headings == "small_caps" and face.small_caps
    heading = {
        "written": "#1",
        "small_caps": r"\scshape #1",
        "capitals": r"\cvfont{.88}\textls[70]{\MakeUppercase{#1}}",
    }[design.headings if small_caps or design.headings != "small_caps" else "capitals"]
    return "\n".join(
        [
            rf"\geometry{{{design.paper}paper, hmargin={page.sides:.2f}cm, "
            rf"vmargin={page.ends:.2f}cm, footskip={page.ends / 2:.2f}cm}}",
            "",
            f"% The typeface, from https://ctan.org/pkg/{face.package}",
            rf"\renewcommand{{\familydefault}}{{{face.family}}}",
            rf"\DeclareFontSeriesDefault{{bf}}{{{face.bold}}}",
            rf"\DeclareEncodingSubset{{TS1}}{{{face.family}}}{{0}} % it has all the signs",
            *_more(design),
            "",
            "% The size of the text, the way from line to line, and the space between the parts",
            rf"\newlength{{\cvsize}}\setlength{{\cvsize}}{{{page.size:g}pt}}",
            rf"\newlength{{\cvleading}}\setlength{{\cvleading}}{{{page.leading:.2f}pt}}",
            rf"\newcommand{{\cvair}}{{{page.air:.2f}}}",
            rf"\newcommand{{\cvheading}}[1]{{{heading}}}",
            rf"\AtBeginDocument{{\cvfont{{1}}{'' if design.justified else r'\cvragged'}}}",
            "",
            rf"\definecolor{{accent}}{{HTML}}{{{COLOURS[design.colour]}}}",
            rf"\definecolor{{quiet}}{{HTML}}{{{quiet}}}",
            rf"\definecolor{{faint}}{{HTML}}{{{faint}}}",
            "",
        ]
    )


def _more(design: Design) -> list[str]:
    """Latin Modern has no bold small capitals. Its older sister does."""
    if design.typeface != "latin_modern":
        return []
    return [
        r"\input{t1lmr.fd}",
        r"\DeclareFontShape{T1}{lmr}{bx}{sc}{<-> ecxc1000}{}",
    ]


def _style(name: str, design: Design) -> str:
    """The LaTeX of a style. A line that ends in %?left is only for names on the left."""
    wanted = {design.name}
    if design.lines:
        wanted.add("lines")
    lines: list[str] = []
    for line in _read(name).splitlines():
        text, _, only = line.partition("%?")
        if not only or only in wanted:
            lines.append(text.rstrip() if only else line)
    return "\n".join(lines) + "\n"


@cache
def _read(name: str) -> str:
    return (_STYLES / f"{name}.tex").read_text(encoding="utf-8")


def _header(sender: Sender, headline: str) -> str:
    ways = [latex(sender.place)]
    if sender.phone:
        ways.append(link(f"tel:{re.sub(r'[^\d+]', '', sender.phone)}", sender.phone))
    if sender.email:
        ways.append(link(f"mailto:{sender.email}", sender.email))
    links = [link(address, bare(address)) for address in sender.links]
    roles = r" \cvbar ".join(latex(role) for role in roles_in(headline))
    return "\n  ".join(
        [
            rf"\cvheader{{{latex(sender.name)}}}{{{roles}}}%",
            f"{{{_side_by_side(ways)}}}%",
            f"{{{_side_by_side(links)}}}\n",
        ]
    )


def _side_by_side(ways: list[str]) -> str:
    # One that's longer than a line has to be allowed to go on in the next.
    kept = [way if r"\allowbreak" in way else rf"\mbox{{{way}}}" for way in ways if way]
    return r" \cvbar ".join(kept)


def _cv(paper: CvPaper, design: Design) -> str:
    body: list[str] = []
    if summary := _paragraphs(paragraphs(paper.cv.summary.text)):
        texts = [rf"\cvtext{{{paragraph}}}" for paragraph in summary]
        body.append("\n".join([r"\cvsection{Summary}", *texts]))
    body += [_part(part) for part in parts_of(paper.cv, design)]
    return "\n\n".join(body) + "\n"


def _part(part: Skills | CvSection | Languages) -> str:
    if isinstance(part, Languages):
        return "\\cvsection{Languages}\n" + rf"\cvtext{{{_together(part.names)}}}"
    if isinstance(part, Skills):
        return "\n".join([r"\cvsection{Skills}", *map(_skills, part.lines)])
    write = _short if takes_a_line_each(part) else _entry
    return "\n".join([rf"\cvsection{{{latex(part.heading)}}}", *map(write, part.entries)])


def _skills(line: Line) -> str:
    names = _together(line.names)
    return rf"\cvskills{{{latex(line.kind)}}}{{{names}}}" if line.kind else rf"\cvtext{{{names}}}"


def _together(names: Iterable[str]) -> str:
    """Names with commas between them. "Data modelling" isn't cut in two by the end of a line."""
    return ", ".join(latex(name).replace(" ", "~") for name in names)


def _short(entry: CvEntry) -> str:
    return rf"\cvline{{{latex(entry.title)}}}{{{latex(entry.place)}}}{{{latex(entry.when)}}}"


def _entry(entry: CvEntry) -> str:
    where, place = latex(entry.organization), latex(entry.location)
    if entry.url:
        address = link(entry.url, bare(entry.url))
        where = rf"{where} \cvbar {address}" if where else address
    top = rf"\cventry{{{latex(entry.title)}}}{{{where}}}{{{place}}}{{{latex(entry.when)}}}"
    points = [rf"\cvpoint{{{latex(line.text)}}}" for line in entry.lines]
    return "\n".join([top, *points, r"\cvend"])


def _letter(paper: LetterPaper, design: Design) -> str:
    text = _paragraphs(paper.paragraphs)
    if design.signature and text:
        # Room between "Kind regards," and the name.
        before, line, name = text[-1].rpartition("\\\\\n")
        text[-1] = before + (line and "\\\\[1.2cm]\n") + name
    return "\n".join(
        [
            rf"\cvsection{{Application for {latex(paper.job)}}}",
            rf"\cvto{{{latex(paper.company)}}}{{{latex(paper.place)}}}{{{paper.date}}}",
            "\\begin{cvletter}\n" + "\n\n".join(text) + "\n\\end{cvletter}",
        ]
    )


def _paragraphs(found: list[list[str]]) -> list[str]:
    return ["\\\\\n".join(map(latex, lines)) for lines in found]
