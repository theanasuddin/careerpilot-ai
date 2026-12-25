"""The title, the employer and the place in the text of an ad.

Above the ad itself, a page has a few short lines: the title, the employer, a town, how old the
ad is, buttons. Some pages write "Location: Tampere". When someone copies only the ad, its own
sentences have to do: "We're looking for a backend developer to join Kaarnavene in Tampere".
"""

import re
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, field

from landswell.ads.employer import (
    LEGAL_FORM,
    clean_name,
    employer_in,
    has_a_site_in,
    key_of,
)
from landswell.ads.labels import is_a_term, is_button, label_kind
from landswell.ads.someone import names_someone
from landswell.reading.blocks import classify_heading
from landswell.reading.roles import roles_in
from landswell.sources.locations import EUROPE, OUTSIDE_EUROPE, country_name, place
from landswell.sources.text import employment_type_from, fold, work_mode_from

# The lines above an ad, at most.
TOP = 25
LONGEST_TITLE = 140


@dataclass
class Facts:
    title: str | None = None
    company: str | None = None
    location: str | None = None
    # What else the page says in so many words, by the kind of fact.
    said: dict[str, str] = field(default_factory=dict)


_LABELLED = re.compile(r"^\W*([^\W\d][\w /-]{2,34}?)\s*(?::|\u2013|\s-\s|\|)\s*(\S.*)$")
_ENDS = re.compile(
    r"(?<![\s\u2013\u2014|(,-])[\s\u2013\u2014|(,-]*+(?:f/m/[dx]|m/f/[dx]|m/w/d|w/m/d|all genders?|"
    r"h/f|f/h|m/v|d/f/m|x/f/m)\)?\s*+$",
    re.IGNORECASE,
)
_LIKE_A_HEADING = re.compile(
    r"\W*+(?:what|who|how|why|where|about|your|our|you|we|the|must|nice|requirements?|"
    r"responsibilit\w+|qualifications?|skills|experience|as|role|key|main|mitä|mikä|miksi|kuka|"
    r"sinä|me|tehtäv\w+|vad|varför|vi|om|was|warum|wir|dein|über)\b",
    re.IGNORECASE,
)
_BREAKS = re.compile(r"(?<!\s)\s++[|\u00b7\u2022\u2013\u2014-]\s++")
_A = r"(?:an?|our (?:new|next|first)|the next|one|two|three|several|multiple|new|additional)"
_ADJECTIVES = (
    r"(?:(?:highly |very |truly )?(?:experienced|talented|passionate|motivated|skilled|driven|"
    r"curious|ambitious|enthusiastic|dedicated|creative|proactive|hands-on|pragmatic|seasoned|"
    r"strong|great|new|dynamic|versatile|detail-oriented|product-oriented|customer-oriented|"
    r"self-driven|brilliant|exceptional|outstanding|awesome|energetic|innovative|full[- ]time|"
    r"part[- ]time|permanent|fixed-term|"
    r"results-driven|technical-minded|business-minded|finnish-speaking|english-speaking),? "
    r"(?:and |but )?)*"
)
# What stands between two facts on one line: "Tampere, Finland \u00b7 Hybrid \u00b7 Full-time"
_BETWEEN = re.compile(r"(?<!\s)\s++[\u00b7\u2022]\s++")
# "We're looking for an experienced backend developer to join us"
_LOOKING_FOR = re.compile(
    r"\b(?:looking for|searching for|seeking|hiring|recruiting|in need of|"
    r"looking to (?:hire|recruit|add))"
    rf" {_A} {_ADJECTIVES}(?P<title>[^.,;:!?\n()]{{4,90}}?)"
    r"(?= (?:to|who|for|with|that|in|at|on|joining|based|and join|as|willing|whose|within|"
    r"responsible|from|working|eager|ready|like|where|into|, )\b|[.,;:!?\n(]|$)"
)
_AS_A = re.compile(
    rf"(?:^|[.!?\n] ?)(?:As|In the role of|In your role as|In this role as) {_A} "
    rf"{_ADJECTIVES}(?P<title>[^.,;:!?\n()]{{4,80}}?)"
    r"(?= (?:at|in|for|on|with|you)\b|,)",
    re.MULTILINE,
)
_IN_OTHER_LANGUAGES = re.compile(
    r"\b(?:[Vv]i söker(?: nu)?(?: en| ett| dig som är)?|[Ss]om|[Vv]i leter etter en|[Vv]i søger en|"
    r"[Ww]ir suchen(?: eine?n?)?(?: \w+e[nr]?)?|[Aa]ls)\s(?P<title>[A-ZÄÖÅ][^.,;:!?\n()]{3,70}?)"
    r"(?= (?:till|som|med|i|på|för|til|der|mit|im|in|bei|für|zur|zum|hos|du|vil|kommer|får|blir|"
    r"arbetar|jobbar|erwarten|bist)\b|"
    r"[.,;:!?\n(]|$)"
)


