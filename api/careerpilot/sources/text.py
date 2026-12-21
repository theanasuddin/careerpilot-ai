"""Cleaning job ad text: safe HTML for display, plain text for search, keys for dedupe."""

import html
import re
import unicodedata
from html.parser import HTMLParser
from typing import ClassVar

import nh3

from careerpilot.sources.base import EmploymentType, WorkMode

ALLOWED_TAGS = {
    "a",
    "b",
    "blockquote",
    "br",
    "code",
    "em",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "i",
    "li",
    "ol",
    "p",
    "pre",
    "strong",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
}
# Headings inside an ad sit below the job title, so h1 becomes h2.
_H1 = re.compile(r"<(/?)h1(\s[^>]*)?>", re.IGNORECASE)
_EMPTY_BLOCK = re.compile(r"<(p|li|h[2-6]|strong|b|em)>(\s|&nbsp;|<br\s*/?>)*</\1>", re.IGNORECASE)
_BLANK_RUN = re.compile(r"(<br\s*/?>\s*){3,}", re.IGNORECASE)
# Line breaks at the very start or end of a paragraph or list item only add a blank line.
_LEADING_BREAK = re.compile(r"(<(?:p|li|h[2-6])>)(?:\s|&nbsp;|<br\s*/?>)+", re.IGNORECASE)
_TRAILING_BREAK = re.compile(r"(?:\s|&nbsp;|<br\s*/?>)+(</(?:p|li|h[2-6])>)", re.IGNORECASE)


def sanitize_html(raw: str) -> str:
    """Keep the structure of an ad (paragraphs, lists, headings, links) and nothing else."""
    if not raw:
        return ""
    cleaned = nh3.clean(
        _H1.sub(r"<\1h2>", raw),
        tags=ALLOWED_TAGS,
        attributes={"a": {"href"}},
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer nofollow",
        strip_comments=True,
    )
    cleaned = _TRAILING_BREAK.sub(r"\1", _LEADING_BREAK.sub(r"\1", cleaned))
    previous = None
    while previous != cleaned:
        previous = cleaned
        cleaned = _EMPTY_BLOCK.sub("", cleaned)
    return _BLANK_RUN.sub("<br><br>", cleaned).strip()


class _TextExtractor(HTMLParser):
    BLOCKS: ClassVar[set[str]] = {
        "p",
        "div",
        "br",
        "li",
        "ul",
        "ol",
        "tr",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.BLOCKS:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("- ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def html_to_text(raw: str) -> str:
    if not raw:
        return ""
    parser = _TextExtractor()
    parser.feed(raw)
    parser.close()
    text = "".join(parser.parts).replace("\xa0", " ")
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def unescape_html(raw: str | None) -> str:
    """Greenhouse sends its HTML entity-encoded once more."""
    return html.unescape(raw or "")


# Letters that NFKD leaves alone because they aren't an accent on a base letter.
_SPECIAL_LETTERS = str.maketrans(
    {
        "ø": "o",
        "æ": "ae",
        "œ": "oe",
        "ß": "ss",
        "ł": "l",
        "đ": "d",
        "ð": "d",
        "þ": "th",
        "\u0131": "i",
    }
)


def fold(value: str) -> str:
    """Lowercase, without accents, letters and digits only, single spaces."""
    decomposed = unicodedata.normalize("NFKD", value.lower().translate(_SPECIAL_LETTERS))
    ascii_only = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", ascii_only.lower()).strip()


_INTERNSHIP = re.compile(
    r"\b(intern|interns|internship|trainee|summer job|summer worker|kesatyo|kesatyontekija|"
    r"harjoittelija)\b"
)
_THESIS = re.compile(r"\b(thesis|diplomityo|opinnaytetyo|gradu)\b")
_PART_TIME = re.compile(r"\b(part time|osa aikainen)\b")
_CONTRACT = re.compile(
    r"\b(contract|contractor|freelance|freelancer|fixed term|temporary|maaraaikainen)\b"
)
_FULL_TIME = re.compile(r"\b(full time|permanent|vakituinen|kokoaikainen)\b")


def employment_type_from(*texts: str | None) -> EmploymentType | None:
    """Read the type from a board's own label, or failing that from the title."""
    joined = fold(" ".join(text for text in texts if text))
    if not joined:
        return None
    if _THESIS.search(joined):
        return "thesis"
    if _INTERNSHIP.search(joined):
        return "internship"
    if _PART_TIME.search(joined):
        return "part_time"
    if _CONTRACT.search(joined):
        return "contract"
    if _FULL_TIME.search(joined):
        return "full_time"
    return None


_REMOTE = re.compile(
    r"\b(remote|remotely|home based|work from home|wfh|anywhere|distributed|etatyo|fully remote)\b"
)
_HYBRID = re.compile(r"\b(hybrid|hybridi|hybridityo)\b")
_ONSITE = re.compile(r"\b(on site|onsite|in office|office based|lahityo)\b")


def work_mode_from(*texts: str | None) -> WorkMode | None:
    joined = fold(" ".join(text for text in texts if text))
    if _HYBRID.search(joined):
        return "hybrid"
    if _REMOTE.search(joined):
        return "remote"
    if _ONSITE.search(joined):
        return "onsite"
    return None


_OPEN_APPLICATION = re.compile(
    r"\b(open application|open applications|spontaneous application|general application|"
    r"talent pool|talent network|talent community|future opportunities|candidatura spontanea|"
    r"avoin hakemus|avoimet hakemukset|oppen ansokan|spontanansokan)\b"
)


def is_open_application(title: str) -> bool:
    """A standing "send us your CV" ad rather than a job."""
    return bool(_OPEN_APPLICATION.search(fold(title)))


_LANGUAGE_WORDS = {
    "en": {"and", "the", "you", "we", "with", "for", "our", "will", "are", "your", "of", "to"},
    "fi": {"ja", "on", "etta", "olet", "meilla", "kanssa", "seka", "sinulla", "tyo", "myos", "tai"},
    "sv": {"och", "att", "du", "vi", "som", "med", "har", "ar", "dig", "oss", "pa", "inom"},
    "de": {"und", "die", "der", "wir", "mit", "fur", "sie", "das", "ist", "bei", "zu"},
}


def guess_language(text: str) -> str | None:
    """Which language an ad is written in, from its most common short words."""
    words = fold(text[:4000]).split()
    if len(words) < 20:
        return None
    counts = {
        language: sum(1 for word in words if word in vocabulary)
        for language, vocabulary in _LANGUAGE_WORDS.items()
    }
    language, hits = max(counts.items(), key=lambda item: item[1])
    return language if hits >= 5 else None
