"""What a document is, what it's about and who it's from, told by its own words and its file's name.

When we can't make out the words of a scan, only its name can tell. The person sees what came out
and puts it right, and what they say always counts.
"""

import re
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from landswell.ads.employer import LEGAL_FORM
from landswell.attachments.dates import dates_in, written_on
from landswell.attachments.kinds import KINDS, AttachmentKind
from landswell.attachments.words import (
    CV_HEADINGS,
    EITHER,
    FILE_NAMES,
    MISPLACED,
    NAMES,
    PHRASES,
    PROVIDERS,
    WRITTEN_IN,
    Misplaced,
)
from landswell.cv.wording import PaperLanguage, language_of
from landswell.db.models import ProfileItem
from landswell.letters.text import names_of
from landswell.reading.language_names import LANGUAGE_NAMES, LanguageCode
from landswell.sources.text import fold

# Where the name of a document stands: in the first lines, and none of them long.
_TOP, _LONGEST_NAME = 16, 90
# What each sign is worth. A name at the top nearly settles it.
_AT_THE_TOP, _IN_THE_FILE, _BELOW, _PHRASE, _MOST_PHRASES = 6.0, 5.0, 1.0, 1.2, 5
_HINTED_AT = 3.0
# Enough to be sure, and how far ahead of the second.
_SURE, _AHEAD = 5.0, 1.5
_LONGEST = 200


@dataclass(frozen=True)
class Recognised:
    kind: AttachmentKind
    title: str | None = None
    issuer: str | None = None
    # "2024", "2024-06" or "2024-06-14"
    issued_on: str | None = None
    language: PaperLanguage | None = None
    # Whether its own words settle what it is.
    sure: bool = False


def recognise(
    text: str, file_name: str, items: Sequence[ProfileItem], today: date, person: str = ""
) -> Recognised:
    """`text` is empty when there are no words in it, or none that we can make out."""
    lines = [_calm(line.strip()) for line in text.split("\n") if line.strip()]
    kind, sure = _kind(lines, file_name)
    if not sure and _is_own_work(lines, items):
        kind, sure = "work_sample", True
    item = item_named(kind, f"{text}\n{file_name}", items)
    if item:
        title, issuer = item.title, item.organization
    else:
        title, issuer = _title(kind, lines, person), _issuer(kind, lines, person)
        # A name such as "Reference_final.pdf" says nothing that the text doesn't.
        if not title and (not lines or kind in ("certificate", "work_sample", "other")):
            title = _named_in(file_name, kind, person)
        if title and issuer and fold(title) == fold(issuer):
            title = None
    return Recognised(
        kind,
        title=_short(title),
        issuer=_short(issuer),
        issued_on=written_on(text, today),
        language=paper_language(text),
        sure=sure,
    )


_SMALL = {
    *("a", "an", "and", "at", "for", "in", "of", "on", "the", "to", "with"),
    "ja",
    "och",
    "und",
}


def _calm(line: str) -> str:
    """ "MASTER OF SCIENCE" is Master of Science. Short words can be names: "LUT UNIVERSITY"."""
    if not line.isupper() or len(line) < 5:
        return line
    words = [
        word.lower() if word.lower() in _SMALL
        else word if len(re.sub(r"\W", "", word)) <= 3 or re.search(r"\d", word)
        else re.sub(r"\w+", lambda part: part[0].capitalize(), word)
        for word in line.split()
    ]  # fmt: skip
    calm = " ".join(words)
    return calm[0].upper() + calm[1:]


def _short(text: str | None) -> str | None:
    return " ".join((text or "").split()).strip(" ,;:-\u2013|")[:_LONGEST].strip() or None


def paper_language(text: str) -> PaperLanguage | None:
    """None for a scan. A form has few words that belong to one language only, but its name does."""
    if len(text.split()) < 5:
        return None
    if (language := language_of(text)) != "en":
        return language
    top = fold(text)[:600]
    for each, words in WRITTEN_IN.items():
        if words.search(top):
            return each
    return "en"