def facts_in(text: str, *, hints: Collection[str] = ()) -> Facts:
    """`hints` are names that the employer may have, such as the one of the site."""
    lines = [" ".join(line.split()).lstrip("-\u2022* ") for line in text.split("\n")]
    lines = [line for line in lines if line]
    said = labelled(lines)
    top = list(_top(lines))
    for kind, words in _terms([*top, said.get("location", "")]):
        said.setdefault(kind, words)
    company = _company(said, top, text, hints)
    title = _title(said, top, company, text)
    return Facts(title, company, _location(said, top, title, text), said)


def labelled(lines: Sequence[str]) -> dict[str, str]:
    """What stands behind a label, by the kind of fact. The first one of each kind counts."""
    found: dict[str, str] = {}
    for index, line in enumerate(lines):
        kind, value = None, ""
        if match := _LABELLED.match(line):
            kind, value = label_kind(match[1]), match[2].strip()
        elif index + 1 < len(lines) and len(line) <= 36:
            kind = label_kind(line)
            value = lines[index + 1]
            if label_kind(value) or is_button(value):
                continue
        if kind and value and len(value) <= 160:
            found.setdefault(kind, value)
    return found


def _top(lines: Sequence[str]) -> Iterator[str]:
    """The short lines before the ad itself begins, without buttons and counters. "Helsinki ·
    2 weeks ago" is two of them."""
    for line in lines[:TOP]:
        if len(line) > 160 or (len(line) > 90 and line.endswith((".", "!", "?"))):
            return
        if _LABELLED.match(line) and len(line.split(":")[0].split()) <= 3 and ":" in line:
            continue  # "Department: Engineering"
        yield from (part for part in _BETWEEN.split(line) if not is_button(part))


def _terms(top: Iterable[str]) -> Iterator[tuple[str, str]]:
    """ "Hybrid" and "Full-time" on lines of their own, or behind the place: "Tampere (Hybrid)"."""
    for line in top:
        for part in re.split(r"[|/,;()\u00b7\u2022]", line):
            if is_a_term(part):
                if work_mode_from(part):
                    yield "work_mode", part.strip()
                if employment_type_from(part):
                    yield "employment_type", part.strip()


# The title


def _title(said: dict[str, str], top: Sequence[str], company: str | None, text: str) -> str | None:
    if (stated := said.get("title")) and len(stated) <= LONGEST_TITLE:
        return clean_title(stated, company)
    others = [line for line in top if not (company and _same(line, company))]
    others = [line for line in others if roles_in(line) or not _place_in_line(line)]
    # With the employer or the place on a line of their own, one of the others is the title,
    # even if it's a kind of work that we don't know.
    has_header = len(others) < len(top)
    likely = next((line for line in others if could_be_title(line)), None)
    if has_header and others and likely not in others[:3]:
        first = next((line for line in others[:3] if _reads_like_a_title(line)), None)
        likely = first or likely
    if likely:
        return clean_title(likely, company)
    for pattern in (_LOOKING_FOR, _AS_A, _IN_OTHER_LANGUAGES):
        for found in pattern.finditer(text):
            title = clean_title(found["title"])
            if title and len(title.split()) <= 9 and (names_someone(title) or roles_in(title)):
                return title[0].upper() + title[1:]
    return None


