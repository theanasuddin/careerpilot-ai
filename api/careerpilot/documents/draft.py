"""The draft profile that comes out of a CV, for its owner to check.

Whoever read the CV, a model or our rules, the words in the draft come from the file: bullet
points are copied by line number, skills have to appear in the text, and any title or
employer that isn't there word for word is marked, so the review page can point at it.
"""

import re
import unicodedata

from pydantic import BaseModel

from careerpilot.documents.extract import BULLET, Link
from careerpilot.documents.redact import (
    HEADER_LINES,
    LINK,
    find_links,
    find_phone,
    is_contact_line,
)
from careerpilot.profile.shapes import (
    MAX_LANGUAGES,
    MAX_LINKS,
    MAX_SKILLS,
    ItemKind,
    LanguageLevel,
    tidy_skills,
)
from careerpilot.reading.language_names import LANGUAGE_NAMES, OTHER_NAMES, LanguageCode
from careerpilot.reading.skills import find_skills, skill_named
from careerpilot.sources.locations import country_name, place
from careerpilot.sources.text import guess_language


class LineRange(BaseModel):
    """Lines of the CV's text, counted from 1."""

    first: int
    last: int


class DraftItem(BaseModel):
    kind: ItemKind
    title: str
    organization: str | None = None
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool = False
    url: str | None = None
    highlights: list[str] = []
    # Where the entry stands in the CV.
    lines: LineRange | None = None
    # Fields whose text isn't word for word in the CV.
    unsure: list[str] = []


class DraftOwnSection(BaseModel):
    """Interests, references and the like. Rules find them, and no model gets to see them."""

    heading: str
    lines: list[str]
    # Where it stands in the CV.
    spot: LineRange


class DraftLanguage(BaseModel):
    code: LanguageCode
    # Null when the CV names the language but not how well the person speaks it.
    level: LanguageLevel | None = None


class Draft(BaseModel):
    full_name: str | None = None
    headline: str | None = None
    city: str | None = None
    country: str | None = None
    # Found by the rules. No model gets to see it.
    phone: str | None = None
    summary: str | None = None
    links: list[str] = []
    items: list[DraftItem] = []
    skills: list[str] = []
    languages: list[DraftLanguage] = []
    own_sections: list[DraftOwnSection] = []
    unsure: list[str] = []


# Copying from the text

_BULLET_MARK = re.compile(rf"^\s*(?:{BULLET}|[-\u2013\u2014*>]|o(?=\s))\s+")


def is_bullet(line: str) -> bool:
    return _BULLET_MARK.match(line) is not None


def join_lines(lines: list[str]) -> str:
    """The lines as one paragraph, without the bullet."""
    text = ""
    for line in lines:
        line = _BULLET_MARK.sub("", line).strip()
        if not line:
            continue
        if re.search(r"\w-$", text) and line[:1].islower():
            text += line
        else:
            text = f"{text} {line}" if text else line
    return text


def copy_lines(lines: list[str], first: int, last: int) -> str:
    """Lines first to last, counted from 1, as one paragraph."""
    return join_lines(lines[first - 1 : last])


def parse_range(value: str | None, count: int, longest: int) -> tuple[int, int] | None:
    """ "12-14" or "7", when the CV has the first line and there aren't too many of them."""
    match = re.fullmatch(r"\s*L?(\d+)\s*(?:[-\u2013:]\s*L?(\d+))?\s*", value or "")
    if match is None:
        return None
    first = int(match[1])
    last = int(match[2] or first)
    if not 1 <= first <= min(last, count) or last - first >= longest:
        return None
    return first, min(last, count)


