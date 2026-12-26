"""What an ad asks for: must-haves, nice-to-haves, skills, years, a degree, languages and
conditions, and what kind of work it is.

Everything here comes from rules, so it runs on every ad for free and quotes the ad word for
word. A model adds English versions for ads in other languages (see `landswell.llm`).
"""

import itertools
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from landswell.reading.blocks import (
    Block,
    Section,
    SectionKind,
    parse_blocks,
    split_sections,
)
from landswell.reading.degrees import DegreeNeed, read_degree
from landswell.reading.languages import (
    FinnishNeed,
    LanguageNeed,
    finnish_need,
    read_languages,
)
from landswell.reading.roles import roles_in
from landswell.reading.skills import find_skills, slugify

# Raise this when the rules change, so every ad is read again.
READER_VERSION = 10

MAX_MUST = 16
MAX_NICE = 10
MAX_LINE = 320
# Longer paragraphs are read sentence by sentence.
MAX_SENTENCES = 160
# A short paragraph over a few items says what they're about.
MAX_LABEL = 60

SkillNeed = Literal["must", "nice", "mentioned"]
Seniority = Literal["intern", "junior", "mid", "senior", "lead"]
ConditionKind = Literal["clearance", "citizenship", "right_to_work", "no_support", "support"]


@dataclass(frozen=True)
class Line:
    text: str
    skills: tuple[str, ...] = ()
    # "Python, Go or similar": knowing one of the skills is enough.
    any_of: bool = False
    # "SQL; Python is a plus" needs SQL, and Python is optional.
    optional: tuple[str, ...] = ()


@dataclass(frozen=True)
class Condition:
    kind: ConditionKind
    text: str


@dataclass(frozen=True)
class Requirements:
    must: tuple[Line, ...]
    nice: tuple[Line, ...]
    skills: dict[str, SkillNeed]
    languages: tuple[LanguageNeed, ...]
    finnish: FinnishNeed
    years: int | None
    seniority: Seniority | None
    conditions: tuple[Condition, ...]
    roles: tuple[str, ...]
    degree: DegreeNeed | None