def misplaced(text: str, file_name: str) -> Misplaced | None:
    """A CV, a letter or a passport, that nobody attaches as a certificate."""
    lines = [fold(line) for line in text.split("\n") if line.strip()]
    top = [line for line in lines[:_TOP] if len(line) <= _LONGEST_NAME]
    # What it says at the top counts more than what its file is called.
    says_what = any(words.search(line) for words in NAMES.values() for line in top)
    name = "" if says_what else fold(re.sub(r"\.\w{3,4}$", "", file_name))
    for what, words in MISPLACED.items():
        in_name = words.search(name) and not any(NAMES[kind].search(name) for kind in NAMES)
        if in_name or any(words.fullmatch(line) for line in top):
            return what
    headings = {line for line in lines if CV_HEADINGS.fullmatch(line)}
    return "cv" if len(headings) >= 3 else None


# Which kind


def _kind(lines: Sequence[str], file_name: str) -> tuple[AttachmentKind, bool]:
    scores: defaultdict[AttachmentKind, float] = defaultdict(float)
    folded = [fold(line) for line in lines]
    top = [line for line in folded[:_TOP] if len(line) <= _LONGEST_NAME]
    below = " ".join(folded)
    name = fold(re.sub(r"\.\w{3,4}$", "", file_name))
    for kind, words in NAMES.items():
        # The first line that names it says the most: a diploma can mention its transcript.
        if place := next((n for n, line in enumerate(top, 1) if words.search(line)), None):
            scores[kind] += _AT_THE_TOP - place * 0.1
        elif words.search(below):
            scores[kind] += _BELOW
        if words.search(name):
            scores[kind] += _IN_THE_FILE
        elif kind in FILE_NAMES and FILE_NAMES[kind].search(name):
            scores[kind] += _HINTED_AT
        said = {match.group() for match in PHRASES[kind].finditer(below)}
        scores[kind] += _PHRASE * min(len(said), _MOST_PHRASES)
    for word, kinds in EITHER.items():
        if word in top or re.search(rf"\b{word}\b", name):
            for kind, worth in kinds.items():
                scores[kind] += worth
    if scores["language"] > _SURE:
        # "Goethe-Zertifikat" is a certificate by its name, too.
        scores["certificate"] -= _AT_THE_TOP
    best, second, *_ = sorted(KINDS, key=lambda kind: -scores[kind])
    if scores[best] < 2:
        return "other", False
    return best, scores[best] >= _SURE and scores[best] - scores[second] >= _AHEAD


# Whose, and what for

_SCHOOL = (
    r"(?:university|yliopisto\w*|universite\w+|ammattikorkeakoulu\w*|yrkeshogskola\w*|hogskola\w*|"
    r"hochschule\w*|fachhochschule|institute\w*|college|school|academy|akatemia\w*|opisto\w*|"
    r"lukio\w*|tekniska|polytechnic|politecnico)"
)
_APPLIED = re.compile(r"\b(?:applied|ammattikorkeakoulu\w*|yrkeshogskola\w*|fachhochschule|amk)\b")
_SAYS_LITTLE = {
    *("university", "of", "applied", "sciences", "science", "school", "institute", "technology"),
    *("the", "and", "for", "college", "academy", "economics", "business", "arts", "city"),
    *("yliopisto", "ammattikorkeakoulu", "amk", "universitet", "universitat", "technical"),
}
_LEVELS = (
    re.compile(
        r"\b(?:bachelor|b ?sc|b ?a|b ?eng|btech|kandidaat\w+|kandidat\w*|insinoor\w+|tradenom\w+)\b"
    ),
    re.compile(
        r"\b(?:master|m ?sc|m ?a|m ?eng|mtech|mba|maister\w*|diplomi ?insinoor\w+|magister\w*|"
        r"civilingenjor\w*)\b"
    ),
    re.compile(r"\b(?:doctor\w*|ph ?d|dr|tohtor\w+|doktor\w*)\b"),
)  # fmt: skip