def plain(text: str) -> str:
    """For comparing: one space between words, plain quotes and dashes, no capitals."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"[\u2018\u2019\u201a\u2032`]", "'", text)
    text = re.sub(r"[\u201c\u201d\u201e\u00ab\u00bb]", '"', text)
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
    return " ".join(text.split())


def appears_in(value: str, text: str) -> bool:
    """Whether the value stands in the text as whole words. Both must be `plain`."""
    return re.search(rf"(?<!\w){re.escape(value)}(?!\w)", text) is not None


# Links


def _tidy_link(url: str) -> str | None:
    url = url.strip().rstrip(".,;")
    if re.match(r"(?:mailto|tel|javascript|file|data):", url, re.IGNORECASE):
        return None
    if not re.match(r"https?://", url, re.IGNORECASE):
        url = f"https://{url}"
    if not re.fullmatch(r"https?://[^\s/.]+(?:\.[^\s/.]+)+(?:[/?#]\S*)?", url, re.IGNORECASE):
        return None
    return url.rstrip("/") if url.count("/") == 3 else url


def _same_link(url: str) -> str:
    return re.sub(r"^https?://(?:www\.)?|/$", "", url, flags=re.IGNORECASE).casefold()


def personal_links(lines: list[str], links: list[Link]) -> list[str]:
    """The person's own pages: links in the header or next to the contact details."""
    contact = plain(
        "\n".join(
            line
            for index, line in enumerate(lines)
            if index < HEADER_LINES or is_contact_line(line)
        )
    )
    found = [link.url for link in links if link.text and plain(link.text) in contact]
    found += [address for _, address in find_links(lines)]
    result: dict[str, str] = {}
    for address in found:
        if (url := _tidy_link(address)) and len(url) <= 500:
            result.setdefault(_same_link(url), url)
    return list(result.values())[:MAX_LINKS]


def link_items(items: list[DraftItem], lines: list[str], links: list[Link]) -> None:
    """Give each project, paper or certificate the link on its title or in its lines."""
    for item in items:
        if item.kind in ("experience", "education"):
            continue
        title = plain(item.title)
        for link in links:
            words = plain(link.text)
            if len(words) >= 4 and (words in title or title in words):
                item.url = _tidy_link(link.url)
                break
        else:
            own = lines[item.lines.first - 1 : item.lines.last] if item.lines else []
            written = LINK.search("\n".join(own))
            item.url = _tidy_link(written.group()) if written else None


# Languages

_LEVELS: list[tuple[LanguageLevel, str]] = [
    ("native", r"native|mother tongue|bilingual|first language|äidinkiel\w*|modersmål|"
     r"muttersprach\w*"),
    ("c1", r"full professional|fluent\w*|excellent|advanced|proficient|near[- ]native|"
     r"erinomai\w+|sujuva\w*|flytande|flydende|fließend|verhandlungssicher\w*"),
    ("b2", r"professional working|professional|upper[- ]intermediate|very good|good|hyvä\w*|"
     r"god|gut\w*"),
    ("b1", r"limited working|intermediate|conversational|working knowledge|tyydyttävä\w*|"
     r"kohtalai\w+|grundkenntnisse in wort"),
    ("a2", r"elementary|basics?|perus\w+|alkeet|välttävä\w*|grundläggande|grundkenntnisse"),
    ("a1", r"beginner|novice|starter|learning|alkeis\w*|anfänger"),
]  # fmt: skip
_LEVEL_WORDS = re.compile(
    r"(?<!\w)(?:(?P<cefr>[abc][12])(?:\.[12])?|"
    + "|".join(f"(?P<{level}>{words})" for level, words in _LEVELS)
    + r")(?!\w)"
)
_CODES: dict[str, LanguageCode] = {
    **{name.casefold(): code for code, name in LANGUAGE_NAMES.items()},
    **OTHER_NAMES,
}
_LANGUAGE = re.compile(
    r"(?<!\w)(?:" + "|".join(sorted(map(re.escape, _CODES), key=len, reverse=True)) + r")(?!\w)"
)