# Lines that sit among the requirements but aren't any.
_NOISE = re.compile(
    r"\b(?:salary|compensation|remuneration|pay range|equity|benefits?|perks|equal opportunit\w+|"
    r"we offer|we encourage|encourage you to apply|don['\u2019]t (?:worry|meet|tick)|"
    r"apply (?:now|today|anyway)|please (?:apply|submit|note|send|include)|cover letter|"
    r"palkka|hakemu\w+|lön(?!sam)|ansökan|hos oss får du)\b|"
    r"[\u20ac\u00a3$]\s?\d",
    re.IGNORECASE,
)
_FIRM = (
    r"\b(?:years|degree|fluen\w+|proficien\w+|residency|must (?:have|be)|required|"
    r"(?:strong|solid|proven|hands-on) \w+)\b"
)
_ASKS = re.compile(
    rf"{_FIRM}|"
    r"\b(?:\w*kokemu(?:s|st)\w*|taustasi|\w*tutkinto\w*|hallitset|"
    r"\w*erfarenhet\w*|\w*erfaring\w*|examen|uddannelse|utdanning|"
    r"\w*erfahrung\w*|\w*studium|ausbildung|\w*kenntnisse)\b",
    re.IGNORECASE,
)
# "You've worked with offline data" asks for something, whatever it is.
_HAS_DONE = re.compile(
    r"\byou(?:['\u2019]ve| have) (?:\w+ )?(?:worked|built|shipped|used|led|run|written|designed|"
    r"published|taken|solved|done)\b",
    re.IGNORECASE,
)
# "We're now looking for an AI architect to join our team", but not "someone with experience".
_INTRODUCES = re.compile(
    r"(?:we(?:['\u2019]re| are) (?:\w+ )?(?:looking|searching|hiring|seeking)|in this role|"
    r"as an? \w+|join|etsimme|haemme|vi (?:söker|letar)|vi søger|wir suchen)\b"
    r"(?:(?!\b(?:years|degree|must|required|experience|background|skills|kokemu|osaami|erfar)).)*",
    re.IGNORECASE,
)
_NICE_LINE = re.compile(
    r"\b(?:is|are|be|considered|as|seen as)\s+(?:also\s+)?(?:an?\s+)?(?:\w+\s+)?"
    r"(?:plus(?:es)?|advantage|bonus|asset)\b|\b(?:a|big|strong|huge)\s+plus\b|"
    # "Experience with dbt is highly valued", but not "code clear enough to be useful".
    r"(?<!\byou )\b(?:is|are|(?:would|will|can) be)\s+"
    r"(?:(?:also|highly|very|really|strongly|particularly|especially|always|even)\s+)*"
    r"(?:preferred|desirable|desired|beneficial|appreciated|helpful|useful|valuable|valued|"
    r"welcomed?|advantageous|favou?rable|regarded|ideal|even better)\b"
    r"(?=\s*(?:$|[.;:!)(\u2013\u2014-]|,?\s(?:but|though|although|as|since|because|especially|"
    r"particularly|if|when|where|and|for|in|to|too)\b))|"
    r"\bwould be (?:very |really )?(?:great|nice|good|fantastic|awesome)\b"
    r"(?! (?:at|for|in|with)\b)|"
    r"\bpreferred(?=\s*(?:[.,;)]|$|but\b|though\b))|"
    r"\b(?:all|even|so much) the better\b|\b(?:doesn['\u2019]t|won['\u2019]t) hurt\b|"
    r"\bnice[- ]to[- ]have\b|\bis (?:a )?merit\b|\bnot required\b|"
    r"(?:\bis|\bare|['\u2019]s|['\u2019]re)(?:n['\u2019]t| not) (?:strictly |absolutely )?"
    r"(?:required|necessary|mandatory|a (?:must|requirement))\b|"
    r"\b(?:but|though|although)\s+not\s+(?:a\s+)?(?:must|required|requirement|prerequisite|"
    r"mandatory|necessary)\b|"
    r"^\W*(?:bonus|preferred|optional|helpful|ideally|preferably|mieluiten|gärna|"
    r"idealerweise)\b|"
    r"\beduksi\b|\beduksesi (?:katso|lue)\w+|\b(?:katso|lue)\w+ eduksesi\b|\betuna\b|"
    r"\bhyödyksi\b|"
    r"\bplussaa\b|\bon (?:\w+ )?(?:etu|plussa)\b|"
    r"\bmeriterande\b|\ben (?:\w+ )?f[oö]rdel\b|\bett? (?:\w+ )?plus\b|"
    r"\bvon vorteil\b|\bein (?:\w+ )?plus\b|\bwünschenswert\b",
    re.IGNORECASE,
)
_NOT_NEEDED = re.compile(r"(?:n['\u2019]t|not) \D*(?:required|necessary|mandatory)$", re.IGNORECASE)
# "Looker (preferred), Tableau or Power BI" needs one of them all the same.
_PREFERRED = re.compile(r"\((?:strongly |highly )?preferred\)", re.IGNORECASE)
_BRACKETS = re.compile(r"\([^()]*\)")
# "(a plus)" and "(not required but nice to have)" are about what stands before them.
_ONLY_A_CUE = re.compile(
    r"(?:\W|\b(?:not|strictly|required|necessary|but|it['\u2019]s|is|are|an?|big|strong|huge|"
    r"highly|strongly|preferred|plus|bonus|advantage|asset|merit|nice|great|good|to|have|optional|"
    r"desirable|beneficial|ideally|would|be|eduksi|plussaa|meriterande|von|vorteil)\b)+",
    re.IGNORECASE,
)
# Where a new clause starts: "SQL; Python is a plus", "English, German is a plus", "we work in
# English, so Finnish is only a plus", "Linux - Ubuntu preferred", "English required, and a second
# language is a plus", "Excel is a must and SQL is useful".
_CLAUSE = re.compile(
    r"[;.(]\s*|\s[-\u2013\u2014]\s+|,\s+(?=\(?[A-ZÄÖÅ]|"
    r"(?:so|but|though|although|while|additional(?:ly)?|"
    r"and (?:an?|any|some|prior|previous|experience|knowledge|familiarity))\b)|"
    r"\b(?:must(?:[- ]have)?|required|essential|mandatory) (?:and|but|while) "
)
# "Rust isn't required, but it's a plus" is about what stands before it.
_REFERS_BACK = re.compile(
    r"\W*(?:\b(?:but|though|although|and|so|it|that|this|they|these|those|would|will|can|could|"
    r"may|also|still|always|definitely|certainly|really|having|s|d|ll|re|"
    r"se|siitä|mutta|on|olisi|katsotaan|det|den|men|vore|das|es|aber|wäre)\b\W*)*"
)
_CLAUSE_END = re.compile(r";|(?<=[.!?])(?<!e\.g\.)(?<!i\.e\.)(?<!incl\.)\s+(?=[A-ZÄÖÅ])")
_AND = re.compile(r"\b(?:and|or|ja|tai|sekä|och|eller|samt|og|und|oder)\b", re.IGNORECASE)
_IDEALLY = re.compile(r"(?<=[\s(])(?:ideally|preferably|mieluiten|gärna|idealerweise)\b", re.I)
_ANY_OF = re.compile(
    r"\bor\b|\be\.?g\b|\bsuch as\b|\blike\b|\bsimilar\b|\bequivalent\b|\u00b7\s*/\s*\u00b7|"
    r"\bfor example\b|\bat least one\b|\bone (?:or more )?of\b|\bany of\b|\betc\b|"
    r"\btai\b|\besim\b|\bkuten\b|\beller\b|\bt\.?ex\b|\bsåsom\b|\boder\b|\bz\.\s?B\b",
    re.IGNORECASE,
)
# "A degree in Computer Science, Statistics or similar" names fields of study, not skills.
_DEGREE = re.compile(
    r"\b(?:degree|bachelor|master['\u2019]?s|b\.?sc|m\.?sc|ph\.?d|diploma|university|studies in|"
    r"tutkinto|korkeakoulu\w*|examen|högskole\w*|kandidat|uddannelse|studium|abschluss)\b",
    re.IGNORECASE,
)
_FIELDS_OF_STUDY = {
    "statistics", "machine-learning", "data-science", "robotics", "cybersecurity",
    "quantum-computing", "data-analysis", "signal-processing", "business-intelligence",
    "data-engineering", "computer-graphics", "bioinformatics", "computational-biology",
    "control-engineering", "econometrics", "embedded-systems", "graphic-design",
    "industrial-automation", "interaction-design", "mathematical-optimisation", "mechatronics",
    "platform-engineering", "remote-sensing", "rf-engineering", "scientific-computing",
    "service-design", "ux-design", "visual-design",
}  # fmt: skip

