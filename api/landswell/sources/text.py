"""Cleaning job ad text: safe HTML for display, plain text for search, keys for dedupe."""

import html
import json
import re
import unicodedata
from html.parser import HTMLParser
from typing import ClassVar

import nh3

from landswell.sources.base import EmploymentType, WorkMode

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
_H1 = re.compile(r"<(/?)h1(\s[^<>]*+)?>", re.IGNORECASE)
# More HTML than any ad needs. Some have their pictures written into it.
_LONGEST_AD = 200_000
_PICTURE_DATA = re.compile(r"\bdata:image/[^\"'\s<>]*+", re.IGNORECASE)
# So many spaces and breaks say nothing, and would keep the patterns below busy.
_LONG_GAP = re.compile(r"(?:\s|&nbsp;|<br\s*/?>){30,}+", re.IGNORECASE)
# An empty box in an empty box, and so on. Nobody writes more of them than this.
_MOST_ROUNDS = 12
_EMPTY_BLOCK = re.compile(r"<(p|li|h[2-6]|strong|b|em)>(\s|&nbsp;|<br\s*/?>)*</\1>", re.IGNORECASE)
_BLANK_RUN = re.compile(r"(<br\s*/?>\s*){3,}", re.IGNORECASE)
# Line breaks at the very start or end of a paragraph or list item only add a blank line.
_LEADING_BREAK = re.compile(r"(<(?:p|li|h[2-6])>)(?:\s|&nbsp;|<br\s*/?>)+", re.IGNORECASE)
_TRAILING_BREAK = re.compile(r"(?:\s|&nbsp;|<br\s*/?>)+(</(?:p|li|h[2-6])>)", re.IGNORECASE)


def sanitize_html(raw: str) -> str:
    """Keep the structure of an ad (paragraphs, lists, headings, links) and nothing else."""
    if not raw:
        return ""
    if len(raw) > _LONGEST_AD:
        raw = _PICTURE_DATA.sub("", raw)[:_LONGEST_AD]
    cleaned = nh3.clean(
        _H1.sub(r"<\1h2>", raw),
        tags=ALLOWED_TAGS,
        attributes={"a": {"href"}},
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer nofollow",
        strip_comments=True,
    )
    cleaned = _LONG_GAP.sub(lambda gap: "<br><br>" if "<" in gap[0] else " ", cleaned)
    cleaned = _TRAILING_BREAK.sub(r"\1", _LEADING_BREAK.sub(r"\1", cleaned))
    cleaned = _without_metadata_block(_without_empty_blocks(cleaned))
    return _BLANK_RUN.sub("<br><br>", _without_empty_blocks(cleaned)).strip()


def _without_empty_blocks(cleaned: str) -> str:
    for _ in range(_MOST_ROUNDS):
        cleaned, how_many = _EMPTY_BLOCK.subn("", cleaned)
        if not how_many:
            break
    return cleaned


# Some employers start every ad with a JSON object their own website reads, such as
# <p>{"lang": "fi", "role": [...], "intro": "..."}</p>. People shouldn't see it. The
# paragraph can carry a lang attribute, and editors sometimes wrap the object in <strong>.
_FIRST_PARAGRAPH = re.compile(r"\A\s*<p(?:\s[^>]*)?>(.*?)</p>", re.DOTALL | re.IGNORECASE)
_TAG = re.compile(r"<[^<>]*+>")


def _without_metadata_block(cleaned: str) -> str:
    match = _FIRST_PARAGRAPH.match(cleaned)
    if match is None:
        return cleaned
    inner = html.unescape(_TAG.sub(" ", match.group(1))).strip()
    if not inner.startswith("{"):
        return cleaned
    try:
        data = json.loads(inner, strict=False)
    except ValueError:
        return cleaned
    if not isinstance(data, dict):
        return cleaned
    intro = data.get("intro")
    # The intro is the ad's opening line, so it stays, as plain text.
    replacement = ""
    if isinstance(intro, str) and intro.strip():
        replacement = f"<p>{html.escape(' '.join(intro.split()))}</p>"
    return replacement + cleaned[match.end() :]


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


# Longer than any word or address. Rules that look for names and numbers get slow on endless ones.
_LONGEST_WORD = 300


# The bold and italic letters that people put into posts on LinkedIn are signs for mathematics.
# Nothing finds a word in them.
_PLAIN_LETTERS = {
    code: unicodedata.normalize("NFKC", chr(code)) for code in range(0x1D400, 0x1D800)
}


def in_plain_letters(text: str) -> str:
    return text.translate(_PLAIN_LETTERS)


def even_out(text: str) -> str:
    """One space between words, one empty line between paragraphs, and no endless words."""
    lines: list[str] = []
    for line in in_plain_letters(text).splitlines():
        words = [word[:_LONGEST_WORD] for word in line.split()]
        if words or (lines and lines[-1]):
            lines.append(" ".join(words))
    return "\n".join(lines).strip()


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
    r"harjoittelija|harjoittelu|praktikant(?:in)?|praktik|praktikum|sommarjobb)\b"
)
_THESIS = re.compile(
    r"\b(thesis|diplomityo|opinnaytetyo|gradu|exjobb|examensarbete|masterarbeit|bachelorarbeit|"
    r"abschlussarbeit)\b"
)
_PART_TIME = re.compile(r"\b(part time|osa aikai\w+|deltid\w*|teilzeit\w*)\b")
_CONTRACT = re.compile(
    r"\b(contract|contractor|freelance|freelancer|fixed term|temporary|maaraaikai\w+|visstid\w*|"
    r"vikariat|tidsbegransad|befristet)\b"
)
_FULL_TIME = re.compile(
    r"\b(full time|permanent|vakitui\w+|vakinai\w+|kokoaikai\w+|kokopaivai\w+|toistaiseksi|"
    r"heltid\w*|tillsvidare\w*|fuldtid\w*|vollzeit\w*|unbefristet|festanstellung)\b"
)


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


# Short words that are common in one language and rare in the others. Swedish, Danish and
# Norwegian share many, so their lists lean on the words that tell them apart.
_LANGUAGE_WORDS = {
    "en": {"and", "the", "you", "we", "with", "for", "our", "will", "are", "your", "of", "to"},
    "fi": {"ja", "on", "etta", "olet", "meilla", "kanssa", "seka", "sinulla", "tyo", "myos", "tai"},
    "sv": {"och", "att", "ar", "dig", "inom", "ocksa", "kommer", "eller", "som", "med", "pa"},
    "da": {"og", "af", "ikke", "vores", "jer", "hvor", "hvad", "eller", "som", "med", "pa"},
    "no": {"og", "av", "ikke", "deg", "vart", "vare", "hvor", "hva", "eller", "som", "med", "pa"},
    "de": {"und", "die", "der", "wir", "mit", "fur", "sie", "das", "ist", "bei", "zu"},
}

# Codes some boards use that aren't ISO 639-1 language codes, mostly country codes.
_LANGUAGE_ALIASES = {"se": "sv", "dk": "da", "nb": "no", "nn": "no", "gr": "el", "cz": "cs"}


def normalize_language(code: str | None) -> str | None:
    """A two-letter language code from what a board sends: "sv-SE", "SE" and "sv" give "sv"."""
    if not code:
        return None
    primary = re.split(r"[-_]", code.strip().lower(), maxsplit=1)[0]
    primary = _LANGUAGE_ALIASES.get(primary, primary)
    return primary if re.fullmatch(r"[a-z]{2}", primary) else None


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