def item_named(kind: AttachmentKind, text: str, items: Sequence[ProfileItem]) -> ProfileItem | None:
    """The job, the degree or the certificate on their profile that a document is about."""
    folded = fold(text)
    match kind:
        case "work_certificate" | "reference":
            at = [
                item
                for item in items
                if item.kind in ("experience", "volunteering")
                and item.organization
                and any(_says(name, folded) for name in names_of(item.organization))
            ]
            by_title = [item for item in at if _says(item.title, folded)]
            return next(iter(by_title or at), None)
        case "diploma" | "transcript":
            at = [
                item
                for item in items
                if item.kind == "education" and _is_from(item.organization, text)
            ]
            by_level = [item for item in at if _level(item.title) & _level(folded)]
            return next(iter(by_level or at[:1] if len(at) == 1 else by_level), None)
        case "certificate" | "language":
            certificates = [item for item in items if item.kind == "certificate"]
            return next((item for item in certificates if _much_of(item.title, folded)), None)
        case _:
            projects = [item for item in items if item.kind in ("project", "publication")]
            return next((item for item in projects if _says(item.title, folded)), None)


def _is_own_work(lines: Sequence[str], items: Sequence[ProfileItem]) -> bool:
    """Whether it has the name of a project or a publication on their profile at the top."""
    names = {fold(item.title) for item in items if item.kind in ("project", "publication")}
    return any(fold(line) in names for line in lines[:_TOP])


def _says(name: str, folded: str) -> bool:
    """Finnish puts its endings on names, too: "Saunavuorolla"."""
    words = fold(name)
    ending = r"\w{0,6}" if len(words) >= 5 else ""
    return bool(words) and re.search(rf"\b{re.escape(words)}{ending}\b", folded) is not None


def _much_of(title: str, folded: str) -> bool:
    words = {word for word in fold(title).split() if word not in _SAYS_LITTLE and len(word) > 1}
    there = sum(re.search(rf"\b{re.escape(word)}\b", folded) is not None for word in words)
    return bool(words) and there >= max(1, len(words) * 0.6) and (there > 1 or len(words) == 1)


def _is_from(school: str | None, text: str) -> bool:
    """ "Tampere University" is "Tampereen yliopisto" in its Finnish papers."""
    if not school:
        return False
    if _says(school, fold(text)):
        return True
    words = [word for word in fold(school).split() if word not in _SAYS_LITTLE]
    applied = bool(_APPLIED.search(fold(school)))
    return bool(words) and any(
        re.search(rf"\b{_SCHOOL}\b", line)
        and bool(_APPLIED.search(line)) == applied
        and all(_begins_a_word(word, line) for word in words)
        for line in map(fold, text.split("\n"))
    )


def _begins_a_word(word: str, line: str) -> bool:
    """ "Helsinki" begins "Helsingin", but for its last letters."""
    stem = word[: max(3, min(len(word) - 3, 6))] if len(word) > 3 else rf"{word}\b"
    return re.search(rf"\b{stem}", line) is not None


def degree_of(thesis: str, items: Sequence[ProfileItem]) -> ProfileItem | None:
    """The degree that a thesis was for. Its cover names the kind of degree, and often nothing
    more."""
    if named := item_named("diploma", thesis, items):
        return named
    same = [
        item for item in items if item.kind == "education" and _level(item.title) & _level(thesis)
    ]
    return same[0] if len(same) == 1 else None


def level_of_degree(title: str) -> int:
    """The higher, the more: 2 for a doctor's, 1 for a master's, and -1 when nobody knows."""
    return max(_level(title), default=-1)


def _level(text: str) -> set[int]:
    folded = fold(text)
    return {number for number, words in enumerate(_LEVELS) if words.search(folded)}


# What stands in the text about it