_ENGLISH_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10,
}  # fmt: skip
_OTHER_NUMBERS = {
    # Finnish: "vähintään kolmen vuoden kokemus", "kolme vuotta"
    "yhden": 1, "kahden": 2, "kolmen": 3, "neljän": 4, "viiden": 5, "kuuden": 6, "seitsemän": 7,
    "kahdeksan": 8, "yhdeksän": 9, "kymmenen": 10, "kaksi": 2, "kolme": 3, "neljä": 4,
    "viisi": 5, "kuusi": 6,
    # Swedish, Danish and Norwegian
    "ett": 1, "et": 1, "två": 2, "to": 2, "tre": 3, "fyra": 4, "fire": 4, "fem": 5, "sex": 6,
    "seks": 6, "sju": 7, "syv": 7, "åtta": 8, "otte": 8, "åtte": 8, "nio": 9, "ni": 9, "tio": 10,
    "ti": 10,
    # German
    "einem": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8,
    "neun": 9, "zehn": 10,
}  # fmt: skip


def _years_pattern(name: str, numbers: Iterable[str], unit: str) -> str:
    number = rf"(?:\d{{1,2}}|\b(?:{'|'.join(numbers)})\b)"
    half = r"(?:[.,]\d)?"
    return (
        rf"(?<![\d.,])(?P<{name}>{number}){half}\s*\+?\s*"
        rf"(?:(?:-|\u2013|\u2014|to|or|tai|till|til|bis)\s*(?:more|{number}{half})\s*)?"
        rf"\+?\s*{unit}\b"
    )


