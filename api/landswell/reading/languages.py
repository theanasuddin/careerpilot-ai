"""Which human languages an ad asks for, and how firmly.

Every sentence that names a language is read on its own. "Fluent English; Finnish is a
plus" gives English as required and Finnish as a plus. "The Finnish market" and "German
employment law" give nothing, because the name describes something else.
"""

import itertools
import re
from dataclasses import dataclass
from typing import Literal

from landswell.reading.blocks import Section, SectionKind

Need = Literal["required", "plus", "not_required", "implied"]
FinnishNeed = Literal["required", "likely", "plus", "not_required", "not_mentioned"]

# "Another Nordic language" and the like.
OTHER = "other"
MAX_EVIDENCE = 240
# "Finnish is a plus" says it right away. Further off, the cue is about something else.
MAX_CUE_DISTANCE = 60

# How each language is written in ads. English first, then the ad languages we meet most:
# Finnish, Swedish, Danish and Norwegian, German, Dutch, French, Spanish, Italian. Names
# are matched with their case, because Finnish "Suomea" is the country and "suomea" the
# language, and English "polish" is a verb.
_NAMES: dict[str, str] = {
    "en": r"English|[Ee]nglanti|englannin|englantia|englanniksi|[Ee]nglannilla|[Ee]ngelska|"
    r"[Ee]ngelsk|"
    r"Englisch|Engels|anglais|inglés|inglese",
    "fi": r"Finnish|suomi|suomen|suomea|suomeksi|suomella|[Ff]inska|[Ff]insk|Finnisch|Fins",
    "sv": r"Swedish|ruotsi|ruotsin|ruotsia|ruotsiksi|[Ss]venska|[Ss]vensk|Schwedisch|Zweeds",
    "da": r"Danish|tanska|tanskan|tanskaa|tanskaksi|[Dd]anska|[Dd]ansk|Dänisch|Deens",
    "no": r"Norwegian|norja|norjan|norjaa|norjaksi|[Nn]orska|[Nn]orsk|Norwegisch|Noors",
    "is": r"Icelandic",
    "de": r"German|saksa|saksan|saksaa|saksaksi|[Tt]yska|[Tt]ysk|Deutsch|Duits|allemand|alemán|"
    r"tedesco",
    "nl": r"Dutch|Flemish|[Hh]olländska|[Hh]ollandsk|Niederländisch|Nederlands|néerlandais",
    "fr": r"French|ranska|ranskan|ranskaa|ranskaksi|[Ff]ranska|[Ff]ransk|Französisch|Frans|"
    r"français|francés|francese",
    "es": r"Spanish|espanja|espanjan|espanjaa|espanjaksi|[Ss]panska|[Ss]pansk|Spanisch|Spaans|"
    r"espagnol|español|spagnolo",
    "it": r"Italian|italia|italian|italiaa|italiaksi|[Ii]talienska|[Ii]taliensk|Italienisch|"
    r"italiano",
    "pt": r"Portuguese|Portugiesisch",
    "pl": r"Polish(?!, polish)|puola|puolan|puolaa|[Pp]olska|[Pp]olsk|Polnisch|Pools",
    "et": r"Estonian|viro|viron|viroa|viroksi|eesti",
    "lv": r"Latvian",
    "lt": r"Lithuanian",
    "ru": r"Russian|venäjä|venäjän|venäjää",
    "uk": r"Ukrainian",
    "cs": r"Czech",
    "sk": r"Slovak|Slovakian",
    "hu": r"Hungarian",
    "ro": r"Romanian",
    "bg": r"Bulgarian",
    "hr": r"Croatian",
    "sr": r"Serbian",
    "sl": r"Slovenian|Slovene",
    "el": r"Greek",
    "tr": r"Turkish",
    "ar": r"Arabic",
    "he": r"Hebrew",
    "ja": r"Japanese",
    "ko": r"Korean",
    "zh": r"Chinese|Mandarin|Cantonese",
    "hi": r"Hindi",
    "mt": r"Maltese",
    "ka": r"Georgian",
    "az": r"Azerbaijani|Azeri",
    "kk": r"Kazakh",
    "sq": r"Albanian",
    "ca": r"Catalan",
    OTHER: r"(?:(?:an)?other|a second|(?:one|any) of the|any) (?:(?:major|local|relevant) )?"
    r"(?:[A-Z][A-Za-z]+ )?languages?(?! model|,? (?:such as|like|including|e\.g)| \()",
}
# "Suomen" is Finland's, unless it's "Suomen kieli".
_FINNISH_GENITIVES = {
    "en": "Englannin", "fi": "Suomen", "sv": "Ruotsin", "da": "Tanskan", "no": "Norjan",
    "de": "Saksan", "fr": "Ranskan", "es": "Espanjan", "et": "Viron", "ru": "Venäjän",
}  # fmt: skip
_CODE_BY_GROUP = {f"l{index}": code for index, code in enumerate(_NAMES)}
_NAME = re.compile(
    r"(?<![\w-])(?:"
    + "|".join(
        f"(?P<l{index}>{names}"
        + (rf"|{genitive}(?= kiel)" if (genitive := _FINNISH_GENITIVES.get(code)) else "")
        + ")"
        for index, (code, names) in enumerate(_NAMES.items())
    )
    + r")(?=kenntnisse|sprachig|talende|talande|kielinen|kieliset|\b)"
)

