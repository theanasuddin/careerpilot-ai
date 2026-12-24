"""The points of a job, degree or project, copied from the CV.

Models find the entries of a CV well, but they often group the lines wrongly: half a sentence
becomes a point of its own, two bullets become one, or the last line goes missing. The CV
settles most of that itself. A bullet starts a point, and a line that goes on where the one
above stopped belongs to it. The model decides the rest.
"""

import re

from careerpilot.documents.draft import DraftItem, LineRange, is_bullet, join_lines, plain
from careerpilot.profile.shapes import MAX_HIGHLIGHT
from careerpilot.reading.skills import skill_named
from careerpilot.sources.locations import place

# Lines in one point, at most.
LONGEST_POINT = 12
# Where an entry has its title, employer, place and dates: in its first few lines.
TITLE_LINES = 6
# A line filled to this part of the usual length was probably broken off to fit the page.
FULL = 0.85
NEARBY = 10

# The end of a line that can't be the end of a sentence.
_OPEN_END = re.compile(
    r"(?:[,:/&(+=\u2013\u2014-]|\b(?:a|an|the|of|for|and|or|in|on|to|with|by|from|as|at|into|via|"
    r"per|using|including|between|through|than|that|which|ja|tai|sekä|och|eller|med|för|av|på|"
    r"till|som|og|til|af|und|oder|mit|für|von|zu|im|der|die|das|den))$",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"[.!?\u2026][)\]\"'\u201d\u2019]*$")
_BETWEEN_SENTENCES = re.compile(r"(?<=[.!?])\s+")
# Headings that come after an entry, such as "Certifications & Awards" or "Kielitaito".
_HEADING_WORD = (
    r"(?:about(?: me)?|academic|achievements?|activities|additional|awards?|background|career|"
    r"certificat(?:es?|ions?)|competenc(?:es?|ies)|courses?|education|employment|experience|"
    r"expertise|history|hobbies|honou?rs|information|interests?|languages?|licen[cs]es|"
    r"objective|other|patents|positions?|professional|profile|projects?|publications?|"
    r"qualifications|references?|skills?|studies|summary|talks|technical|technologies|tools|"
    r"training|volunteer(?:ing)?|work|"
    r"harrastukset|julkaisut|kielet|kielitaito|koulutus|kurssit|luottamustehtävät|"
    r"luottamustoimet|muut?|osaaminen|palkinnot|profiili|projektit|sertifikaatit|suosittelijat|"
    r"taidot|tiivistelmä|työhistoria|työkokemus|vapaaehtoistyö|yhteenveto|"
    r"arbetslivserfarenhet|certifikat|erfarenhet|frivilligarbete|färdigheter|"
    r"förtroendeuppdrag|intressen|kompetenser|kurser|profil|projekt|publikationer|referenser|"
    r"sammanfattning|språk|språkkunskaper|utbildning|övrigt|"
    r"ausbildung|berufserfahrung|ehrenamt|interessen|kenntnisse|projekte|sprachen|"
    r"sprachkenntnisse|studium|veröffentlichungen|weiterbildung|zertifikate|zusammenfassung)"
)
# "Selected projects and key skills". Alone, these are the end of a sentence.
_HEADING_WORDS = rf"(?:(?:core|key|personal|relevant|selected)\s+)?{_HEADING_WORD}"
_NEXT_WORD = r"(?:\s*[,/&]\s*|\s+(?:(?:and|ja|och|und)\s+)?)"
HEADING = re.compile(
    rf"{_HEADING_WORDS}(?:{_NEXT_WORD}{_HEADING_WORDS}){{0,4}}:?",
    re.IGNORECASE,
)