_YEARS = re.compile(
    r"(?P<before>\b(?:last|past|within|next|every|first|viimeis(?:en|ten)|seuraavan|senaste|"
    r"seneste|närmaste|inom|inden for|letzten|nächsten)\s+(?:the\s+)?)?"
    rf"(?:{_years_pattern('english', _ENGLISH_NUMBERS, '(?:years?|yrs?)')}|"
    rf"{_years_pattern('other', _OTHER_NUMBERS, '(?:vuo(?:den|tta)|års?|jahre?n?)')})"
    r"(?P<after>\s*(?:old|of age|ago))?",
    re.IGNORECASE,
)

_SENIORITY: tuple[tuple[Seniority, re.Pattern[str]], ...] = (
    (
        "intern",
        re.compile(
            r"\b(?:intern(?:ship)?|trainee|working student|werkstudent\w*|apprentice\w*|thesis|"
            r"harjoittelija\w*|praktikant\w*|bootcamp|summer job|kesätyö\w*)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "lead",
        re.compile(
            r"\b(?:lead|principal|staff|head|director|vp|vice president|chief|c[tieo]o|"
            r"engineering manager|team lead\w*|architect|\w*arkkitehti|\w*arkitekt|"
            r"distinguished)\b",
            re.IGNORECASE,
        ),
    ),
    ("senior", re.compile(r"\b(?:senior|sr\.?|kokenut|erfaren|experienced|expert)\b", re.I)),
    ("junior", re.compile(r"\b(?:junior|jr\.?|graduate|entry[- ]level|nuorempi)\b", re.I)),
    ("mid", re.compile(r"\b(?:mid[- ]?level|mid[- ]senior|intermediate|medior)\b", re.I)),
)

# Job titles name the person, not the skill.
_TITLE_SKILLS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), slug)
    for pattern, slug in (
        (r"\bdata engineer|\bdata-?(?:insinööri|ingenjör|ingeniør)", "data-engineering"),
        (r"\bdata scien|\bdatatieteilijä", "data-science"),
        (
            r"\b(?:data analyst|analytics engineer|data-?analyytikko|data-?analyti?ker)",
            "data-analysis",
        ),
        (r"\bfront[- ]?end\b", "front-end-development"),
        (r"\bback[- ]?end\b", "back-end-development"),
        (r"\bfull[- ]?stack\b", "full-stack-development"),
        (
            r"\bmobile(?: apps?| applications?)?(?: software)? (?:developer|engineer|programmer)|"
            r"\bmobiili(?:sovellus)?kehittäjä|\bmobile?(?:app)?-?"
            r"(?:utvecklare|udvikler|utvikler|entwickler)",
            "mobile-development",
        ),
        (
            r"\bgame(?:s|play)?(?: software)? (?:developer|engineer|programmer)|"
            r"\bpeli(?:kehittäjä|ohjelmoija)|\bspel(?:utvecklare|programmerare)|"
            r"\bspil(?:udvikler|programmør)|\bspill(?:utvikler|programmerer)|"
            r"\bspiele-?(?:entwickler|programmierer)",
            "game-development",
        ),
        (
            r"\bplatform engineer|"
            r"\bengineer(?: \([^)]*\))?(?:,| [-\u2013]) platform(?=$| \(| teams?\b| org\w*\b)",
            "platform-engineering",
        ),
        (r"\b(?:test|qa) (?:automation )?engineer|\btestiautomaatio", "test-automation"),
        (r"\bsecurity engineer", "cybersecurity"),
        (r"\bproduct (?:manager|owner)|\btuotepäällikkö|\bproduktchef", "product-management"),
        (r"\bproject manager|\bprojektipäällikkö|\bprojektledare", "project-management"),
    )
)

