"""HTML from an ad that's only text: its paragraphs, headings and lists."""

import html
import re
from collections.abc import Iterator

from landswell.ads.glued import cut_apart
from landswell.reading.blocks import classify_heading
from landswell.reading.skills import find_skills

BULLET = re.compile(r"^\s*(?:[-*\u2022\u25cf\u25aa\u25e6\u2023\u00b7\u2013\u2014]|\d{1,2}[.)])\s+")
_STARTS_LIKE_A_HEADING = re.compile(
    r"^\W*(?:what|who|how|why|where|about|your|our|you|we|the|must|nice|good to|bonus|key|main|"
    r"requirements?|qualifications?|responsibilit\w+|skills|experience$|benefits|perks|tech|"
    r"mitä|mikä|miksi|kuka|sinä|sinulla|me|tehtäv\w+|tarjoamme|odotamme|vaatimukset|"
    r"edellyt\w+|arvostamme|eduksi|katsomme|vad|varför|vi|du|din|dina|om|krav|kvalifikationer|"
    r"was|warum|wir|dein\w*|ihr\w*|über|anforderungen|aufgaben|das)\b",
    re.IGNORECASE,
)
MAX_ITEM = 320


def text_to_html(text: str) -> str:
    """Paragraphs, headings and lists from an ad pasted as plain text.

    Browsers drop the bullets when they copy a list as text, so several lines right under a
    heading count as a list too.
    """
    text = cut_apart(text.replace("\r\n", "\n"))
    lines = [" ".join(line.split()) for line in text.split("\n")]
    parts: list[str] = []
    under_heading = False
    runs = list(_runs(lines))
    for run in runs:
        first, *rest = run
        # The last line of all doesn't introduce anything.
        introduces = rest or run is not runs[-1]
        if introduces and is_heading(first, alone=not rest, spaced="" in lines):
            parts.append(f"<h3>{html.escape(first)}</h3>")
            under_heading = True
            run = rest
        if run:
            parts.append(_run_html(run, under_heading))
            under_heading = False
    return "".join(parts)


def _runs(lines: list[str]) -> Iterator[list[str]]:
    """Lines that belong together: up to a blank line or the next heading."""
    run: list[str] = []
    spaced = "" in lines
    for line in lines:
        if not line or (run and is_heading(line, alone=False, spaced=spaced)):
            if run:
                yield run
            run = [line] if line else []
        else:
            run.append(line)
    if run:
        yield run


def is_heading(line: str, *, alone: bool = False, spaced: bool = False) -> bool:
    """Whether a line introduces what comes after it. `alone` is one between two blank lines, and
    `spaced` says that the text has such lines."""
    if BULLET.match(line) or len(line) > 130:
        return False
    if line.endswith(":"):
        return True
    if len(line) > 80 or line.endswith((".", "!", ",", ";")) or classify_heading(line) is None:
        return False
    if find_skills(line) and not _STARTS_LIKE_A_HEADING.match(line):
        return False
    # Without blank lines around it, "Good communication skills" could be either. A heading
    # tends to start like one.
    return (alone and spaced) or _STARTS_LIKE_A_HEADING.match(line) is not None


def _run_html(run: list[str], under_heading: bool) -> str:
    bulleted = [bool(BULLET.match(line)) for line in run]
    if any(bulleted):
        out, items = "", ""
        for line, is_item in zip(run, bulleted, strict=True):
            if is_item:
                items += f"<li>{html.escape(BULLET.sub('', line))}</li>"
            elif items and line[:1].islower():
                items = f"{items.removesuffix('</li>')} {html.escape(line)}</li>"  # wrapped
            else:
                out += (f"<ul>{items}</ul>" if items else "") + f"<p>{html.escape(line)}</p>"
                items = ""
        return out + (f"<ul>{items}</ul>" if items else "")
    wrapped = sum(line[:1].islower() for line in run[1:]) >= max(1, len(run) // 3)
    if wrapped:
        return f"<p>{html.escape(' '.join(run))}</p>"
    if under_heading and len(run) > 1 and all(len(line) <= MAX_ITEM for line in run):
        return "<ul>" + "".join(f"<li>{html.escape(line)}</li>" for line in run) + "</ul>"
    return "".join(f"<p>{html.escape(line)}</p>" for line in run)
