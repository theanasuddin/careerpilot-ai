"""A CV or a letter as one LaTeX file, which anyone can also compile and change by hand."""

import json
from collections.abc import Iterable
from dataclasses import asdict, replace
from functools import cache
from pathlib import Path
from textwrap import fill

from landswell import SITE
from landswell.cv.document import CvEntry
from landswell.cv.wording import WORDINGS
from landswell.typeset.design import (
    COLOURS,
    TYPEFACES,
    Design,
    Squeeze,
    headings_of,
    measures,
)
from landswell.typeset.ink import Ink
from landswell.typeset.paper import (
    CvPaper,
    CvPart,
    DayLine,
    DayPaper,
    DayPart,
    Languages,
    LetterPaper,
    Line,
    Own,
    Paper,
    Printable,
    Sender,
    Skills,
    Summary,
    bare,
    in_words_of,
    parts_of,
    roles_in,
    sentence,
    takes_a_line_each,
    takes_two_lines,
    title_of,
    whose_page,
    words_of,
)
from landswell.typeset.words import latex, link, unprintable

_STYLES = Path(__file__).with_name("styles")
# In a centimetre, the way PDFs count them.
_POINTS = 72 / 2.54
_ABOUT = """\
% {title}
% Made with Landswell, {site}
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


def as_tex(paper: Printable, design: Design, squeeze: Squeeze | None = None) -> str:
    title, code = title_of(paper), WORDINGS[paper.written].code
    about = f"pdftitle={{{latex(title)}}}, pdfauthor={{{latex(paper.sender.name)}}}"
    ink = paper.ink if isinstance(paper, LetterPaper) and design.signature else None
    if isinstance(paper, DayPaper) and design.style == "compact":
        # There the name gets less than half of the line, which is too narrow for a heading.
        design = replace(design, name="centre")
    return "\n".join(
        [
            _ABOUT.format(title=" ".join(title.split()), site=SITE) + HEAD,
            preamble(design, squeeze),
            rf"\hypersetup{{{about}, pdflang={{{code}}}}}",
            rf"\cvfoot{{{latex(whose_page(paper, design))}}}{{{words_of(paper, design).of}}}",
            # Only English has a wider space after a full stop, and not everywhere.
            *([r"\frenchspacing"] if paper.written != "en" else []),
            *([_signature(ink)] if ink else []),
            r"\begin{document}",
            *_whole(paper, design, together=squeeze is not None and squeeze.together),
            r"\end{document}",
            "",
        ]
    )


def _whole(paper: Printable, design: Design, *, together: bool) -> list[str]:
    if isinstance(paper, DayPaper):
        return [_day_header(paper), _day(paper)]
    header = _header(paper.sender, paper.headline)
    if isinstance(paper, LetterPaper):
        return [header, _letter(paper, design)]
    return [header, _cv(paper, design, together=together)]


def left_out(paper: Paper, design: Design) -> list[str]:
    """The characters on it that LaTeX's typefaces don't have."""
    if isinstance(paper, CvPaper):
        # The job and the employer aren't on it.
        paper = replace(paper, cv=in_words_of(paper.cv, design), job="", company="")
    return unprintable(json.dumps(asdict(paper), ensure_ascii=False, default=str))


def preamble(design: Design, squeeze: Squeeze | None = None) -> str:
    """What a design means in LaTeX."""
    settings = _settings(design, squeeze)
    return "\n".join([settings, _style("shared", design), _style(design.style, design)])


def _settings(design: Design, squeeze: Squeeze | None) -> str:
    face, page = TYPEFACES[design.typeface], measures(design, squeeze)
    quiet, faint = ("000000", "000000") if design.style == "classic" else ("595959", "B3B3B3")
    heading = {
        "written": "#1",
        "small_caps": r"\scshape #1",
        "capitals": r"\cvfont{.88}\textls[70]{\MakeUppercase{#1}}",
    }[headings_of(design)]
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
    ways = [link(address, text) if address else latex(text) for text, address in sender.ways]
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


def _cv(paper: CvPaper, design: Design, *, together: bool) -> str:
    return "\n\n".join(_part(part, together) for part in parts_of(paper.cv, design)) + "\n"


def _part(part: CvPart, together: bool) -> str:
    if isinstance(part, Summary):
        texts = [rf"\cvtext{{{paragraph}}}" for paragraph in _paragraphs(part.paragraphs)]
        lines = ["\n\\cvskip{3pt}\n".join(texts)]
    elif isinstance(part, Languages):
        lines = [rf"\cvtext{{{_listed(part.names)}}}"]
    elif isinstance(part, Skills):
        lines = [_run_on(part)] if together else [_skills(line) for line in part.lines]
    elif isinstance(part, Own):
        text = "cvitem" if len(part.lines) > 1 else "cvtext"
        lines = [rf"\{text}{{{latex(line)}}}" for line in part.lines]
    elif takes_a_line_each(part):
        lines = [_short(entry) for entry in part.entries]
    elif takes_two_lines(part):
        lines = [_entry(entry) for entry in part.entries]
    else:
        lines = [_small(entry, together) for entry in part.entries]
    return "\n".join([rf"\cvsection{{{latex(part.heading)}}}", *lines])


def _skills(line: Line) -> str:
    names = _listed(line.names)
    return rf"\cvskills{{{latex(line.kind)}}}{{{names}}}" if line.kind else rf"\cvtext{{{names}}}"


def _run_on(skills: Skills) -> str:
    kinds = (rf"\cvkind{{{latex(line.kind)}}} " if line.kind else "" for line in skills.lines)
    names = (_listed(line.names) for line in skills.lines)
    return rf"{{\cvragged\cvtext{{{'. '.join(map(''.join, zip(kinds, names, strict=True)))}}}}}"


def _listed(names: Iterable[str]) -> str:
    """Names with commas between them. "Data modelling" isn't cut in two by the end of a line."""
    return ", ".join(latex(name).replace(" ", "~") for name in names)