_CLEARANCE = re.compile(
    r"\b(?:security|personnel|national|nato|government) clearances?\b|\bbe cleared\b|"
    r"security (?:background )?(?:screening|vetting)|turvallisuusselvity\w+|"
    r"säkerhetsprövning|säkerhetsklass\w*|sikkerhedsgodkend\w+|sicherheitsüberprüfung",
    re.IGNORECASE,
)
_CITIZENSHIP = re.compile(
    r"\brequires? (?:an? )?\w+ citizenship\b|"
    r"\bmust (?:be|hold) (?:an? )?[\w/ ]{0,20}citizen(?:ship)?\b|"
    r"\bcitizenship (?:is )?required\b|kansalaisuutta\b|kansalaisuus (?:on )?vaad",
    re.IGNORECASE,
)
# As one of the must-haves: "Finnish citizenship, because our customers ask for it".
_CITIZENS_ONLY = re.compile(
    r"\b[A-ZÄÖÅ]\w+ (?:citizenship|citizens?)\b|\bkansalaisuus\b|\bmedborgarskap\b"
)
_RIGHT_TO_WORK = re.compile(
    r"\bright to work\b|\bwork(?:ing)? permit\b|\bwork authori[sz]ation\b|"
    r"\b(?:eligib\w+|allowed|legally authori[sz]ed|authori[sz]ed) to work\b|\btyölup\w+|"
    r"\barbetstillstånd\b|\barbejdstilladelse\b|\barbeitserlaubnis\b",
    re.IGNORECASE,
)
_SUPPORT = r"(?:visas?|sponsor\w*|relocat\w+)"
_NO_SUPPORT = re.compile(
    rf"\b(?:unable to|not able to|cannot|can['\u2019]t|not|don['\u2019]t|doesn['\u2019]t|no)\b"
    rf"[^.;,]{{0,50}}\b{_SUPPORT}\b|\b{_SUPPORT}\b[^.;,]{{0,30}}\b(?:not|isn['\u2019]t)\b",
    re.IGNORECASE,
)
_SUPPORT_OFFERED = re.compile(
    r"\brelocation (?:support|assistance|package|help|team|bonus|supported)\b|"
    r"\b(?:visa|work permit) (?:support|assistance|sponsorship)\b|\bsponsor (?:your )?visas?\b|"
    r"\b(?:help|support) (?:you )?(?:with )?your (?:move|relocation)\b|"
    r"\b(?:help|support) you (?:to )?relocate\b|"
    r"\bwe(?:['\u2019]ll| will| can)? (?:\w+ )?help (?:you )?with (?:the |your )?"
    r"(?:\w+ (?:and|or) (?:the |your )?)?(?:move|moving|visas?|(?:work|residence) permit)\b",
    re.IGNORECASE,
)
# People who arrange clearances or move other people for a living.
_ABOUT_THE_WORK = re.compile(
    r"\b(?:customs|flight|coordinat\w+|manage|managing|maintain\w*|vendor|process\w*|partner|"
    r"negotiate|pipeline|facility|procedures?|speak)\b",
    re.IGNORECASE,
)
# A quick look before the patterns above, since few sentences are about any of it.
_WORTH_A_LOOK = re.compile(
    r"clearance|cleared|security|selvity|säkerhets|sikkerhed|sicherheits|citizen|kansalais|"
    r"medborgar|"
    r"right to work|permit|to work|authori[sz]ation|työlup|tillstånd|tilladelse|erlaubnis|"
    r"visa|sponsor|relocat|your move",
    re.IGNORECASE,
)
_SENTENCE = re.compile(
    r"(?<=[.!?])(?<!e\.g\.)(?<!i\.e\.)(?<!incl\.)(?<!\bmm\.)(?<!\besim\.)(?<!\bbl\.a\.)(?<!\bz\.B\.)"
    r"\s+(?=[A-ZÄÖÅ\u2022])"
)