# What may stand between two names of one group: "English and/or Finnish", "Danish, Finnish
# or Swedish", "both written and spoken English and fluent Finnish" is two groups.
_AND = r"and|&|\+|sekä|että|ja|och|og|samt|und|sowie|en|et|y|e"
_OR = r"or|/|tai|eller|oder|of|ou|o"
_LINK = re.compile(
    rf"\s*+(?:language\s*+)?(?:\((?:[^()]{{0,20}})\)\s*+)?(?:"
    rf"(?P<or>(?:,\s*+)?(?:and\s?/\s?or|{_OR})\s)|(?P<slash>/)|"
    rf"(?P<and>(?:,\s*+)?(?:as well as|{_AND})\s)|(?P<comma>,)|(?P<hyphen>-\s?(?:und|och|og)\s)"
    rf")\s*+(?:in |on |either |the |på |i |in der )?$"
)

# Right after a name, these words mean it isn't the language that's asked for.
_AFTER_OK = re.compile(
    r"^(?:$|kenntnisse|sprachig|kieli|[\s)]*[.,;:!?)(\[|/+&\u2013\u2014]|\s+-|\s*(?:"
    r"-(?i:speak\w*|language|level|skills|native|und|och|og)|"
    r"languages?|language-|skills?|speak\w*|proficien\w+|fluen\w+|communicat\w+|writ\w+|"
    r"spoken|verbal\w*|oral|and|or|both|is|are|as|at|for|to|in|on|with|will|would|can|helps?|"
    r"prefer\w*|required?|requirement|mandatory|essential|necessary|needed|consider\w*|level|"
    r"native\w*|well|including|plus|not|isn|bonus|optional|when|while|because|since|so|that|"
    r"along\w*|together|though|but|who|you|your|during|daily|"
    r"abilit\w+|knowledge|if|a|an|by|within|across|from|desired|desirable|advantag\w*|"
    r"serving|used|abilities|competenc\w+|mother|both|[A-C][12]\b|"
    r"kiel\w*|taito\w*|on|ovat|sujuva\w*|katsotaan|plussa\w*|riittä\w+|"
    r"är|och|eller|i|tal|på|samt|både|språk\w*|som|krävs|meriterande|flytande|"
    r"er|og|både|sprog|skriftligt|mundtligt|"
    r"und|oder|sowie|sind|ist|auf|sprache|fließend|verhandlungssicher\w*|mindestens|von|für|"
    r"is|zijn|niveau|taal|est|langue"
    r")\b)"
)
_NOT_A_LANGUAGE = re.compile(
    r"^\s*(?:and|or|&|,)\s+(?:EU|US|UK|USA|European|Nordic|international|global|local|"
    r"national|regional|NATO)\b(?! languages?)|"
    r"^[\s-]*(?i:(?:speak\w*|language)[\s-]+(?:\w+\s+)?(?:markets?|customers?|clients?|"
    r"countr\w+|regions?|audiences?|communit\w+|areas?|world|territor\w+|content|version|"
    r"accounts|prospects|users|websites?|materials?|media|teams?|legal|work))\b|"
    r"^[\s-]*(?:and|or|&)\s+[a-z]+[\s-](?:law|market|regulat\w+|authorit\w+|customers)\b"
)