_CAPITAL = r"[A-ZÅÄÖÜÉ]"
_AS_A = re.compile(
    rf"\b(?:as|position of|role of)\s(?:an?\s|our\s|the\s|its\s)?((?:{_CAPITAL}|[a-z])[\w/&+#.-]*"
    r"(?:\s(?!from|since|in|at|with|on|until|between|for|and|during|to|by|within|under)"
    r"[\w/&+#-]+){0,5})"
    r"|\bals\s((?:\w+\s){0,2}?[A-ZÄÖÜ][\w/-]+(?:\s\([\w/ ]+\))?)|\bsom\s([\wåäö-]{5,40})\b"
)
_LABELLED_AS = re.compile(
    r"^(?:position(?: held)?|job title|title|role|designation|tehtävä(?:nimike)?|ammattinimike|"
    r"nimike|befattning|yrkesroll|tjänst|berufsbezeichnung|funktion)\s*[:\n\u2013-]\s*(.{3,80})$",
    re.IGNORECASE | re.MULTILINE,
)
# "Toimi ohjelmistokehittäjänä"
_IN_FINNISH = re.compile(
    r"\b(?:toimi\w*|työskennel\w*|työsken\w*)\b[^.]{0,80}?\b([a-zåäö-]{3,40}(?:na|nä))\b",
    re.IGNORECASE,
)
# "Master of Science" can go on in the next line: "in Computer Science".
_ON = r"(?: |\n(?=(?:in|of|and) )|(?<= in)\n|(?<= of)\n)"
_DEGREE = re.compile(
    rf"\b((?:Bachelor|Master|Doctor|Licentiate)(?:['\u2019]s)? (?:of|in)[ \n][A-Z][\w&'-]*"
    rf"(?:{_ON}(?:and|of|in|&|\(?[A-Z][\w&'-]*\)?))*)|"
    r"\b((?:[\w-]+ )?(?:kandidaatin|maisterin|insinöörin|tradenomin|tohtorin|lisensiaatin)"
    r" tutkin(?:to|non))\b|"
    r"\b((?:\w+ )?(?:kandidat|master|magister|civilingenjörs|högskole|doktors)examen)\b"
)
_DONE = re.compile(
    r"\b(?:(?:completed|completing|completion of|finished|passed|attended|participated in|"
    r"participation in|earned|on suorittanut|suorittaa|osallistunut|osallistui|genomgått|"
    r"deltagit i|slutfört|teilgenommen a[nm]|teilnahme a[nm]|absolviert)"
    r"(?:\s(?:the|an?|den|der|dem|kurssin|koulutukseen|koulutuksen|kursen|kurs|lehrgang|schulung|seminar|workshop|course|online|"
    r"non-credit|training|programme|program|specialization))*)\b"
    r"\s*[:\"\u201c\u201d]*\s*",
    re.IGNORECASE,
)
# German says it the other way round: "an der Schulung Datenschutz im Alltag teilgenommen".
_TOOK_PART = re.compile(
    r"\ba[nm] (?:der |dem )?(?:schulung|kurs|lehrgang|seminar|workshop|training|weiterbildung) "
    r"(.{4,100}?) (?:erfolgreich )?teilgenommen",
    re.IGNORECASE,
)
_CERTIFIED = re.compile(r"\bCertified (?!that|true|copy|by)[A-Z][\w-]+")
_IS_NO_TITLE = re.compile(
    r"^(?:an? |the )?(?:\w+ )?(?:online|non-credit|course|learning|requirements|following|"
    r"programme|program|authorized|offered|on \d|in \d|with|by|at)\b|^\d|"
    r"\b(?:requirements|achieved)\b|"
    r"^(?:date|certificate (?:id|no|number)|credential|verif|issued?|instructors?|length)\b",
    re.IGNORECASE,
)
_CLOSING = re.compile(
    r"^(?:(?:yours |kind |best |warm |with (?:best |kind |warm )?)?(?:sincerely|faithfully|regards|"
    r"wishes|respectfully)|ystävällisin terveisin|yst\. ?terv\.?|parhain terveisin|kunnioittavasti|"
    r"med vänliga? hälsning(?:ar)?|vänliga hälsningar|mit freundlichen grüßen|freundliche grüße)"
    r"\W*$",
    re.IGNORECASE,
)
_PERSON = re.compile(
    rf"(?:(?:Dr|Prof|Mr|Ms|Mrs|Mx)\.?\s)?{_CAPITAL}[\w'\u2019.-]+"
    rf"(?:\s{_CAPITAL}[\w'\u2019.-]+){{1,3}}"
)
_NAMES_A_SCHOOL = re.compile(
    rf"((?:{_CAPITAL}[\w.'\u2019-]* ){{0,5}}(?:University|Institute|College|School|Academy|"
    r"Polytechnic)(?: (?:of|for|and|the|&)(?= [A-Z])| [A-Z][\w'\u2019-]*){0,7})|"
    rf"((?:{_CAPITAL}[\w-]*[ -]){{1,4}}(?:yliopisto|ammattikorkeakoulu|opisto|lukio|akatemia|"
    r"universitet|högskola|yrkeshögskola))\b|"
    r"((?:[A-ZÄÖÜ][\w-]* ){0,3}(?:Universität|Hochschule|Fachhochschule|Akademie)"
    r"(?: (?:für|der|zu)(?= )| [A-ZÄÖÜ][\w-]*){0,5})"
)  # fmt: skip
_NAMES_A_COMPANY = re.compile(
    rf"((?:{_CAPITAL}|\d)[\w&.'\u2019-]*(?: (?:&|{_CAPITAL}[\w&.'\u2019-]*|\d[\w-]*)){{0,4}}?"
    rf" {LEGAL_FORM})(?!\w)"
)
# The tests people take, as they're called, and the language each of them is about.
_TESTS: tuple[tuple[str, LanguageCode | None], ...] = (
    (r"IELTS(?: Academic| General Training)?|TOEFL(?: iBT)?|TOEIC|PTE Academic|Linguaskill|"
     r"Duolingo English Test|Cambridge English|Certificate in Advanced English", "en"),
    (r"YKI|Yleinen kielitutkinto|Yleiset kielitutkinnot|"
     r"National Certificates? of Language Proficiency", None),
    (r"Goethe-Zertifikat|telc|TestDaF|DSH|ÖSD", "de"),
    (r"Swedex|Tisus", "sv"),
    (r"DELF|DALF", "fr"),
    (r"DELE", "es"),
    (r"HSK", "zh"),
    (r"JLPT", "ja"),
    (r"TOPIK", "ko"),
    (r"Norskprøven?", "no"),
    (r"Prøve i dansk", "da"),
)  # fmt: skip
_SPOKEN: Mapping[LanguageCode, str] = {
    "fi": "finnish|suomi|suomen|finska|finnisch",
    "sv": "swedish|ruotsi|ruotsin|svenska|schwedisch",
    "en": "english|englanti|englannin|engelska|englisch",
    "de": "german|saksa|saksan|tyska|deutsch",
    "fr": "french|ranska|ranskan|franska|franzosisch",
    "es": "spanish|espanja|espanjan|spanska|spanisch",
    "it": "italian|italia|italienska|italienisch",
    "ru": "russian|venaja|venajan|ryska|russisch",
    "se": "sami|saame|saamen",
}