# In an ad without a requirements section, sentences that say what the person should have.
_SAYS_YOU = re.compile(
    r"\byou(?:\s+(?:already |also |will |should |probably )?|['\u2019])(?:have|ve|know|speak|bring|"
    r"need|must|hold|master|understand|are (?:fluent|skilled|experienced|familiar|comfortable))\b|"
    r"\b(?:we|the role|this role|the job) (?:expects?|requires?|needs?)\b|"
    r"\b(?:someone|a person|developer|engineer|colleague)s? (?:who|with)\b|"
    r"^\W*(?:\w+ ){0,3}experience (?:with|in|of|from|using)\b|"
    r"\b(?:previous|prior|proven|solid|strong|hands-on) (?:\w+ ){0,2}"
    r"(?:experience|knowledge|skills)\b|"
    r"\bsinulla on\b|\bosaat\b|\bhallitset\b|\bedellytämme\b|\bodotamme\b|\btoivomme\b|"
    r"\bdu (?:har|behärskar|talar)\b|\bvi (?:söker|kräver|förväntar)\b|\bdu (?:bringst|hast)\b",
    re.IGNORECASE,
)
_HELPS = re.compile(
    r"\b(?:it (?:helps|would help|is great)|we(?: would|'d)? (?:also )?(?:appreciate|value)|"
    r"extra points)\b",
    re.IGNORECASE,
)


def read_requirements(
    title: str, description_html: str, language: str | None, company: str = ""
) -> Requirements:
    sections = split_sections(parse_blocks(description_html))
    must: list[Line] = []
    nice: list[Line] = []
    for section, following in itertools.zip_longest(sections, sections[1:]):
        if section.kind in ("must", "nice"):
            for text in _lines(section, following):
                parts = [] if section.kind == "nice" else _optional_parts(text)
                line = _line(text, language, parts)
                (nice if section.kind == "nice" or _is_all(parts) else must).append(line)
    if not must:
        for text in _asking_sentences(sections):
            parts = _optional_parts(text)
            line = _line(text, language, parts)
            (nice if _HELPS.search(text) or _is_all(parts) else must).append(line)
    languages = read_languages(sections, language)
    asked = [[line.text for line in lines] for lines in (must, nice)]
    return Requirements(
        must=tuple(_distinct(must)[:MAX_MUST]),
        nice=tuple(_distinct(nice)[:MAX_NICE]),
        skills=_skills(title, sections, must, nice, company, language),
        languages=tuple(languages),
        finnish=finnish_need(languages),
        years=_years(must),
        seniority=read_seniority(title),
        conditions=tuple(_conditions(sections)),
        roles=roles_in(title),
        degree=read_degree(*asked),
    )


def _lines(section: Section, following: Section | None) -> list[str]:
    """The requirement lines of a section: its list items, or its sentences without a list."""
    items = [index for index, block in enumerate(section.blocks) if block.kind == "item"]
    texts: list[str] = []
    for index, block in enumerate(section.blocks):
        text = block.text.strip()
        if not items:
            sentences = _SENTENCE.split(text) if len(text) > MAX_SENTENCES else [text]
            # The list may have a heading of its own: "We hope you see yourself in this:"
            if following and following.kind == "must" and following.blocks[0].kind == "item":
                sentences = [each for each in sentences if not _INTRODUCES.fullmatch(each)]
            texts.extend(sentences)
        elif block.kind == "item":
            texts.append(text)
        elif _is_label(text) and index < items[-1]:
            continue  # "Cloud expertise", over the next few items
        # A paragraph among the items is a requirement too. One before them usually only
        # introduces them, unless it says what's needed.
        elif len(text) <= MAX_LINE and not text.endswith(":"):
            between = items[0] < index < items[-1]
            if between or (index < items[0] and _ASKS.search(text)):
                texts.append(text)
            # After them comes "Experience with Go is a plus", among much else.
            elif index > items[-1]:
                texts.extend(filter(_says_its_a_plus, _SENTENCE.split(text)))
    return [text for text in texts if len(text) > 2 and not _NOISE.search(text)]