def could_be_title(line: str) -> bool:
    if not 4 <= len(line) <= LONGEST_TITLE or line.endswith((".", "!", "?", ":", ",", ";")):
        return False
    if is_button(line) or "@" in line or "://" in line or len(line.split()) > 16:
        return False
    if _LIKE_A_HEADING.match(line) and classify_heading(line) is not None:
        return False
    return names_someone(line) or bool(roles_in(line))


def _reads_like_a_title(line: str) -> bool:
    words = line.split()
    return (
        1 < len(words) <= 12
        and len(line) <= 90
        and not line.endswith((".", "!", "?", ":", ",", ";"))
        and classify_heading(line) is None
        and not re.search(r"\d(?:st|nd|rd)\b|@|://", line)
    )


def clean_title(said: str, company: str | None = None) -> str | None:
    """Without "(m/w/d)" and what a site adds to a title: "Developer - Kaarnavene",
    "Developer at Kaarnavene, Tampere"."""
    title = _ENDS.sub("", " ".join(said.split())).strip(" -\u2013\u2014|,:")
    if company:
        name = re.escape(company)
        after = re.compile(
            rf"\s*(?:[-\u2013\u2014|,@:]|\b(?:at|hos|bei|for)\b)\s*{name}(?:,? {LEGAL_FORM}\b)?"
            r"(?:\s*[-\u2013\u2014|,(]\s*(?P<rest>[^|]+?)\)?)?$",
            re.IGNORECASE,
        )
        found = after.search(title)
        if found and (not found["rest"] or _place_in_line(found["rest"])):
            title = title[: found.start()] if found.start() >= 4 else title
        shorter = title
        shorter = re.sub(rf"^{name}\s*[-\u2013\u2014|:]\s*", "", shorter, flags=re.IGNORECASE)
        title = shorter if len(shorter) >= 4 else title
    return title[:200] or None


# The employer


def _company(
    said: dict[str, str], top: Sequence[str], text: str, hints: Collection[str]
) -> str | None:
    if (stated := said.get("company")) and (name := clean_name(stated)):
        return name
    from_text = employer_in(text, hints=hints)
    candidates = [name for line in top for name in _names_in_line(line)]
    letters = f" {fold(text)} "
    for name in candidates:
        if from_text and _same(name, from_text):
            return name if len(name) <= len(from_text) + 12 else from_text
    if from_text:
        return from_text
    title = fold(_title(said, top, None, text) or "")
    for name in candidates:
        if re.search(rf"\s{LEGAL_FORM}$", name):
            return name
        key = key_of(name)
        # Once above the ad, and once more in it or in an address. Departments and titles come up
        # again as well.
        if (
            len(key) > 2
            and (letters.count(f" {key} ") >= 2 or has_a_site_in(text, name))
            and f" {key} " not in f" {title} "
            and not names_someone(name)
            and not all(word in _DEPARTMENTS for word in key.split())
        ):
            return name
    return None


# What departments are called.
_DEPARTMENTS = set(
    """
    accounting accounts account acquisition administration alliances analytics and architecture
    automation backend brand business capacity central chain change client clinical cloud
    commercial communications community connectivity consulting consumer content control core
    corporate country creative customer data delivery deployment design development devices devops
    digital electronics embedded enablement engagement engineering enterprise events excellence
    experience facilities field finance financial frontend fulfillment functions general global
    group growth hardware human industrial information infrastructure innovation insights
    integration internal it key legal local logistics machine management manufacturing market
    marketing mechanical mobile networking north observability onboarding operations order
    organization other partnering partners partnerships payments people platform procurement
    product production products professional project projects public quality release reliability
    renewals research resources retail revenue risk safety sales science sector security service
    services site software solutions south strategic strategy success supply support system
    systems talent tax team technical technology testing training trust web workplace ai ml hr qa
    r&d
    asiakaspalvelu hallinto henkilöstö kehitys markkinointi myynti rahoitus tietohallinto tuotanto
    försäljning utveckling ekonomi marknad produktion
    """.split()  # noqa: SIM905
)


