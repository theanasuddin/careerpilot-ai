"""How an email looks: one column in the app's colours, and the same as plain text.

Mail programs differ far more than browsers do. Tables and inline styles work in all of them.
Those that know about dark mode read the style sheet at the top, and the others keep the light
colours or turn them dark on their own.
"""

from dataclasses import dataclass
from html import escape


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
    note: str
    # "Listed 3 days ago. Apply by 28 December."
    facts: str
    # Marked when others in the same email aren't.
    new: bool = False


@dataclass(frozen=True)
class Item:
    text: str
    # A line below it, such as the job it's about.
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
class Page:
    subject: str
    # What a mail program shows after the subject.
    preview: str
    heading: str
    date: str
    summary: str
    # What someone wrote, in their own words and lines.
    said: str = ""
    jobs: tuple[JobCard, ...] = ()
    button: Link | None = None
    # Those without any items are left out.
    lists: tuple[Listing, ...] = ()
    # Why they get this, and how to change it.
    small_print: str = ""
    small_links: tuple[Link, ...] = ()


# As HTML

# Outlook on Windows knows the first one. That's for the emails that lose the line for Outlook
# below on their way (sign_in.py).
_FONT = "'Segoe UI',system-ui,-apple-system,Roboto,'Helvetica Neue',Arial,sans-serif"
# The light colours of the app, and what the style sheet puts in their place in the dark.
_FILL, _SURFACE, _LINE = "#f5f5f5", "#ffffff", "#dcdcdc"
_TEXT, _MUTED, _RED = "#000000", "#5f5f5f", "#d41f1f"

_STYLES = """\
:root { color-scheme: light dark; supported-color-schemes: light dark; }
a { text-decoration: none; }
a:hover { text-decoration: underline; }
@media (max-width: 480px) {
  .edge { padding-left: 16px !important; padding-right: 16px !important; }
  .inside { padding: 16px !important; }
}
@media (prefers-color-scheme: dark) {
  .fill { background-color: #0f0f0f !important; }
  .surface { background-color: #161616 !important; }
  .line { border-color: #262626 !important; }
  .text { color: #ffffff !important; }
  .muted { color: #a0a0a0 !important; }
  .red { color: #ff4d4d !important; }
  .late { color: #fbbf24 !important; }
}"""
# Outlook on Windows takes the first font it doesn't know for Times New Roman.
_OUTLOOK = (
    "<!--[if mso]><style>* { font-family: Arial, sans-serif !important; }</style><![endif]-->"
)


def as_html(page: Page) -> str:
    parts = [_top(page)]
    if page.said:
        parts.append(_said(page.said))
    parts += [_job(job, 20 if job is page.jobs[0] else 12) for job in page.jobs]
    button = [_button(page.button)] if page.button else []
    lists = [_list(each) for each in page.lists if each.items]
    # It's about the jobs, and without any it's about the list.
    parts += [*button, *lists] if page.jobs else [*lists, *button]
    parts.append(_foot(page))
    rows = "\n".join(parts)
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
<table role="presentation" class="fill" width="100%" cellpadding="0" cellspacing="0" border="0" \
style="background-color:{_FILL};">
<tr><td align="center" class="edge" style="padding:32px 24px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" \
style="max-width:600px;font-family:{_FONT};text-align:left;">
{rows}
</table>
</td></tr>
</table>
</body>
</html>
"""


# Mail programs fill the preview up with whatever comes next, unless there's nothing to see.
_HIDE_THE_REST = "&#847;&zwnj;&nbsp;" * 60


# For links, where a mail program doesn't read the style sheet.
_NO_LINE = "text-decoration:none;"


def _text(size: int, color: str = "text", *, bold: bool = False, line: float = 1.5) -> str:
    """The class and the style of some text."""
    value = {"text": _TEXT, "muted": _MUTED, "red": _RED, "late": "#9e4807"}[color]
    weight = "font-weight:600;" if bold else ""
    return f'class="{color}" style="color:{value};font-size:{size}px;line-height:{line};{weight}'


def _row(content: str, space_above: int) -> str:
    return f'<tr><td style="padding-top:{space_above}px;">{content}</td></tr>'


def _top(page: Page) -> str:
    return "\n".join(
        [
            f"""\
<tr><td>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
<td {_text(15, bold=True)}">CareerPilot</td>
<td align="right" {_text(13, "muted")}">{escape(page.date)}</td>
</tr></table>
</td></tr>""",
            _row(
                f'<h1 {_text(26, line=1.25)}margin:0;font-weight:700;letter-spacing:-0.02em;">'
                f"{escape(page.heading)}</h1>",
                28,
            ),
            _row(f'<p {_text(15, "muted")}margin:0;">{escape(page.summary)}</p>', 6),
        ]
    )


def _said(words: str) -> str:
    return _row(
        f"""\
