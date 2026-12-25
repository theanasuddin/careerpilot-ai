"""Taking contact details out of a CV before a model sees it, and finding its links.

The number of lines never changes, because a model's answer refers to lines by number.
"""

import re

_EMAIL = re.compile(r"(?<![\w.+'-])[\w.+'-]++@[\w-]++(?:\.[\w-]++)++")
_PHONE = re.compile(
    r"(?<![\w.,/])(?:"
    r"(?:\+|00)\d{1,3}[ ().-]{0,3}(?:\d[ ().-]{0,2}){6,12}\d|"  # +358 44 123 4567
    r"(?!0\d[ -](?:19|20)\d\d)\(?0\d{1,3}\)?[ -]\d{2,4}(?:[ -]?\d{2,4}){1,3}|"  # 044 123 4567
    r"0\d{8,10}"
    r")(?!\w)"
)
# "Phone: 358 40 1234567", whatever the number looks like.
_LABELLED_PHONE = re.compile(
    r"\b((?:tele)?phone|mobile|mob|tel|gsm|puh(?:elin)?|telefon)(\.?\s?:?\s?)[\d ()+-]{7,}\d",
    re.IGNORECASE,
)
_MONTH = r"[^\W\d_]{3,12}"
_DATE = (
    r"(?:\d{1,2}\s?[./-]\s?\d{1,2}\s?[./-]\s?\d{2,4}|\d{4}-\d{2}-\d{2}|"
    rf"\d{{1,2}}\.?(?:st|nd|rd|th)?\s{_MONTH},?\s\d{{4}}|{_MONTH}\s\d{{1,2}},?\s\d{{4}}|\d{{4}})"
)
_BIRTH_DATE = re.compile(
    r"(?:\b(?:born|date of birth|birth ?date|birthday|d\.?o\.?b\.?|syntynyt|syntymäaika|synt\.|"
    r"född|födelsedatum|født|fødselsdato|geboren|geburtsdatum)|(?<![\w.])s\.)"
    rf"\s*:?\s*(?:(?:on|am|den|in)\s)?{_DATE}",
    re.IGNORECASE,
)
# Finnish personal identity code, which some older CVs still carry.
_IDENTITY_CODE = re.compile(r"\b\d{6}[-+A-FU-Y]\d{3}[0-9A-Y]\b")

# Sites where people keep a page about themselves or their work.
_PROFILE_HOSTS = (
    r"linkedin\.com|github\.com|gitlab\.com|bitbucket\.org|kaggle\.com|huggingface\.co|"
    r"medium\.com|dev\.to|stackoverflow\.com|orcid\.org|scholar\.google\.\w+|researchgate\.net|"
    r"behance\.net|dribbble\.com|x\.com|twitter\.com|xing\.com|leetcode\.com|notion\.site"
)
_END = r"[^\s|,;()<>\[\]\"]"
LINK = re.compile(
    rf"(?:https?://|www\.){_END}+|(?<![\w@.])(?:[\w-]{{1,60}}\.)?(?:{_PROFILE_HOSTS})/{_END}+",
    re.IGNORECASE,
)
_BARE_DOMAIN = re.compile(
    r"(?<![\w@./-])(?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|fi|se|no|dk|ee|de|nl|eu|me|app|ai|co|"
    rf"info|tech|page|site|online|xyz|pro|blog|cv)(?:/{_END}*)?(?![\w@])",
    re.IGNORECASE,
)
HEADER_LINES = 8


def is_contact_line(line: str) -> bool:
    return bool(_EMAIL.search(line) or _PHONE.search(line) or LINK.search(line))


def find_links(lines: list[str]) -> list[tuple[int, str]]:
    """Web addresses written in the text, with the index of their line."""
    found: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        for match in _link_matches(index, line):
            found.append((index, match.group().rstrip(".:")))
    return found


def find_phone(lines: list[str]) -> str | None:
    """The person's own number. Without one at the top, a number is only theirs when it's the
    only one: some CVs end with the numbers of people to ask."""
    found: dict[str, tuple[int, str]] = {}
    for index, line in enumerate(lines):
        for match in _PHONE.finditer(line):
            found.setdefault(re.sub(r"\D", "", match.group()), (index, match.group().strip()))
        for match in _LABELLED_PHONE.finditer(line):
            number = match.group()[len(match[1]) + len(match[2]) :].strip()
            found.setdefault(re.sub(r"\D", "", number), (index, number))
    first, number = min(found.values(), default=(0, None))
    return number if first < HEADER_LINES or len(found) == 1 else None


def _link_matches(index: int, line: str) -> list[re.Match[str]]:
    matches = list(LINK.finditer(line))
    # "Booking.com" in the middle of a CV is an employer. Next to an email or alone in the
    # header, "someone.dev" is a home page.
    if index < HEADER_LINES:
        bare = [
            match
            for match in _BARE_DOMAIN.finditer(_EMAIL.sub(lambda m: " " * len(m.group()), line))
            if not any(other.start() <= match.start() < other.end() for other in matches)
        ]
        if is_contact_line(line) or (len(bare) == 1 and bare[0].group() == line.strip()):
            matches.extend(bare)
    return sorted(matches, key=lambda match: match.start())


def redact(lines: list[str]) -> list[str]:
    """The same lines without emails, phone numbers, links, birth dates and identity codes."""
    result: list[str] = []
    for index, line in enumerate(lines):
        for match in reversed(_link_matches(index, line)):
            line = f"{line[: match.start()]}[link]{line[match.end() :]}"
        line = _EMAIL.sub("[email]", line)
        line = _IDENTITY_CODE.sub("[identity code]", line)
        line = _PHONE.sub("[phone]", _LABELLED_PHONE.sub(r"\1\2[phone]", line))
        result.append(line)
    # The label and the date can be on two lines.
    joined = _BIRTH_DATE.sub(
        lambda match: "[birth date]" + "\n" * match.group().count("\n"), "\n".join(result)
    )
    return joined.split("\n") if lines else []