def _names_in_line(line: str) -> Iterator[str]:
    """Names in one of the lines above an ad: "Kaarnavene", "Kaarnavene | Tampere",
    "Backend Developer at Kaarnavene"."""
    if len(line) > 120:
        return
    # "Kaarnavene Labs, Tampere"
    head, _, rest = line.partition(",")
    if rest and _place_in_line(rest) and not _place_in_line(head):
        line = head
    if match := re.search(rf"\s(?:at|@|hos|bei)\s([^,|(]+(?:,? {LEGAL_FORM}\b)?)", line):
        yield from filter(None, [clean_name(_BREAKS.split(match[1])[0])])
    parts = _BREAKS.split(line)
    for part in parts:
        part = part.strip(" ,")
        if not 2 <= len(part) <= 60 or is_button(part) or re.search(r"[.!?:;]$", part):
            continue
        # "Relations Associations - Stage" is a title with a kind of work behind it.
        if len(part.split()) <= 6 and (len(parts) == 1 or roles_in(line)):
            yield from filter(None, [clean_name(part)])


def _same(one: str, other: str) -> bool:
    a, b = key_of(one), key_of(other)
    return a == b or a.startswith(f"{b} ") or b.startswith(f"{a} ")


# The place

_CITY = r"[A-ZÄÖÅÜÉØÆ][\w-]+(?:[ ](?:[A-ZÄÖÅÜÉØÆ][\w-]+))?"
_BASED_IN = re.compile(
    r"\b(?:(?:based|located|situated|placed) (?:in|at)|"
    r"(?:position|role|job|office|place) (?:is )?in|"
    r"(?:work|working) (?:from|at|in) (?:our|the)|(?:from|at|in) (?:our|the)|"
    r"(?:on-?site|hybrid|hybridly|onsite|office) in|join (?:us|our team|the team) in|"
    r"placerad i|kontor i|på vårt kontor i|baserad i|vårt|standort|in unserem Büro in|kontor i)\s+"
    rf"(?P<place>{_CITY}(?:(?:, | or | and |/){_CITY}){{0,3}})"
)


def _location(said: dict[str, str], top: Sequence[str], title: str | None, text: str) -> str | None:
    if stated := _only_the_place(said.get("location", "")):
        found = place([re.sub(r"\bglobally\b", "global", stated, flags=re.IGNORECASE)])
        if found.regions == {"global"} and not found.countries:
            return "Worldwide"
        words = [word for word in re.findall(r"[^\W\d_]+", stated) if word not in _SMALL]
        if len(stated) <= 60 and sum(word.islower() for word in words) <= 1:
            return stated.strip(" .,")
        # "This role can be home-based in EMEA, or office-based in our London office"
        if found.cities:
            return ", ".join([*found.cities[:3], *_only_country(found.countries)])
        if found.regions:
            return "Europe"
    for line in top:
        # "Tampere, Finland | Hybrid", "Developer - Tampere", "Developer at Kaarnavene, Tampere"
        around = title and line.startswith(title) and line != title
        for part in re.split(r"(?<!\s)\s++\|\s++", line.removeprefix(title or "")):
            part = re.split(r"\s[-\u2013\u2014]\s", part)[-1] if around else part
            if roles_in(part):
                # "Customer Success, Tampere", but not another job, such as "Developer, Oulu"
                part = "" if names_someone(part) else part.partition(",")[2]
            if part and (named := _place_in_line(part)):
                return named
        if around and (named := _place_in_line(line.rpartition(",")[2])):
            return named
    if (
        title
        and (hint := re.search(r"(?:[(,|]|\s[-\u2013\u2014]|\bin)\s*([^(),|]+)\)?$", title))
        and (named := _place_in_line(hint[1]))
    ):
        return named
    if by_ending := _finnish_town(text):
        return by_ending
    for found in _BASED_IN.finditer(text):
        where = place([found["place"]])
        if where.cities:
            return ", ".join([*where.cities[:3], *_only_country(where.countries)])
    return None