# "We work in English". What follows has to be a language, so "in Finnish healthcare" isn't one.
_WORKS_IN = r"\b(?:we|you|team|everyone|company|office) (?:\w+ )?works? in (?:both )?(?=[A-Z])"
# Something in the sentence has to be about knowing a language.
_ABILITY = re.compile(
    r"fluen|proficien|\bnative|bilingual|mother tongue|\bspeak|\bspoken|\bwritten|\bverbal|"
    r"\boral\b|languages?\b|\bskills?\b|command of|communicat|\bmaster|conversational|"
    r"\bis (?:enough|sufficient)\b|"
    r"\b[ABC][12]\b|knowledge of|\blevel\b|working english|business english|"
    rf"{_WORKS_IN}|"
    r"(?:strong|excellent|good|solid|great|perfect|basic|advanced|professional)\s+"
    r"(?:\w+\s+)?[A-Z][a-z]+|"
    r"sujuva|kielitai|kielen|kommunikoi|puhut|kirjoitat|viesti|\btaito|taidot|taitoja|pärjää|"
    r"\briittää|"
    r"flytande|\btalar\b|\bskriver\b|\btal\b|\bskrift\b|kunskaper|kommunicera|obehindrat|"
    r"språk|flydende|\btaler\b|kommuniker|sprog|mundtlig|skriftlig|"
    r"fließend|kenntnisse|verhandlungssicher|muttersprach|sprach|in wort|"
    r"vloeiend|beheers|courant|maîtrise|parlé|fluid|dominio|padronanza",
    re.IGNORECASE,
)
# Outside the requirements, only these count: an intro may well mention "40+ languages,
# including Greek and Hindi".
_CLEAR_ABILITY = re.compile(
    r"fluen|proficien|\bspeak|\bnative[- ](?:level|speak)|mother tongue|command of|skills in|"
    r"language skills|communicat\w* (?:[\w-]+ ){0,4}in |"
    r"(?:working|only|company|office|official|corporate|common) language|"
    r"\bis (?:enough|sufficient)\b|"
    rf"{_WORKS_IN}|"
    r"sujuva|kielitai|kielen tai|kommunikoi|puhut|pärjää|\briittää|flytande|kommunicera|"
    r"behärska|flydende|"
    r"kommuniker|sproglig|fließend|kenntnisse|verhandlungssicher|vloeiend|maîtrise",
    re.IGNORECASE,
)
# "Bindings for Python and other languages" is about another kind of language.
_PROGRAMMING = re.compile(
    r"\b(?:program\w*|coding|code|script\w*|framework\w*|Python|Java|JavaScript|TypeScript|Go|"
    r"Rust|Ruby|PHP|SQL)\b|C\+\+|C#"
)
_PLUS_AFTER = re.compile(
    r"\bplus\b(?! if)|\badvantage|\bbonus\b|\basset\b|\bbeneficial\b|\bhelps?\b|\bhelpful\b|"
    r"\bprefer(?:red|able|ably)?\b(?! if)|\bdesir(?:ed|able)\b|\bnice to have\b|\bappreciated\b|"
    r"\boptional\b|\bmerit\b|\bvalued\b|\bwelcome\b|\buseful\b|"
    r"\beduksi\b|\bhyödyksi\b|\betua\b|\bplussa\w*|\betu\b|\bmeriterande\b|\bfördel\b|"
    r"\bfordel\b|"
    r"von vorteil|wünschenswert|\bun plus\b|\bpré\b",
    re.IGNORECASE,
)
_PLUS_BEFORE = re.compile(
    r"(?:\bif you (?:also|already|happen to) (?:speak|know|understand)\b[^.;]{0,30}|"
    r"\b(?:preferably|preferable if|ideally|(?:bonus|a plus|advantage)(?: points)? if|"
    r"nice to have|mieluiten|gärna|helst|idealerweise)\b[^.;]{0,60}|"
    r"^\W*(?:helpful|nice to have|bonus|preferred|optional|desirable|a plus)\b[^.;:)]{0,30}[:)].*|"
    r"\b(?:plus|advantage|bonus), as (?:is|are)\b[^.;]{0,30}|"
    r"\b(?:additional|other|further|extra) languages?\b[^.;]{0,30}|"
    r"\b(?:some|several|certain|a few|jotkin|osa|useat|monet|vissa|flera|nogle)\b[^.;]{0,60}"
    r"\b(?:requires?|need|edellyttä\w+|vaati\w+|kräver|kræver)\b[^.;]{0,40})$",
    re.IGNORECASE,
)
_NOT_REQUIRED_BEFORE = re.compile(
    r"\b(?:no|without)\s+(?:need for |need to (?:speak|know) |knowledge of )?(?:\w+\s+)?$|"
    r"\b(?:do|does)(?: not|n['\u2019]t)\s+(?:need|require|have|expect)\b[^.;,]{0,25}$",
    re.IGNORECASE,
)
_NOT_REQUIRED = re.compile(
    r"\b(?:not|n[o']t|no|isn['\u2019]t|without)\b[^.;,]{0,25}\b(?:requir\w+|need\w*|necessary|"
    r"mandatory|must|prerequisite|expected)\b|"
    # "We speak Finnish at lunch, but you don't need it"
    r"\b(?:do|does|will|won)(?: not|n?['\u2019]t) (?:need|require|expect) (?:it|that|to)\b|"
    r"\b(?:manage|get by|do (?:fine|well)) without (?:it|that)\b|"
    r"ei (?:ole |)(?:vaadi|edellyt|pakolli|tarvi)\w*|"
    r"\binget krav\b|\bikke (?:et )?krav\b|nicht (?:erforderlich|notwendig)",
    re.IGNORECASE,
)
_REQUIRED_AFTER = re.compile(
    r"\brequir(?:ed|ement)\b|\bmandatory\b|\bmust\b|\bessential\b|\bnecessary\b|\bneeded\b|"
    r"\bis (?:enough|sufficient)\b|\bis the only language\b|"
    r"\bkrävs\b|\bkræves\b|\berforderlich\b|\bvaaditaan\b|\bedellytetään\b",
    re.IGNORECASE,
)
_REQUIRED_BEFORE = re.compile(
    r"\b(?:requires?|must (?:be|have|speak)|you need|you ll need|need to (?:be|speak|have)|"
    r"edellyt\w+|vaadi\w*|vaatii|kräver|kræver|erfordert)\b[^.;]{0,50}$",
    re.IGNORECASE,
)
# "Languages: English" and "Spanish, for working with suppliers" open with the name.
_OPENS = re.compile(r"^\W*(?:languages?|kielitaito|språk|sprog|sprachen)?\W*$", re.IGNORECASE)
_CLAUSE_END = re.compile(r";|\.\s|,(?=\s(?:with|as|because|and|so|while)\b)|\band (?=prefer)")
# "At home in a customer's meeting room, in both Finnish and English"
_IN = re.compile(r"\bin (?:both |either )?$")
# "Please apply in English. It's our company language" is one thought.
_SPLIT = re.compile(
    r"(?<=[.!?;])\s+(?!It(?:['\u2019]s| is) our \w+ language)|"
    r"(?<=[a-zäöå)][.!?;])(?=[A-ZÄÖÅ])|\s+\|\s+|\n+"
)