def _is_label(text: str) -> bool:
    return len(text) <= MAX_LABEL and text[-1] not in ".!?"


def _says_its_a_plus(sentence: str) -> bool:
    # "Coding is not required; you'll work with our engineers" asks for nothing.
    return any(not _NOT_NEEDED.search(cue.group()) for cue in _NICE_LINE.finditer(sentence))


def _asking_sentences(sections: list[Section]) -> list[str]:
    return [
        sentence
        for section in sections
        if section.kind == "other"
        for block in section.blocks
        for sentence in _SENTENCE.split(block.text)
        if _SAYS_YOU.search(sentence)
        and len(sentence) <= MAX_LINE
        and not _NOISE.search(sentence)
        and _asks_for_something(sentence)
    ]


def _asks_for_something(sentence: str) -> bool:
    alone = Section("must", "", 0, [Block("paragraph", sentence)])
    return bool(
        _ASKS.search(sentence)
        or _HAS_DONE.search(sentence)
        or find_skills(sentence)
        or read_languages([alone], None)
    )


def _optional_parts(text: str) -> list[tuple[int, int]]:
    """The parts of a must-have line that are only a plus. When one starts the line, all of it
    is."""
    text = _PREFERRED.sub(_blank, text)
    parts: list[tuple[int, int]] = []
    for brackets in list(_BRACKETS.finditer(text)):
        inside = brackets.group()
        cue = _NICE_LINE.search(inside)
        if cue is None or _ONLY_A_CUE.fullmatch(inside):
            continue
        # "(e.g. Python; C++ a plus)"
        parts.append((brackets.start() + _clause_start(inside, cue.start()), brackets.end()))
        text = text[: brackets.start()] + _blank(brackets) + text[brackets.end() :]
    if cue := _NICE_LINE.search(text):
        start = _clause_start(text, cue.start())
    elif cue := _IDEALLY.search(text):
        start = cue.start()
    else:
        return parts
    end = _CLAUSE_END.search(text, cue.end())
    return [*parts, (start, end.start() if end else len(text))]


def _blank(match: re.Match[str]) -> str:
    return " " * len(match.group())


def _is_all(parts: list[tuple[int, int]]) -> bool:
    return any(start == 0 for start, _ in parts)


def _clause_start(text: str, end: int) -> int:
    """Where the clause begins that says at `end` that something is a plus."""
    start = 0
    for mark in _CLAUSE.finditer(text, 0, end):
        clause = text[mark.end() : end].removeprefix("and ")
        # So are "Our industry - preferred" and "Go (a plus)".
        if _REFERS_BACK.fullmatch(clause) and (clause.strip() or mark[0].strip() not in {".", ";"}):
            continue
        # "Cloud platforms (AWS, Azure) are a plus" is about all of it.
        inside, bracket, _ = clause.partition(")")
        if bracket and "(" not in inside:
            continue
        # So is "Kafka, Spark and Flink are a plus", but not "Strong SQL, Go and Rust are a plus".
        in_a_list = mark[0].startswith(",") and _AND.search(clause)
        if in_a_list and not re.search(_FIRM, text[: mark.start()], re.IGNORECASE):
            continue
        start = mark.end()
    return start


def _line(text: str, language: str | None, optional_parts: list[tuple[int, int]]) -> Line:
    degree = _DEGREE.search(text) is not None
    found = [
        item
        for item in find_skills(text, language)
        if not (degree and item.skill.slug in _FIELDS_OF_STUDY)
    ]
    in_parts = [] if _is_all(optional_parts) else optional_parts
    extra = {item for item in found if any(a <= item.start < b for a, b in in_parts)}
    slugs = dict.fromkeys(item.skill.slug for item in found if item not in extra)
    # Leave out the names themselves, so the slash in "CI/CD" doesn't read as a choice.
    around = text
    for item in reversed(found):
        around = f"{around[: item.start]}\u00b7{around[item.end :]}"
    any_of = len(slugs) > 1 and _ANY_OF.search(around) is not None
    optional = dict.fromkeys(item.skill.slug for item in found if item in extra)
    return Line(
        _shorten(text), tuple(slugs), any_of, tuple(slug for slug in optional if slug not in slugs)
    )