_MONTH = (
    r"(?:jan(?:uary|uari|uar)?|feb(?:ruary|ruari|ruar)?|mar(?:ch|s|ts)?|märz|apr(?:il)?|may|maj|"
    r"mai|jun[ei]?|jul[yi]?|aug(?:usti?)?|sept?(?:ember)?|o[ck]t(?:ober)?|nov(?:ember)?|"
    r"de[csz](?:ember)?|(?:tammi|helmi|maalis|huhti|touko|kesä|heinä|elo|syys|loka|marras|joulu)"
    r"(?:kuu\w*)?|spring|summer|autumn|fall|winter)"
)
_DAY = (
    rf"(?:(?:{_MONTH}\.?\s+|(?:\d{{1,2}}[./]\s?){{1,2}})?(?:19|20)\d\d"
    r"(?:-(?:0[1-9]|1[0-2])(?!\d))?|\d{1,2}/\d\d(?!\d))"
)
NOW = r"(?:present|now|today|current|ongoing|nykyinen|nyt|jatkuu|nuvarande|pågående|heute)\b"
_UNIT = (
    r"(?:years?|yrs?|months?|mos?|vuo(?:tta|si)|kuukau(?:tta|si)|år|månad(?:er)?|jahre?|monate?)"
)
# "Mar 2022 - Present (2 years 10 months)", "03/2020 - 5/2021", "(2024)"
DATES = re.compile(
    rf"[(\[]?(?<![\w.]){_DAY}(?:\s*(?:[-\u2013\u2014]|to|until|till|bis)\s*(?:{_DAY}|{NOW})?)?"
    rf"(?:\s*[(\u00b7]\s*(?:\d+\s*{_UNIT}\b\s*){{1,2}})?[)\]]?",
    re.IGNORECASE,
)
_YEAR = re.compile(r"(?:19|20)\d\d|(?<=/)\d\d(?!\d)")