def title_in(kind: AttachmentKind, text: str, person: str = "") -> str | None:
    """What the document itself calls it, whatever the profile says."""
    lines = [_calm(line.strip()) for line in text.split("\n") if line.strip()]
    return _short(_title(kind, lines, person))


def _title(kind: AttachmentKind, lines: Sequence[str], person: str) -> str | None:
    text = "\n".join(lines)
    match kind:
        case "work_certificate":
            if labelled := _LABELLED_AS.search(text):
                return labelled[1]
            if finnish := _IN_FINNISH.search(text):
                return _as_a_title(finnish[1])
            for named in _AS_A.finditer(text):
                if found := next(filter(None, named.groups()), None):
                    return found[0].upper() + found[1:]
        case "diploma" | "transcript":
            if degree := _DEGREE.search(text):
                found = next(filter(None, degree.groups()))
                return re.sub(r"tutkinnon$", "tutkinto", found[0].upper() + found[1:])
            return next(filter(_names_a_degree, lines[:_TOP]), None) if kind == "diploma" else None
        case "certificate":
            return _course(lines, person)
        case "language":
            return _language_test(text)
        case "work_sample":
            return next((line for line in lines[:_TOP] if _could_be_a_title(line, person)), None)
        case _:
            pass
    return None


def _language_test(text: str) -> str | None:
    """ "IELTS Academic", or "YKI, Finnish" when the name doesn't say which language it's for."""
    code = language_tested(text)
    about = LANGUAGE_NAMES[code] if code else None
    if (test := _test_in(text)) is None:
        return about
    found, language = test
    return found if language else ", ".join(filter(None, ("YKI", about)))


def language_tested(text: str) -> LanguageCode | None:
    """The language that a certificate is about."""
    if (test := _test_in(text)) and test[1]:
        return test[1]
    folded = fold(text)
    for words in (r"\b(?:{}) (?:language|kiel\w*|spraket)\b", r"\b(?:{})\b"):
        times: dict[LanguageCode, int] = {
            code: len(re.findall(words.format(names), folded)) for code, names in _SPOKEN.items()
        }
        if times[most := max(times, key=lambda code: times[code])]:
            return most
    return None