def _short(entry: CvEntry) -> str:
    return rf"\cvline{{{latex(entry.title)}}}{{{latex(entry.place)}}}{{{latex(entry.when)}}}"


def _entry(entry: CvEntry) -> str:
    where = latex(entry.organization)
    if entry.url:
        address = link(entry.url, bare(entry.url))
        where = rf"{where} \cvbar {address}" if where else address
    return _with_points(entry, latex(entry.title), where, latex(entry.location))


def _small(entry: CvEntry, together: bool) -> str:
    """What isn't a job or a school says where it was beside its name."""
    more = [latex(entry.place)] if entry.place else []
    if entry.url:
        more.append(link(entry.url, bare(entry.url)))
    rest = "".join(f", {each}" for each in more)
    if together and entry.lines:
        rest += f": {' '.join(latex(sentence(line.text)) for line in entry.lines)}"
        entry = replace(entry, lines=())
    return _with_points(entry, latex(entry.title) + (rf"\textmd{{{rest}}}" if rest else ""))


def _with_points(entry: CvEntry, title: str, where: str = "", place: str = "") -> str:
    top = rf"\cventry{{{title}}}{{{where}}}{{{place}}}{{{latex(entry.when)}}}"
    points = [rf"\cvpoint{{{latex(line.text)}}}" for line in entry.lines]
    return "\n".join([top, *points, r"\cvend"])


def _letter(paper: LetterPaper, design: Design) -> str:
    text = _paragraphs(paper.paragraphs)
    if design.signature and text:
        # Between "Kind regards," and the name.
        before, line, name = text[-1].rpartition("\\\\\n")
        between = "\\\\\n\\cvsignature\\\\\n" if paper.ink else "\\\\[1.2cm]\n"
        text[-1] = before + (line and between) + name
    return "\n".join(
        [
            rf"\cvsection{{{latex(paper.subject)}}}",
            rf"\cvto{{{latex(paper.company)}}}{{{latex(paper.place)}}}{{{paper.date}}}",
            "\\begin{cvletter}\n" + "\n\n".join(text) + "\n\\end{cvletter}",
        ]
    )


def _day_header(paper: DayPaper) -> str:
    about = r" \cvbar ".join(latex(each) for each in (paper.name, paper.job) if each)
    place = link(paper.address, paper.place) if paper.address else latex(paper.place)
    return "\n  ".join(
        [
            rf"\cvheader{{{latex(paper.heading)}}}{{{about}}}%",
            f"{{{_side_by_side([latex(paper.when)])}}}%",
            f"{{{place}}}\n",
        ]
    )


def _day(paper: DayPaper) -> str:
    return "\n\n".join(map(_day_part, paper.parts)) + "\n"


def _day_part(part: DayPart) -> str:
    texts = [rf"\cvitem{{{_day_line(line)}}}" for line in part.lines]
    return "\n".join([rf"\cvsection{{{latex(part.heading)}}}", "\n\\cvskip{3pt}\n".join(texts)])


def _day_line(line: DayLine) -> str:
    lead = rf"\textbf{{{latex(line.lead)}}}" if line.lead else ""
    aside = rf"\cvquiet{{{latex(line.aside)}}}" if line.aside else ""
    said = [latex(each) for each in line.text.splitlines() if each.strip()]
    if lead and len(said) > 1:
        said, lead = [lead, *said], ""
    return " ".join(filter(None, [lead, r" \newline ".join(said), aside]))


def _signature(ink: Ink) -> str:
    """The shapes in the PDF's own words, which count in points, and from the bottom."""
    width, height = ink.size
    step = ink.step * _POINTS
    shapes = (
        " ".join([f"{x} {y} m", *(f"{x} {y} l" for x, y in others), "h"])
        for (x, y), *others in ink.corners()
    )
    return "\n".join(
        [
            "% Your signature, the way you drew it",
            rf"\newcommand{{\cvsignature}}{{\cvink{{{width:.2f}cm}}{{{height:.2f}cm}}{{%",
            f"{step:.5f} 0 0 -{step:.5f} 0 {height * _POINTS:.2f} cm",
            *(fill(shape, 96) for shape in shapes),
            "}}",
        ]
    )


def _paragraphs(found: list[list[str]]) -> list[str]:
    return ["\\\\\n".join(map(latex, lines)) for lines in found]