def _shorten(text: str) -> str:
    if len(text) <= MAX_LINE:
        return text
    return text[: MAX_LINE - 1].rsplit(" ", 1)[0].rstrip(",;:") + "\u2026"


def _distinct(lines: list[Line]) -> list[Line]:
    return list({line.text.lower(): line for line in reversed(lines)}.values())[::-1]


def _skills(
    title: str,
    sections: list[Section],
    must: list[Line],
    nice: list[Line],
    company: str,
    language: str | None,
) -> dict[str, SkillNeed]:
    skills: dict[str, SkillNeed] = {}

    def add(slugs: list[str], need: SkillNeed) -> None:
        for slug in slugs:
            skills.setdefault(slug, need)

    add(title_skills(title), "must")
    add([found.skill.slug for found in find_skills(title, language, title=True)], "must")
    for line in must:
        add(list(line.skills), "must")
    for line in [*must, *nice]:
        add([*line.skills, *line.optional], "nice")
    # Grafana Labs mentions Grafana in every paragraph; that says little about the job.
    own = {slugify(company), slugify(company.split(" ")[0])} if company else set()
    for section in sections:
        if section.kind in ("stack", "duties"):
            for block in section.blocks:
                slugs = [found.skill.slug for found in find_skills(block.text, language)]
                add([slug for slug in slugs if slug not in own], "mentioned")
    return skills


def title_skills(title: str) -> list[str]:
    """What a job title says someone can do: a data engineer knows data engineering."""
    return [slug for pattern, slug in _TITLE_SKILLS if pattern.search(title)]


def _years(lines: list[Line]) -> int | None:
    """The most experience any must-have asks for."""
    return max((years for line in lines if (years := years_in(line.text))), default=None)


def years_in(text: str) -> int | None:
    """The years of experience a line asks for, reading "3-5 years" as 3."""
    found: list[int] = []
    for match in _YEARS.finditer(text):
        if match["before"] or match["after"]:
            continue
        low = (match["english"] or match["other"]).lower()
        years = _ENGLISH_NUMBERS.get(low) or _OTHER_NUMBERS.get(low) or int(low)
        if 0 < years <= 20:
            found.append(years)
    return max(found, default=None)


def read_seniority(title: str) -> Seniority | None:
    for seniority, pattern in _SENIORITY:
        if pattern.search(title):
            return seniority
    return None


def _conditions(sections: list[Section]) -> list[Condition]:
    found: dict[ConditionKind, Condition] = {}
    for section in sections:
        blocks = [Block("heading", section.heading), *section.blocks]
        for block in blocks:
            if not _WORTH_A_LOOK.search(block.text):
                continue
            for sentence in _SENTENCE.split(block.text):
                kind = _condition(sentence, section.kind)
                if kind and kind not in found:
                    found[kind] = Condition(kind, _shorten(sentence.strip()))
    if "no_support" in found:
        found.pop("support", None)
    return list(found.values())


def _condition(sentence: str, section: SectionKind) -> ConditionKind | None:
    if _CITIZENSHIP.search(sentence):
        return "citizenship"
    if _NO_SUPPORT.search(sentence):
        return "no_support"
    if _ABOUT_THE_WORK.search(sentence):
        return None
    if _RIGHT_TO_WORK.search(sentence) and not re.search(r"\bsupport\b", sentence, re.I):
        return "right_to_work"
    if _SUPPORT_OFFERED.search(sentence):
        return "support"
    if _CLEARANCE.search(sentence):
        return "clearance"
    if section == "must" and _CITIZENS_ONLY.search(sentence) and not _NICE_LINE.search(sentence):
        return "citizenship"
    return None