def _test_in(text: str) -> tuple[str, LanguageCode | None] | None:
    for names, language in _TESTS:
        if found := re.search(rf"(?<![^\W_])(?:{names})(?![^\W_])", text, re.IGNORECASE):
            return found.group(), language
    return None


def _as_a_title(essive: str) -> str:
    """ "Ohjelmistokehittäjänä" is a job title with the ending for "as a"."""
    word = re.sub(r"n[aä]$", "", essive.lower())
    word = re.sub(r"ise$", "inen", word)
    return word[0].upper() + word[1:]


def _names_a_degree(line: str) -> bool:
    """ "Higher Secondary Certificate", and not only "Diploma"."""
    folded = fold(line)
    found = NAMES["diploma"].search(folded)
    return found is not None and " " in found.group() and not folded.startswith("degree certif")


def _course(lines: Sequence[str], person: str) -> str | None:
    """What comes behind "has successfully completed", in the same line or the next one."""

    def first(some: Sequence[str]) -> str | None:
        return next(
            (
                line
                for line in some
                if _could_be_a_title(line, person) and not _IS_NO_TITLE.search(line)
            ),
            None,
        )

    if certified := next((line for line in lines[:_TOP] if _CERTIFIED.search(line)), None):
        return certified
    if german := _TOOK_PART.search(" ".join(lines)):
        return german[1]
    for number, line in enumerate(lines):
        if done := _DONE.search(line):
            rest = line[done.end() :].strip(' .:"\u201c\u201d')
            if named := first((rest, *lines[number + 1 : number + 5])):
                return re.split(r" (?:on|with|from|offered by) ", named)[0]
    # "Certificate of completion", and the course right below it
    names = [n for n, line in enumerate(lines[:_TOP]) if NAMES["certificate"].fullmatch(fold(line))]
    return first(lines[names[0] + 1 : names[0] + 3]) if names else None


def _could_be_a_title(line: str, person: str) -> bool:
    folded = fold(line)
    return (
        4 <= len(line) <= 120
        and line[0].isalnum()
        and not line[0].islower()
        and not (person and fold(person) in folded)
        and folded not in EITHER
        and not any(words.fullmatch(folded) for words in NAMES.values())
        and not re.search(r"\[\w+\]|@|\bwww\.", line)
        and not dates_in(line)
    )


def _issuer(kind: AttachmentKind, lines: Sequence[str], person: str) -> str | None:
    text = "\n".join(lines)
    if kind == "reference":
        return _who_signed(lines, person)
    if kind in ("certificate", "language") and (known := _provider(text)):
        return known
    schools, companies = _all(_NAMES_A_SCHOOL, text), _all(_NAMES_A_COMPANY, text)
    first, second = (
        (companies, schools) if kind in ("work_certificate", "other") else (schools, companies)
    )
    return next(first, None) or next(second, None)


def _all(pattern: re.Pattern[str], text: str) -> Iterator[str]:
    for found in pattern.finditer(text):
        yield next(filter(None, found.groups()))


def _provider(text: str) -> str | None:
    folded = fold(text)
    if by := re.search(r"(?i)authorized by\s+(.{3,80}?)\s+and offered through", text):
        return by[1]
    return next(
        (name for words, name in PROVIDERS.items() if re.search(rf"\b{words}\b", folded)), None
    )


def _who_signed(lines: Sequence[str], person: str) -> str | None:
    """The name behind "Best regards"."""
    for number, line in enumerate(lines):
        if _CLOSING.match(line):
            for name in lines[number + 1 : number + 4]:
                if _PERSON.fullmatch(name) and fold(name) != fold(person):
                    return name
    return None


# The name of a file