<table role="presentation" class="surface line" width="100%" cellpadding="0" cellspacing="0" \
border="0" style="background-color:{_SURFACE};border:1px solid {_LINE};border-radius:12px;">
<tr><td class="inside" style="padding:18px 20px;">
<div {_text(15)}overflow-wrap:anywhere;">{escape(words).replace("\n", "<br>")}</div>
</td></tr>
</table>""",
        20,
    )


# A chip like those in the app.
_NEW = (
    f'<span class="text line" style="display:inline-block;margin-left:4px;padding:0 8px;'
    f"border:1px solid {_LINE};border-radius:10px;color:{_TEXT};font-size:12px;"
    'line-height:18px;vertical-align:1px;">New</span>'
)


def _job(job: JobCard, space_above: int) -> str:
    score = ""
    if job.fit:
        number, word = job.fit
        score = f"""\
<td align="right" valign="top" style="padding-left:16px;white-space:nowrap;">
<div {_text(20, bold=True, line=1.2)}">{escape(number)}</div>
<div {_text(12, "muted")}">{escape(word)}</div>
</td>"""
    note = f'<p {_text(14)}margin:12px 0 0;">{escape(job.note)}</p>' if job.note else ""
    new = f" {_NEW}" if job.new else ""
    return _row(
        f"""\
<table role="presentation" class="surface line" width="100%" cellpadding="0" cellspacing="0" \
border="0" style="background-color:{_SURFACE};border:1px solid {_LINE};border-radius:12px;">
<tr><td class="inside" style="padding:18px 20px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
<td valign="top">
<a href="{escape(job.url)}" {_text(16, bold=True, line=1.35)}{_NO_LINE}">\
{escape(job.title)}</a>{new}
<div {_text(14, "muted")}margin-top:2px;">{escape(job.where)}</div>
</td>
{score}
</tr></table>
{note}
<p {_text(13, "muted")}margin:12px 0 0;">{escape(job.facts)} \
<a href="{escape(job.url)}" \
{_text(13, "red", bold=True)}{_NO_LINE}white-space:nowrap;">See the job</a></p>
</td></tr>
</table>""",
        space_above,
    )


def _list(listing: Listing) -> str:
    rows = "\n".join(map(_item, listing.items))
    table = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'border="0">\n{rows}\n</table>'
    )
    if not listing.heading:
        return _row(table, 20)
    heading = escape(listing.heading)
    title = f'<h2 {_text(17, bold=True, line=1.3)}margin:0;">{heading}</h2>'
    return "\n".join([_row(title, 32), _row(table, 10)])


def _item(item: Item) -> str:
    when = ""
    if item.when:
        color = "late" if item.late else "text"
        when = f"""\
<td class="line" valign="top" width="96" \
style="border-top:1px solid {_LINE};padding:12px 12px 12px 0;">
<span {_text(14, color, bold=True)}">{escape(item.when)}</span>
</td>
"""
    text = (
        f'<a href="{escape(item.url)}" {_text(14)}{_NO_LINE}">{escape(item.text)}</a>'
        if item.url
        else f'<div {_text(14)}">{escape(item.text)}</div>'
    )
    return f"""\
<tr>
{when}<td class="line" valign="top" style="border-top:1px solid {_LINE};padding:12px 0;">
{text}
<div {_text(13, "muted")}">{escape(item.about)}</div>
</td>
</tr>"""


def _button(link: Link) -> str:
    return _row(
        f"""\
<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>
<td style="background-color:{_RED};border-radius:8px;">
<a href="{escape(link.url)}" style="display:inline-block;padding:11px 18px;color:#ffffff;\
font-size:14px;line-height:1.4;font-weight:600;{_NO_LINE}">{escape(link.label)}</a>
</td></tr></table>""",
        24,
    )


def _foot(page: Page) -> str:
    links = " &nbsp; ".join(
        f'<a href="{escape(link.url)}" {_text(12, "muted")}text-decoration:underline;">'
        f"{escape(link.label)}</a>"
        for link in page.small_links
    )
    return f"""\
<tr><td style="padding-top:36px;">
<div class="line" style="border-top:1px solid {_LINE};padding-top:16px;">
<p {_text(12, "muted")}margin:0;">{escape(page.small_print)}</p>
<p style="margin:6px 0 0;">{links}</p>
</div>
</td></tr>"""


# As plain text


def as_plain(page: Page) -> str:
    parts = [f"{page.heading}\n{page.date}", page.summary]
    if page.said:
        parts.append(page.said)
    parts += [
        "\n".join(
            filter(
                None,
                [
                    f"{job.title} (new)" if job.new else job.title,
                    f"{job.where}."
                    + (f" Fit {job.fit[0]}, {job.fit[1].lower()}." if job.fit else ""),
                    job.note,
                    job.facts,
                    job.url,
                ],
            )
        )
        for job in page.jobs
    ]
    button = [f"{page.button.label}:\n{page.button.url}"] if page.button else []
    lists: list[str] = []
    for listing in page.lists:
        if listing.heading and listing.items:
            lists.append(listing.heading.upper())
        lists += [_plain_item(each) for each in listing.items]
    parts += [*button, *lists] if page.jobs else [*lists, *button]
    small = "\n".join(
        [page.small_print, *(f"{link.label}: {link.url}" for link in page.small_links)]
    )
    parts.append(f"--\n{small}")
    return "\n\n".join(parts) + "\n"


def _plain_item(item: Item) -> str:
    said = f"{item.when}: {item.text}" if item.when else item.text
    return "\n".join(filter(None, [said, item.about, item.url]))
