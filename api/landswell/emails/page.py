"""How an email looks: one column in the app's colours, and the same as plain text.

An email is a heading and a few blocks below it, in the order that whoever writes it wants.

Mail programs differ far more than browsers do. Tables and inline styles work in all of them.
Those that know about dark mode read the style sheet at the top, and the others keep the light
colours or turn them dark on their own.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from html import escape

from landswell import SITE


@dataclass(frozen=True)
class Link:
    label: str
    url: str


@dataclass(frozen=True)
class JobCard:
    title: str
    url: str
    # "Example Oy, Helsinki (hybrid)"
    where: str
    # The score with a word for it: ("82", "Strong").
    fit: tuple[str, str] | None
    note: str = ""
    # "Listed 3 days ago. Apply by 28 December."
    facts: str = ""
    # Marked when others in the same email aren't.
    new: bool = False


@dataclass(frozen=True)
class Lead:
    """The one job that matters most, with what to do about it."""

    job: JobCard
    # "Best match today"
    label: str = ""
    # What's done for it, and what isn't: ("Your letter is ready", True).
    done: tuple[tuple[str, bool], ...] = ()
    buttons: tuple[Link, ...] = ()


@dataclass(frozen=True)
class Jobs:
    jobs: tuple[JobCard, ...]
    heading: str = ""


@dataclass(frozen=True)
class Item:
    text: str
    # A line below it, such as the job it's about. Empty when there's nothing more to say.
    about: str
    url: str = ""
    # "Today" or "Thu 14 January", for something with a day.
    when: str = ""
    late: bool = False


@dataclass(frozen=True)
class Listing:
    # Empty when the email is about nothing else.
    heading: str
    items: tuple[Item, ...]


@dataclass(frozen=True)
class Steps:
    """What to do, one after the other."""

    items: tuple[Item, ...]


@dataclass(frozen=True)
class Numbers:
    """A few of them side by side: ("2", "applications sent")."""

    numbers: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Said:
    """What someone wrote, in their own words and lines."""

    words: str


@dataclass(frozen=True)
class Buttons:
    links: tuple[Link, ...]
    # The first one is what most people will want, unless something above it is.
    quiet: bool = False


# Those with nothing in them are left out.
type Block = Lead | Jobs | Listing | Steps | Numbers | Said | Buttons


@dataclass(frozen=True)
class Page:
    subject: str
    # What a mail program shows after the subject.
    preview: str
    heading: str
    date: str
    summary: str
    blocks: tuple[Block, ...] = ()
    # Why they get this, and how to change it.
    small_print: str = ""
    small_links: tuple[Link, ...] = ()


# As HTML

# Outlook on Windows knows the first one. That's for the emails that lose the line for Outlook
# below on their way (sign_in.py).
_FONT = "'Segoe UI',system-ui,-apple-system,Roboto,'Helvetica Neue',Arial,sans-serif"
# The light colours of the app, and what the style sheet puts in their place in the dark.
_FILL, _SURFACE, _LINE = "#f5f5f5", "#ffffff", "#dcdcdc"
_COLORS = {"text": "#000000", "muted": "#5f5f5f", "red": "#d41f1f", "late": "#9e4807"} | {
    "good": "#15703a"
}
_RED = _COLORS["red"]
# A picture of 30 by 30, drawn for screens with twice as many dots. Where pictures are blocked
# there's a dark tile, and the name is beside it either way.
_LOGO = f"{SITE}/email/logo.png"

_STYLES = """\
:root { color-scheme: light dark; supported-color-schemes: light dark; }
a { text-decoration: none; }
a:hover { text-decoration: underline; }
@media (max-width: 480px) {
  .edge { padding: 20px 14px 28px !important; }
  .inside { padding-left: 16px !important; padding-right: 16px !important; }
  .heading { font-size: 25px !important; }
  .number { padding: 14px 10px !important; }
}
@media (prefers-color-scheme: dark) {
  .fill { background-color: #0f0f0f !important; }
  .surface { background-color: #161616 !important; }
  .line { border-color: #262626 !important; }
  .text { color: #ffffff !important; }
  .muted { color: #a0a0a0 !important; }
  .red { color: #ff4d4d !important; }
  .late { color: #fbbf24 !important; }
  .good { color: #4ade80 !important; }
  .full { background-color: #ffffff !important; }
  .rest { background-color: #383838 !important; }
}"""
# Outlook on Windows takes the first font it doesn't know for Times New Roman.
_OUTLOOK = (
    "<!--[if mso]><style>* { font-family: Arial, sans-serif !important; }</style><![endif]-->"
)
_TABLE = '<table role="presentation" cellpadding="0" cellspacing="0" border="0"'


def as_html(page: Page) -> str:
    rows = "\n".join([_top(page), *map(_block, _those_with_something(page)), _foot(page)])
    return f"""\
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="supported-color-schemes" content="light dark">
<title>{escape(page.subject)}</title>
<style>
{_STYLES}
</style>
{_OUTLOOK}
</head>
<body class="fill" style="margin:0;padding:0;background-color:{_FILL};">
<div style="display:none;max-height:0;overflow:hidden;">{escape(page.preview)}{_HIDE_THE_REST}</div>
{_TABLE} class="fill" width="100%" style="background-color:{_FILL};">
<tr><td align="center" class="edge" style="padding:32px 24px 40px;">
{_TABLE} width="100%" style="max-width:600px;font-family:{_FONT};text-align:left;">
{rows}
</table>
</td></tr>
</table>
</body>
</html>
"""


# Mail programs fill the preview up with whatever comes next, unless there's nothing to see.
_HIDE_THE_REST = "&#847;&zwnj;&nbsp;" * 60


def _those_with_something(page: Page) -> list[Block]:
    def has_something(block: Block) -> bool:
        match block:
            case Lead():
                return True
            case Said(words):
                return bool(words)
            case Jobs(jobs):
                return bool(jobs)
            case Listing(_, items) | Steps(items):
                return bool(items)
            case Numbers(numbers):
                return bool(numbers)
            case Buttons():
                return bool(block.links)

    return [block for block in page.blocks if has_something(block)]


def _block(block: Block) -> str:
    match block:
        case Lead():
            return _lead(block)
        case Jobs():
            return _jobs(block)
        case Listing():
            return _listing(block)
        case Steps():
            return _steps(block)
        case Numbers():
            return _numbers(block)
        case Said():
            return _row(_card(_words(block.words)), 24)
        case Buttons():
            return _row(_buttons(block.links, quiet=block.quiet), 24)


# For links, where a mail program doesn't read the style sheet.
_NO_LINE = "text-decoration:none;"


def _text(size: int, color: str = "text", *, bold: bool = False, line: float = 1.5) -> str:
    """The class and the style of some text."""
    weight = "font-weight:600;" if bold else ""
    value = _COLORS[color]
    return f'class="{color}" style="color:{value};font-size:{size}px;line-height:{line};{weight}'


def _row(content: str, space_above: int) -> str:
    return f'<tr><td style="padding-top:{space_above}px;">{content}</td></tr>'


def _card(content: str, *, padding: str = "20px 22px") -> str:
    return f"""\
{_TABLE} class="surface line" width="100%" \
style="background-color:{_SURFACE};border:1px solid {_LINE};border-radius:14px;">
<tr><td class="inside" style="padding:{padding};">
{content}
</td></tr>
</table>"""


def _heading(words: str) -> str:
    return f'<h2 {_text(17, bold=True, line=1.3)}margin:0;">{escape(words)}</h2>'


def _under(heading: str, content: str) -> str:
    """A block of its own when it has a heading, and close to the one before when it hasn't."""
    if not heading:
        return _row(content, 12)
    return "\n".join([_row(_heading(heading), 34), _row(content, 12)])


# The line of the app that fades out at its ends. Programs that can't do that show none.
_FADING_LINE = (
    '<div style="height:1px;line-height:1px;font-size:1px;background-image:linear-gradient('
    '90deg,rgba(255,45,45,0),#ff2d2d 30%,#ff2d2d 70%,rgba(255,45,45,0));">&nbsp;</div>'
)


def _top(page: Page) -> str:
    logo = (
        f'<img src="{_LOGO}" width="30" height="30" alt="" style="display:block;width:30px;'
        'height:30px;border:0;border-radius:8px;background-color:#0f0f0f;">'
    )
    parts = [
        f"""\
<tr><td>
{_TABLE} width="100%"><tr>
<td width="30">{logo}</td>
<td {_text(16, bold=True)}padding-left:10px;">Landswell</td>
<td align="right" {_text(13, "muted")}">{escape(page.date)}</td>
</tr></table>
</td></tr>""",
        _row(_FADING_LINE, 16),
        _row(
            f'<h1 class="text heading" style="color:{_COLORS["text"]};font-size:28px;'
            f'line-height:1.2;margin:0;font-weight:700;letter-spacing:-0.02em;">'
            f"{escape(page.heading)}</h1>",
            28,
        ),
    ]
    if page.summary:
        parts.append(_row(f'<p {_text(16, "muted")}margin:0;">{escape(page.summary)}</p>', 8))
    return "\n".join(parts)


def _words(words: str) -> str:
    lines = escape(words).replace("\n", "<br>")
    return f'<div {_text(15, line=1.6)}overflow-wrap:anywhere;">{lines}</div>'


# A chip like those in the app.
_NEW = (
    f'<span class="text line" style="display:inline-block;padding:0 8px;'
    f"border:1px solid {_LINE};border-radius:10px;color:{_COLORS['text']};font-size:12px;"
    'line-height:18px;vertical-align:1px;">New</span>'
)


def _score(fit: tuple[str, str], size: int) -> str:
    """The number, a line that's as full as it is high, and the word for it."""
    number, word = fit
    wide = size * 2
    full = round(wide * min(max(int(number), 0), 100) / 100) if number.isdecimal() else wide
    rest = (
        f'<td class="rest" width="{wide - full}" height="3" '
        'style="background-color:#dcdcdc;font-size:1px;line-height:1px;">&nbsp;</td>'
        if full < wide
        else ""
    )
    return f"""\
<td align="right" valign="top" style="padding-left:18px;white-space:nowrap;">
<div {_text(size, bold=True, line=1.1)}letter-spacing:-0.02em;">{escape(number)}</div>
{_TABLE} align="right" width="{wide}" style="margin:5px 0 3px;"><tr>
<td class="full" width="{full}" height="3" \
style="background-color:#000000;font-size:1px;line-height:1px;">&nbsp;</td>{rest}
</tr></table>
<div {_text(12, "muted")}clear:both;">{escape(word)}</div>
</td>"""


def _job_top(job: JobCard, title: int, score: int) -> str:
    """The title, where it is and how well it fits."""
    new = f" {_NEW}" if job.new else ""
    return f"""\
{_TABLE} width="100%"><tr>
<td valign="top">
<a href="{escape(job.url)}" {_text(title, bold=True, line=1.3)}{_NO_LINE}">\
{escape(job.title)}</a>{new}
<div {_text(14, "muted")}margin-top:3px;">{escape(job.where)}</div>
</td>
{_score(job.fit, score) if job.fit else ""}
</tr></table>"""


def _lead(lead: Lead) -> str:
    job = lead.job
    parts = [_job_top(job, 20, 30)]
    if lead.label:
        parts.insert(
            0, f'<p {_text(13, "red", bold=True)}margin:0 0 8px;">{escape(lead.label)}</p>'
        )
    if job.note:
        parts.append(f'<p {_text(15, line=1.6)}margin:14px 0 0;">{escape(job.note)}</p>')
    if lead.done:
        parts.append(_done(lead.done))
    if job.facts:
        parts.append(f'<p {_text(13, "muted")}margin:12px 0 0;">{escape(job.facts)}</p>')
    if lead.buttons:
        parts.append(f'<div style="padding-top:18px;">{_buttons(lead.buttons)}</div>')
    # Buttons have room below them already, for when they stand one below the other.
    below = 14 if lead.buttons else 22
    return _row(_card("\n".join(parts), padding=f"22px 24px {below}px"), 24)


def _done(done: Iterable[tuple[str, bool]]) -> str:
    rows = "\n".join(
        f"<tr><td {_text(15, 'good' if is_done else 'muted', bold=True)}"
        f'padding:3px 10px 3px 0;">{"&#10003;" if is_done else "&#9675;"}</td>'
        f'<td {_text(15, "text" if is_done else "muted")}padding:3px 0;">{escape(what)}</td></tr>'
        for what, is_done in done
    )
    return f'{_TABLE} style="margin-top:12px;">\n{rows}\n</table>'


def _jobs(block: Jobs) -> str:
    """Several in one card, with a line between them."""
    rows: list[str] = []
    for index, job in enumerate(block.jobs):
        note = f'<p {_text(14)}margin:8px 0 0;">{escape(job.note)}</p>' if job.note else ""
        facts = (
            f'<p {_text(13, "muted")}margin:8px 0 0;">{escape(job.facts)}</p>' if job.facts else ""
        )
        line = f"border-top:1px solid {_LINE};" if index else ""
        rows.append(
            f'<tr><td class="line inside" style="{line}padding:18px 22px;">\n'
            f"{_job_top(job, 16, 20)}\n{note}{facts}</td></tr>"
        )
    card = (
        f'{_TABLE} class="surface line" width="100%" style="background-color:{_SURFACE};'
        f'border:1px solid {_LINE};border-radius:14px;">\n{"\n".join(rows)}\n</table>'
    )
    return _under(block.heading, card)


def _listing(listing: Listing) -> str:
    rows = "\n".join(map(_item, listing.items))
    table = f'{_TABLE} width="100%">\n{rows}\n</table>'
    if listing.heading:
        return _under(listing.heading, table)
    return _row(table, 16)


def _item(item: Item) -> str:
    line = f"border-top:1px solid {_LINE};"
    when = ""
    if item.when:
        color = "late" if item.late else "text"
        when = (
            f'<td class="line" valign="top" width="92" style="{line}padding:12px 12px 12px 0;">'
            f'<span {_text(14, color, bold=True)}">{escape(item.when)}</span></td>\n'
        )
    about = (
        f'\n<div {_text(13, "muted")}margin-top:1px;">{escape(item.about)}</div>'
        if item.about
        else ""
    )
    return f"""\
<tr>
{when}<td class="line" valign="top" style="{line}padding:12px 0;">
{_linked(item, 14)}{about}
</td>
</tr>"""


def _linked(item: Item, size: int, *, bold: bool = False) -> str:
    style = _text(size, bold=bold)
    if not item.url:
        return f'<div {style}">{escape(item.text)}</div>'
    return f'<a href="{escape(item.url)}" {style}{_NO_LINE}">{escape(item.text)}</a>'


def _steps(steps: Steps) -> str:
    rows = "\n".join(
        f"""\
<tr>
<td valign="top" width="30" style="padding:9px 14px 9px 0;">
<div class="text line" style="width:28px;height:28px;border:1px solid {_LINE};border-radius:15px;\
color:{_COLORS["text"]};font-size:13px;line-height:28px;font-weight:600;text-align:center;">\
{number}</div>
</td>
<td valign="top" style="padding:9px 0;">
{_linked(item, 16, bold=True)}
<div {_text(14, "muted")}margin-top:2px;">{escape(item.about)}</div>
</td>
</tr>"""
        for number, item in enumerate(steps.items, start=1)
    )
    return _row(_card(f'{_TABLE} width="100%">\n{rows}\n</table>', padding="13px 22px"), 24)


def _numbers(block: Numbers) -> str:
    share = 100 // len(block.numbers)
    cells = "\n".join(
        f'<td class="line number" valign="top" width="{share}%" '
        f'style="{f"border-left:1px solid {_LINE};" if index else ""}padding:16px 18px;">'
        f'<div {_text(26, bold=True, line=1.15)}letter-spacing:-0.02em;">{escape(number)}</div>'
        f'<div {_text(13, "muted", line=1.35)}margin-top:4px;">{escape(what)}</div></td>'
        for index, (number, what) in enumerate(block.numbers)
    )
    table = f"""\
{_TABLE} class="surface line" width="100%" \
style="background-color:{_SURFACE};border:1px solid {_LINE};border-radius:14px;"><tr>
{cells}
</tr></table>"""
    return _row(table, 24)


def _buttons(links: Iterable[Link], *, quiet: bool = False) -> str:
    """Side by side where there's room, and one below the other on a narrow screen."""
    return "\n".join(
        _button(link, main=index == 0 and not quiet) for index, link in enumerate(links)
    )


def _button(link: Link, *, main: bool) -> str:
    color = f"background-color:{_RED};border:1px solid {_RED};" if main else ""
    quiet = "" if main else f"background-color:{_SURFACE};border:1px solid {_LINE};"
    words = "color:#ffffff;" if main else f"color:{_COLORS['text']};"
    cell = "" if main else ' class="surface line"'
    label = "" if main else ' class="text"'
    return f"""\
{_TABLE} align="left" style="margin:0 10px 8px 0;border-collapse:separate;"><tr>
<td{cell} style="{color}{quiet}border-radius:9px;">
<a href="{escape(link.url)}"{label} style="display:inline-block;padding:11px 18px;{words}\
font-size:15px;line-height:1.35;font-weight:600;{_NO_LINE}">{escape(link.label)}</a>
</td></tr></table>"""


def _foot(page: Page) -> str:
    links = " &nbsp; ".join(
        f'<a href="{escape(link.url)}" {_text(12, "muted")}text-decoration:underline;">'
        f"{escape(link.label)}</a>"
        for link in page.small_links
    )
    return f"""\
<tr><td style="padding-top:40px;">
<div class="line" style="border-top:1px solid {_LINE};padding-top:16px;">
<p {_text(12, "muted")}margin:0;">{escape(page.small_print)}</p>
<p style="margin:6px 0 0;">{links}</p>
</div>
</td></tr>"""


# As plain text


def as_plain(page: Page) -> str:
    parts = [f"{page.heading}\n{page.date}".strip(), page.summary]
    for block in _those_with_something(page):
        parts += _in_words(block)
    small = "\n".join(
        [page.small_print, *(f"{link.label}: {link.url}" for link in page.small_links)]
    )
    parts.append(f"--\n{small}")
    return "\n\n".join(filter(None, parts)) + "\n"


def _in_words(block: Block) -> list[str]:
    match block:
        case Lead(job, label, done, buttons):
            # The job's own page is behind the first button, or else behind its title.
            where_to = [f"{link.label}: {link.url}" for link in buttons] or [job.url]
            doing = [f"[{'x' if is_done else ' '}] {what}" for what, is_done in done]
            return [_lines(label, *_job_lines(replace(job, url="")), *doing, *where_to)]
        case Jobs(jobs, heading):
            return [heading.upper(), *(_lines(*_job_lines(job)) for job in jobs)]
        case Listing(heading, items):
            return [heading.upper(), *map(_plain_item, items)]
        case Steps(items):
            return [f"{number}. {_plain_item(item)}" for number, item in enumerate(items, start=1)]
        case Numbers(numbers):
            return ["\n".join(f"{number} {what}" for number, what in numbers)]
        case Said(words):
            return [words]
        case Buttons():
            return [f"{link.label}:\n{link.url}" for link in block.links]


def _job_lines(job: JobCard) -> tuple[str, ...]:
    fit = f" Fit {job.fit[0]}, {job.fit[1].lower()}." if job.fit else ""
    title = f"{job.title} (new)" if job.new else job.title
    return title, f"{job.where}.{fit}", job.note, job.facts, job.url


def _lines(*lines: str) -> str:
    return "\n".join(filter(None, lines))


def _plain_item(item: Item) -> str:
    return _lines(f"{item.when}: {item.text}" if item.when else item.text, item.about, item.url)