@dataclass(frozen=True)
class LanguageNeed:
    # More than one code means any of them will do: "French or German".
    codes: tuple[str, ...]
    need: Need
    evidence: str


@dataclass(frozen=True)
class _Group:
    options: list[tuple[str, ...]]
    start: int
    end: int


def read_languages(sections: list[Section], ad_language: str | None) -> list[LanguageNeed]:
    """The languages an ad asks for, firmest first."""
    found: list[LanguageNeed] = []
    for section in sections:
        for block in section.blocks:
            for sentence in _SPLIT.split(block.text):
                found.extend(_read_sentence(sentence.strip(), section.kind))
    needs = _merge(found)
    named = {code for need in needs for code in need.codes}
    if ad_language and ad_language != "en" and ad_language not in named:
        needs.append(LanguageNeed((ad_language,), "implied", ""))
    return needs


def finnish_need(needs: list[LanguageNeed]) -> FinnishNeed:
    for need in needs:
        if "fi" in need.codes:
            return "likely" if need.need == "implied" else need.need
    return "not_mentioned"


def _read_sentence(sentence: str, section: SectionKind) -> list[LanguageNeed]:
    groups = _groups(sentence)
    if not groups:
        return []
    asked = section in ("must", "nice")
    clear = asked or _CLEAR_ABILITY.search(sentence) is not None
    about_ability = clear and _ABILITY.search(sentence) is not None
    start = sentence[: groups[0].start]
    names_it = asked and (_OPENS.match(start) or _IN.search(start)) is not None
    stated: list[LanguageNeed] = []
    assumed: list[LanguageNeed] = []
    for index, group in enumerate(groups):
        before = sentence[groups[index - 1].end if index else 0 : group.start]
        after = sentence[group.end : groups[index + 1].start if index + 1 < len(groups) else None]
        need = _need(before, after, section) if clear else None
        if need:
            stated += [LanguageNeed(codes, need, _trim(sentence)) for codes in group.options]
        elif about_ability or names_it:
            default: Need = "plus" if section == "nice" else "required"
            assumed += [LanguageNeed(codes, default, _trim(sentence)) for codes in group.options]
    # "Finnish is a plus, as some projects are run in Finnish" says it once, not twice.
    settled = {code for need in stated for code in need.codes}
    return stated + [need for need in assumed if not settled & set(need.codes)]