# "AZ-900" and "SAA-C03" are what an exam is called, "IMG-203" isn't.
_EXAM = re.compile(
    r"(?<![A-Za-z])(?!IMG|DSC|PXL|DOC|SCN|PDF|VID)([A-Z]{2,3})-(\d{3}|[A-Z]\d{2})(?![A-Za-z\d])"
)
_HYPHEN = "\u2011"
# What phones, scanners and chats put there: when it was, a number, and their own name.
_NOISE = re.compile(
    r"\b(?:"
    r"(?:\d{1,2}[ .]*)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]{0,6}[ .,]+"
    r"(?:\d{1,2}[ .,]+)?\d{4}|"
    r"(?:(?:at|klo|kl|um) )?\d{1,2}[.:]\d{2}(?:[.:]\d{2})?(?: [ap]m)?|"
    r"(?:mv)?img\d*|(?:dsc|dscn|pxl|scn|vid|wa)\d*|whats ?app|(?:adobe|genius) scan|"
    r"(?:cam|clear) ?scanner|(?:microsoft|office) lens|v\d+|(?<!iso )(?<!\u2011)\d+|"
    r"(?=[a-z]*\d)(?=\d*[a-z])[a-z\d]{8,}"
    r")\b",
    re.IGNORECASE,
)
# What people and their computers call any file. At the start of a name few of them are noise, for
# "Copy of" isn't part of a title and the "New" of New Relic is.
_AT_THE_START = frozenset({
    "scan", "scanned", "skannattu", "inskannad", "gescannt", "copy", "kopio", "kopia", "kopie",
    "signed", "allekirjoitettu", "undertecknad", "unterschrieben", "of",
})  # fmt: skip
_ANY_FILE = _AT_THE_START | {
    "scans", "scanning", "skannaus", "document", "dokumentti", "asiakirja", "dokument", "doc",
    "file", "tiedosto", "fil", "datei", "page", "pages", "sivu", "sida", "sidan", "seite", "blatt",
    "image", "picture", "photo", "kuva", "valokuva", "bild", "foto", "screenshot",
    "kuvakaappaus", "nayttokuva", "skarmbild", "skarmavbild", "bildschirmfoto", "untitled",
    "nimeton", "namnlos", "unbenannt", "final", "new", "uusi", "ny", "nytt", "neu", "version",
    "ver", "download", "attachment", "liite", "bilaga", "anlage", "anhang", "pdf", "jpg", "png",
}  # fmt: skip


def _named_in(file_name: str, kind: AttachmentKind, person: str) -> str | None:
    """What's left of "Mira_Lind_AWS_Solutions_Architect_certificate_2025.pdf" without the rest."""
    name = re.sub(r"\.\w{3,4}$", "", re.split(r"[\\/]", file_name)[-1])
    name = _EXAM.sub(rf"\1{_HYPHEN}\2", name)
    name = re.sub(r"[_\s+-]+|(?<=[a-zäö])(?=[A-ZÄÖ][a-zäö])", " ", name)
    theirs = set(fold(person).split())
    words = [
        word for word in _NOISE.sub(" ", name).replace(_HYPHEN, "-").split()
        if re.search(r"\w", word) and fold(word) not in theirs
    ]  # fmt: skip
    if kind != "other":
        rest = " ".join(words)
        if kind == "language" and _test_in(rest):
            return _language_test(rest)
        # What only says what kind it is
        for match in NAMES[kind].finditer(fold(rest)):
            rest = _without(rest, match.group())
        words = [word for word in rest.split() if fold(word) not in EITHER]
    left = " ".join(_without_noise(words))
    if len(re.sub(r"\W", "", left)) < 3 or fold(left) in EITHER:
        return None
    return left[0].upper() + left[1:]


def _without_noise(words: Sequence[str]) -> Sequence[str]:
    """A number stays only behind its word: "page1" is a page."""
    says = [re.sub(r"(?<=[a-z])\d+$", "", fold(word)) for word in words]
    first, last = 0, len(words)
    while last and says[last - 1] in _ANY_FILE:
        last -= 1
    while first < last and says[first] in _AT_THE_START:
        first += 1
    return words[first:last]


def _without(text: str, folded: str) -> str:
    """The text without the words that are `folded`."""
    words, gone = text.split(), folded.split()
    for start in range(len(words) - len(gone) + 1):
        if [fold(word) for word in words[start : start + len(gone)]] == gone:
            return " ".join(words[:start] + words[start + len(gone) :])
    return text


__all__ = ["KINDS", "Recognised", "item_named", "misplaced", "paper_language", "recognise"]