def _only_the_place(said: str) -> str:
    """ "Tampere, Finland (Hybrid)" and "Tampere, Finland \u00b7 Hybrid \u00b7 Full-time" without
    how and how long someone works."""
    parts = _BETWEEN.split(_WITH_A_MODE.sub("", said))
    return " \u00b7 ".join(
        part for part in parts if not is_a_term(part) and not is_button(part)
    ).strip()


def _only_country(codes: Sequence[str]) -> list[str]:
    return [country_name(codes[0])] if len(codes) == 1 else []


_SMALL = {"or", "and", "in", "tai", "ja", "och", "eller", "und", "oder", "remote", "the", "of"}


_WITH_A_MODE = re.compile(
    r"\((?:[^()]*(?:remote|hybrid|on-?site|etätyö|hybridi)[^()]*)\)", re.IGNORECASE
)


def _place_in_line(line: str) -> str | None:
    """ "Helsinki, Uusimaa, Finland (Hybrid)" is a place, and "Nordics' largest bank" isn't."""
    line = _WITH_A_MODE.sub("", line).strip(" ,-\u2013")
    if not 3 <= len(line) <= 80 or line.endswith((".", "!", "?", ":")):
        return None
    if any(word.islower() and word not in _SMALL for word in re.findall(r"[^\W\d_]+", line)):
        return None  # a sentence
    # "Kaarnavene Labs, Tampere" and "Keilaranta 5, Espoo"
    head, _, rest = line.partition(",")
    where = place([head])
    if not (where.countries or where.regions) and (named := _place_in_line(rest)):
        return named
    found = place([line])
    if not found.countries and not found.regions:
        return None
    names = [fold(name) for code in found.countries for name in (EUROPE | OUTSIDE_EUROPE)[code]]
    known = sum(len(fold(city)) for city in found.cities) + sum(
        len(name) for name in names if f" {name} " in f" {fold(line)} "
    )
    # Most of the line has to be the place. "Uusimaa" and other regions are fine beside a town.
    enough = known >= len(fold(line)) * 0.45 or (bool(found.cities) and "," in line)
    return line if enough else None


# How Finnish says "in" a town.
_IN_TOWN = {
    "helsingissä": "Helsinki", "espoossa": "Espoo", "vantaalla": "Vantaa",
    "tampereella": "Tampere", "turussa": "Turku", "oulussa": "Oulu",
    "jyväskylässä": "Jyväskylä", "kuopiossa": "Kuopio", "lahdessa": "Lahti",
    "joensuussa": "Joensuu", "seinäjoella": "Seinäjoki", "vaasassa": "Vaasa", "porissa": "Pori",
    "lappeenrannassa": "Lappeenranta", "hämeenlinnassa": "Hämeenlinna",
    "kouvolassa": "Kouvola", "kotkassa": "Kotka", "rovaniemellä": "Rovaniemi",
    "mikkelissä": "Mikkeli", "kajaanissa": "Kajaani", "hyvinkäällä": "Hyvinkää",
    "järvenpäässä": "Järvenpää", "keravalla": "Kerava", "porvoossa": "Porvoo",
    "raumalla": "Rauma", "kokkolassa": "Kokkola",
}  # fmt: skip
_TOWNS = re.compile(rf"\b({'|'.join(_IN_TOWN)})\b", re.IGNORECASE)


def _finnish_town(text: str) -> str | None:
    """The towns the ad says it's in, when there are few enough to be the job's own."""
    towns = list(dict.fromkeys(_IN_TOWN[found[1].lower()] for found in _TOWNS.finditer(text)))
    return ", ".join([*towns, "Finland"]) if 1 <= len(towns) <= 3 else None