def _need(before: str, after: str, section: SectionKind) -> Need | None:
    """What the words around a group say. Words after it count up to the next clause."""
    clause = _CLAUSE_END.split(after, maxsplit=1)[0][:MAX_CUE_DISTANCE]
    if _PLUS_BEFORE.search(before) or _PLUS_AFTER.search(clause):
        return "plus"
    if _NOT_REQUIRED.search(clause) or _NOT_REQUIRED_BEFORE.search(before):
        return "not_required"
    if _REQUIRED_BEFORE.search(before) or (_REQUIRED_AFTER.search(clause) and section != "nice"):
        return "required"
    return None


def _groups(sentence: str) -> list[_Group]:
    """Names joined by commas, slashes, "and" or "or", each split into what's asked for."""
    names = [
        (match, _CODE_BY_GROUP[match.lastgroup])
        for match in _NAME.finditer(sentence)
        if match.lastgroup
    ]
    links = [
        _LINK.fullmatch(sentence[name.end() : following.start()])
        for (name, _), (following, _) in itertools.pairwise(names)
    ]
    # A comma belongs to a list only when an "and" or "or" follows it: "Danish, Finnish or
    # Swedish". On its own it starts a new clause: "English, German is a plus".
    joins: list[str | None] = [None] * len(links)
    for index in range(len(links) - 1, -1, -1):
        link = links[index]
        if link is None:
            continue
        kind = link.lastgroup
        if kind == "comma":
            joins[index] = joins[index + 1] if index + 1 < len(joins) else None
            if joins[index] is None and index and _is_comma(links[index - 1]):
                joins[index] = "and"  # "Czech, Slovak, Hungarian" is a list all the same.
        elif kind == "or" and link.group().startswith(","):
            joins[index] = "or else"
        else:
            joins[index] = "or" if kind in ("or", "slash") else "and"
    groups: list[_Group] = []
    start = 0
    for index in range(len(names)):
        if index < len(joins) and joins[index]:
            continue
        chain = names[start : index + 1]
        rest = sentence[names[index][0].end() :]
        if names[index][1] == OTHER:
            is_language = _PROGRAMMING.search(sentence) is None
        else:
            is_language = _AFTER_OK.match(rest) and not _NOT_A_LANGUAGE.match(rest)
        if is_language:
            options = _options([code for _, code in chain], joins[start:index])
            groups.append(_Group(options, chain[0][0].start(), chain[-1][0].end()))
        start = index + 1
    return groups


def _is_comma(link: re.Match[str] | None) -> bool:
    return link is not None and link.lastgroup == "comma"


def _options(chain: list[str], joins: list[str | None]) -> list[tuple[str, ...]]:
    """ "Finnish, English and Swedish" is three needs; "French or German" is one, with a choice."""
    sides: list[list[list[str]]] = [[[chain[0]]]]
    for code, join in zip(chain[1:], joins, strict=True):
        if join == "and":
            sides[-1].append([code])
        elif join == "or else" and "and" in joins:
            sides.append([[code]])
        else:
            sides[-1][-1].append(code)
    if len(sides) == 1:
        return [tuple(dict.fromkeys(term)) for term in sides[0]]
    # "Dutch and English, or French and English": English either way, plus one of the others.
    flat = [[code for term in side for code in term] for side in sides]
    shared = [code for code in flat[0] if all(code in side for side in flat[1:])]
    choice = tuple(dict.fromkeys(code for side in flat for code in side if code not in shared))
    return [(code,) for code in shared] + ([choice] if choice else [])


def _merge(found: list[LanguageNeed]) -> list[LanguageNeed]:
    """One entry per language or choice, keeping the firmest statement."""
    rank = {"required": 0, "plus": 1, "not_required": 2, "implied": 3}
    kept: list[LanguageNeed] = []
    for need in sorted(found, key=lambda item: rank[item.need]):
        if not any(set(other.codes) <= set(need.codes) for other in kept):
            kept.append(need)
    return kept


def _trim(sentence: str) -> str:
    text = sentence.strip(" -\u2013\u2022*")
    return text if len(text) <= MAX_EVIDENCE else text[: MAX_EVIDENCE - 1].rstrip() + "\u2026"
