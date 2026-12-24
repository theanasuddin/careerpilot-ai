"""A CV or a letter as plain text, for forms that have a box for it instead of a file."""

from collections.abc import Iterable

from careerpilot.cv.document import CvEntry
from careerpilot.typeset.design import Design
from careerpilot.typeset.paper import CvPaper, Languages, Paper, Skills, paragraphs, parts_of


def as_text(paper: Paper, design: Design) -> str:
    """With every point in one line, however long it is."""
    if not isinstance(paper, CvPaper):
        return paper.text
    ways = " | ".join(text for text, _ in paper.sender.ways)
    top = [paper.sender.name, paper.headline, ways, *paper.sender.links]
    blocks = ["\n".join(filter(None, top))]
    if summary := paragraphs(paper.cv.summary.text):
        blocks.append(_block("Summary", (" ".join(lines) for lines in summary)))
    for part in parts_of(paper.cv, design):
        if isinstance(part, Skills):
            kinds = (f"{line.kind}: " if line.kind else "" for line in part.lines)
            names = (", ".join(line.names) for line in part.lines)
            blocks.append(_block("Skills", map("".join, zip(kinds, names, strict=True))))
        elif isinstance(part, Languages):
            blocks.append(_block("Languages", [", ".join(part.names)]))
        else:
            # What has points under it stands apart from the next.
            apart = "\n\n" if any(entry.lines for entry in part.entries) else "\n"
            blocks.append(_block(part.heading, [apart.join(map(_entry, part.entries))]))
    return "\n\n".join(filter(None, blocks))


def _block(heading: str, lines: Iterable[str]) -> str:
    return "\n".join([heading.upper(), *lines])


def _entry(entry: CvEntry) -> str:
    said = ", ".join(filter(None, [entry.title, entry.place, entry.url]))
    top = f"{said} ({entry.when})" if entry.when else said
    return "\n".join([top, *(f"- {line.text}" for line in entry.lines)])