def read_spoken_languages(lines: list[str]) -> list[DraftLanguage]:
    """Languages with the level written next to them: "Finnish (B1)", "English: fluent".

    A language without a level isn't enough. "German market" is no language skill.
    """
    result: dict[LanguageCode, LanguageLevel] = {}
    for index, line in enumerate(lines):
        text = plain(line)
        names = list(_LANGUAGE.finditer(text))
        for position, name in enumerate(names):
            end = names[position + 1].start() if position + 1 < len(names) else len(text)
            after = text[name.end() : min(end, name.end() + 40)]
            level = _LEVEL_WORDS.search(after)
            if level is None and position == 0:
                # "Fluent Finnish"
                level = _LEVEL_WORDS.search(text[max(0, name.start() - 20) : name.start()])
            if level is None and text == name.group() and index + 1 < len(lines):
                # The level alone on the next line, as in two-column layouts.
                following = plain(lines[index + 1])
                level = _LEVEL_WORDS.search(following) if len(following) <= 40 else None
            if level is not None:
                result.setdefault(_CODES[name.group()], _level_of(level))
    return [DraftLanguage(code=code, level=level) for code, level in result.items()]


def _level_of(match: re.Match[str]) -> LanguageLevel:
    if cefr := match["cefr"]:
        return cefr  # type: ignore[return-value]
    return next(level for level, _ in _LEVELS if match[level])


# Skills


def collect_skills(named: list[str], lines: list[str], language: str | None) -> list[str]:
    """What the reader named, if the CV has it, and then every skill we know in the text."""
    text = plain(" ".join(lines))
    names = [part for name in named for part in _split_group(name)]
    listed = [name for name in names if len(name) <= 60 and appears_in(plain(name), text)]
    listed += [found.skill.name for found in find_skills("\n".join(lines), language)]
    return [name for _, name in tidy_skills(listed)][:MAX_SKILLS]


def _split_group(name: str) -> list[str]:
    """ "AWS (Lambda, DynamoDB)" names three skills, "Python (advanced)" one."""
    match = re.fullmatch(r"([^()]+?)\s*\(([^()]+)\)", name.strip())
    if match is None:
        return [name]
    inside = [part.strip() for part in re.split(r"[,;]|\sand\s", match[2])]
    return [match[1], *(part for part in inside if skill_named(part) or _is_name(part))]


def _is_name(text: str) -> bool:
    return text[:1].isupper() and not _LEVEL_WORDS.search(plain(text))


_HEADINGS = {
    "fi": {"työkokemus", "koulutus", "kielitaito", "taidot", "osaaminen", "työhistoria"},
    "sv": {"arbetslivserfarenhet", "erfarenhet", "utbildning", "kompetenser", "språk"},
    "de": {"berufserfahrung", "ausbildung", "kenntnisse", "sprachen", "sprachkenntnisse"},
}


def cv_language(text: str) -> str | None:
    """A CV has few full sentences, so its headings help to tell the language."""
    lines = {plain(line).strip(" :") for line in text.split("\n")}
    for language, headings in _HEADINGS.items():
        if len(headings & lines) >= 2:
            return language
    return guess_language(text)


# Without a model

NAME = re.compile(r"[^\W\d_][\w'.\u2019-]*(?:\s+[^\W\d_][\w'.\u2019-]*){1,4}")


def draft_from_rules(lines: list[str], links: list[Link], language: str | None) -> Draft:
    """What we can read safely without a model: name, place, links, skills and languages."""
    draft = Draft(phone=find_phone(lines), links=personal_links(lines, links))
    first = next((line for line in lines[:HEADER_LINES] if line), "")
    if NAME.fullmatch(first) and not find_skills(first):
        draft.full_name = first
    for line in lines[:HEADER_LINES]:
        spot = place([part.strip() for part in re.split(r"[|\u00b7\u2022]|\s{3,}", line)], [])
        if spot.cities:
            draft.city = spot.cities[0]
            draft.country = country_name(spot.countries[0]) if spot.countries else None
            break
    draft.skills = collect_skills([], lines, language)
    draft.languages = read_spoken_languages(lines)[:MAX_LANGUAGES]
    return draft