# Stands for a name, place or date that was taken out of a line.
_GONE = "\x00"
_AFTER_COLON = re.compile(rf"{_GONE}\s*:\s*\w")
_EDGES = " ,;:|/\u2013\u2014\u00b7\u2022-"
_LOOKALIKES = {
    **dict.fromkeys("'\u2018\u2019\u201a\u2032`", "['\u2018\u2019\u201a\u2032`]"),
    **dict.fromkeys('"\u201c\u201d\u201e\u00ab\u00bb', '["\u201c\u201d\u201e\u00ab\u00bb]'),
    **dict.fromkeys("-\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "[-\u2010-\u2015\u2212]"),
}


def copy_points(
    item: DraftItem,
    said: list[tuple[int, int]],
    lines: list[str],
    *,
    until: int,
    wrapped: bool,
) -> list[str]:
    """What the CV says about an entry, one text for each point, word for word.

    `said` holds the lines of each point according to the model. `until` is the last line
    before the next entry. `wrapped` is true for a PDF, where paragraphs are broken into lines.
    """
    if item.lines is None:
        return []
    entry = _Entry(item, item.lines, said, lines, until, wrapped)
    points: list[list[str]] = []
    above: int | None = None
    for number in range(item.lines.first, max(entry.last, until) + 1):
        if not lines[number - 1]:
            continue
        if above and len(points[-1]) < LONGEST_POINT and entry.goes_on(above, number):
            # Dates on the right can stand in the middle of a sentence that needs two lines.
            points[-1][-1] = points[-1][-1].rstrip(f"{_GONE} ")
            points[-1].append(entry.text(number))
        elif number > entry.last:
            break
        elif entry.starts(number, below_a_point=bool(points)):
            points.append([entry.text(number)])
        else:
            above = None
            continue
        above = number
    return [part for point in points for part in _parts(_tidy(join_lines(point)))]


class _Entry:
    """The lines of one entry, without its title and dates, and what the model said of them."""

    def __init__(
        self,
        item: DraftItem,
        spot: LineRange,
        said: list[tuple[int, int]],
        lines: list[str],
        until: int,
        wrapped: bool,
    ) -> None:
        self.item = item
        self.lines = lines
        self.last = spot.last
        if spot.last > spot.first and HEADING.fullmatch(lines[spot.last - 1]):
            self.last -= 1  # Some models count the next heading in.
        if not is_bullet(lines[spot.first - 1]):
            self.last = _end_of_list(lines, self.last, until)
        self.point_starts = {start for start, _ in said}
        self.point_of = {
            number: index
            for index, (start, end) in enumerate(said)
            for number in range(start, end + 1)
        }
        own = range(spot.first, self.last + 1)
        self.bullets = {number for number in own if is_bullet(lines[number - 1])}
        next_bullet = min((number for number in self.bullets if number > spot.first), default=None)
        self.head = min((next_bullet or self.last + 1) - 1, spot.first + TITLE_LINES - 1)
        rest, self.sure = _without_known(item, lines[spot.first - 1 : self.head])
        self.rest = dict(enumerate(rest, spot.first))
        # Whether this CV ends its points with a full stop.
        ends = [_SENTENCE_END.search(lines[end - 1]) is not None for _, end in said]
        self.full_stops = 2 * sum(ends) >= len(ends) > 0
        self.width = width_near(lines, spot.first, self.last) if wrapped else None

    def text(self, number: int) -> str:
        return self.rest.get(number, self.lines[number - 1])

    def starts(self, number: int, *, below_a_point: bool) -> bool:
        """Whether a line that doesn't go on from the one above is the start of a point."""
        text = self.text(number)
        named = _GONE in text
        if number in self.bullets or number in self.point_of:
            if not named:
                return True
        elif number <= self.head and not self.sure:
            return False
        elif not (named or below_a_point or not self.point_of):
            # Text above the first point that the model left out is probably a department or
            # an address.
            return False
        return _says_something(_without_dates_and_place(self.item, text), self.item)

    def goes_on(self, above: int, number: int) -> bool:
        """Whether a line belongs to the same point as the one above it."""
        line = self.lines[number - 1]
        if is_bullet(line) or self.text(number).startswith(_GONE):
            return False
        before = self.text(above).rstrip(f"{_GONE} ")
        if broken_off(before, line):
            return True
        if self.width is None or number - above > 1 or number > self.last:
            return False
        finished = _SENTENCE_END.search(before) is not None
        full = is_full(self.lines[above - 1], line, self.width)
        if finished and not full:
            return False
        listed = number in self.point_of
        if full and not finished and (self.bullets or self.full_stops or not listed):
            return True
        if number in self.point_starts:
            return False
        same = self.point_of.get(above, -1) == self.point_of.get(number)
        return same or (bool(self.bullets) and full)


def width_near(lines: list[str], first: int, last: int) -> int:
    """About how many characters fit on a line there. The two longest may be odd ones."""
    near = sorted(map(len, lines[max(0, first - 1 - NEARBY) : last + NEARBY]))
    return near[-min(3, len(near))]


def is_full(above: str, line: str, width: int) -> bool:
    """Whether the first word of a line had no room on the one above."""
    return len(above) + 1 + len(line.split()[0]) >= FULL * width


def broken_off(before: str, line: str) -> bool:
    """Whether a line stops in the middle of a sentence that the next one goes on with."""
    if _OPEN_END.search(before):
        return True
    open_bracket = before.rfind("(") > before.rfind(")")
    return (line[0].islower() or open_bracket) and not _SENTENCE_END.search(before)


def _end_of_list(lines: list[str], last: int, until: int) -> int:
    """The last bullet of the list right under an entry. Some models stop before it."""
    end, before = last, lines[last - 1]
    for number in range(last + 1, until + 1):
        line = lines[number - 1]
        if is_bullet(line):
            end = number
        elif line and not broken_off(before, line):
            break
        before = line or before
    return end


def _without_known(item: DraftItem, head: list[str]) -> tuple[list[str], bool]:
    """An entry's first lines without its title, employer, dates and place, and whether both
    names were there. If not, we can't tell what the rest is."""
    text = "\n".join(head)
    names = [item.title]
    if item.organization and plain(item.organization) not in plain(item.title):
        names.append(item.organization)
    sure = True
    for name in sorted(names, key=len, reverse=True):
        if match := _as_written(name).search(text):
            text = _take_out(text, match)
        else:
            sure = False
    if _GONE not in text:
        return head, sure
    lines: list[str] = []
    named = False
    for line in text.split("\n"):
        named = named or _GONE in line
        rest = _without_dates_and_place(item, line)
        if not named:
            lines.append(_GONE)  # Above the title there are only dates or a heading.
        elif _GONE in line or not _says_something(rest, item):
            lines.append(rest)
        else:
            lines.append(line)
    return lines, sure


def _without_dates_and_place(item: DraftItem, line: str) -> str:
    years = {date[:4] for date in (item.start_date, item.end_date) if date}
    years |= {year[2:] for year in years}
    for match in reversed(list(DATES.finditer(line))):
        if set(_YEAR.findall(match[0])) <= years:
            line = _take_out(line, match)
    if item.location:
        for match in _as_written(item.location).finditer(line):
            before, after = line[: match.start()].rstrip(), line[match.end() :].lstrip()
            # "Guided tours of Berlin for schools" keeps its Berlin.
            if before[-1:] in f"{_GONE}{_EDGES}(" and after[:1] in f"{_GONE}{_EDGES})":
                return _take_out(line, match)
    return line


def _as_written(name: str) -> re.Pattern[str]:
    """Finds a name with any capitals, spaces, quotes and dashes."""
    words = [
        "".join(_LOOKALIKES.get(char) or re.escape(char) for char in word) for word in name.split()
    ]
    return re.compile(rf"(?<!\w){r'\s+'.join(words)}(?!\w)", re.IGNORECASE)


def _take_out(text: str, match: re.Match[str]) -> str:
    """The text without the match, and a mark on each line it was on."""
    marks = "\n".join([_GONE] * (match[0].count("\n") + 1))
    return f"{text[: match.start()]}{marks}{text[match.end() :]}"


def _says_something(text: str, item: DraftItem) -> bool:
    """Whether the rest of a line is worth a point: "weekly maths help for pupils" is, but
    "Full-time" and "Berlin" aren't."""
    rest = _tidy(join_lines([text]))
    words = [word for word in rest.split() if any(map(str.isalnum, word))]
    if words and _AFTER_COLON.search(text):
        return True  # "Teacher, Code School: taught", with more on the next line
    if len(words) < (3 if item.kind in ("experience", "certificate") else 2):
        return False
    if len(words) <= 4 and place([rest]).countries:
        return False
    return re.search(r"[^\W\d_]{3}", rest) is not None


def _tidy(text: str) -> str:
    """Without the commas and brackets that stood around what was taken out."""
    if _GONE not in text:
        return text
    pieces: list[str] = []
    for piece in text.split(_GONE):
        piece = piece.strip(_EDGES)
        if ")" not in piece:
            piece = piece.removeprefix("(")
        elif "(" not in piece:
            piece = piece.removesuffix(")")
        # "(Go, Redis): a bot that..." and "(40 volunteers)"
        piece = re.sub(r"^\(([^()]+)\)(?=\s*(?:[:\u2013\u2014-]|$))", r"\1", piece).strip(_EDGES)
        if any(map(str.isalnum, piece)):
            pieces.append(piece)
    text = ", ".join(pieces)
    first = text.split(" ")[0]
    # What stood after a colon now stands alone. "dbt" and "pandas" stay as they are.
    return text[:1].upper() + text[1:] if first.islower() and not skill_named(first) else text


def _parts(text: str) -> list[str]:
    """A long paragraph as several points, cut between sentences."""
    if len(text) <= MAX_HIGHLIGHT:
        return [text] if text else []
    parts = [""]
    for sentence in _BETWEEN_SENTENCES.split(text):
        if parts[-1] and len(parts[-1]) + 1 + len(sentence) > MAX_HIGHLIGHT:
            parts.append("")
        parts[-1] = f"{parts[-1]} {sentence}".strip()
    return parts
