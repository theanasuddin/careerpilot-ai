"""Which employer an ad is from, when nothing says so but the ad's own words.

An employer's name keeps coming back, and it stands in the same few places: "About Kaarnavene",
"At Kaarnavene, we", "Kaarnavene is looking for", "Haemme Kaarnaveneelle", "jobs@kaarnavene.fi".
Each of those is worth something, and a name that doesn't get enough together is left for the
person to type in.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterator

from landswell.ads.someone import ends_in_someone
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.reading.roles import roles_in
from landswell.reading.skills import skill_named
from landswell.sources.locations import place
from landswell.sources.text import fold

ENOUGH = 5.0
# A name that an ad says so often is about more than a tool or a customer.
OFTEN = 4
# How far the first has to be ahead of the second.
AHEAD = 1.3

LEGAL_FORM = (
    r"(?:Oyj|Oy|Ab|AB|Abp|Ltd\.?|Limited|Inc\.?|GmbH|AG|LLC|PLC|plc|ApS|A/S|AS|ASA|B\.?V\.?|"
    r"N\.?V\.?|S\.?A\.?|SE|SAS|S\.?r\.?l\.?|SpA|OÜ|UAB|SIA|Sp\. z o\.o\.|ry|rf|Corp\.?)"
)
_GAP = "[ \u00a0]"
_WORD = r"(?:[A-ZÄÖÅÜÉØÆŌŠŽ0-9][\w&+'\u2019-]{0,60}(?:\.(?:io|ai|com|fi|dev))?|[a-z]+[A-Z0-9][\w]*)"
_JOINED = rf"(?:{_GAP}(?:&|of|and|for|the|de|och|ja)(?={_GAP}[A-ZÄÖÅ]))?"
_NAME = rf"(?P<name>{_WORD}(?:{_JOINED}{_GAP}{_WORD}){{0,4}}?)"
_LONG_NAME = rf"(?P<name>{_WORD}(?:{_JOINED}{_GAP}{_WORD}){{0,4}})"

# Where names stand, and what each place is worth.
_PLACES: tuple[tuple[float, re.Pattern[str]], ...] = tuple(
    (worth, re.compile(pattern, flags))
    for worth, pattern, flags in (
        # A line of its own
        (4, rf"^[^\w\n]*+(?:About|Om|Über|Why(?: join| work (?:at|for|with))?|Life at|Working at|"
            rf"Welcome to|Join|Get to know|Meet|Who is|What is|Miksi) {_LONG_NAME}[?!.:]?\W*$",
         re.MULTILINE),
        (4, rf"\b{_NAME} (?:is|are) (?:now |currently |looking to )?(?:looking|hiring|seeking|"
            r"searching|recruiting|growing|expanding)\b", 0),
        (4, rf"\b{_NAME} (?:etsii|hakee|rekrytoi|söker|sucht|søger|søker|zoekt|recrute|busca)\b",
         0),
        (3, rf"(?:^|[.!?\n] ?)(?:At|Hos|Bei|På|Chez|Bij) {_LONG_NAME}(?:,| we\b| vi\b| you\b|"
            r" our\b| arbeiten| erwartet| är| jobbar| får)", re.MULTILINE),
        (3, rf"\b(?:[Ww]e at|[Hh]ere at|[Ww]orking (?:at|for|with)|[Ll]ife at|[Cc]areer at|"
            rf"[Jj]obs? at|[Ww]elcome to|[Pp]art of|[Vv]i på|[Vv]i hos|[Mm]e) {_NAME}"
            r"(?=[,.!?:;\n]|\s[a-zäöå])", 0),
        (3, rf"(?:^|\n){_LONG_NAME} (?:is|on|är|er|ist|was|helps|provides|builds|develops|enables|"
            r"offers|designs|makes|creates|delivers|operates|powers) ", re.MULTILINE),
        (2, rf"\b[Jj]oin(?:ing)?(?: us at| the)? {_NAME}(?: [Tt]eam)?(?=[,.!?:;\n]|\s[a-zäöå])", 0),
        (3, rf"\b{_NAME}\s{LEGAL_FORM}(?![\w])", 0),
        # Finnish endings after a colon: "IQM:llä"
        (2, rf"\b{_NAME}:(?:ll[aäe]|ss[aä]|st[aä]|lt[aä]|n|[aä]|een|iin|hun)\b", 0),
        (1.5, rf"\b{_NAME}['\u2019]s (?:mission|team|vision|products?|platform|culture|customers|"
              r"growth|values|goal|office|people|success|technology|story)\b", 0),
    )
)  # fmt: skip
# After a small letter or a comma, so not because it's the first word.
_IN_A_SENTENCE = re.compile(rf"(?<=[a-zäöå,] ){_LONG_NAME}")
_DOMAIN = re.compile(
    r"(?:@|https?://|\bwww\.)(?:[\w-]+\.)*?([\w-]{3,})\.(?:co\.uk|com|fi|se|no|dk|de|io|ai|eu|net|"
    r"org|co|dev|app|tech|ee|nl|fr|ch|at|gg|health|energy|games|studio|cloud)\b",
    re.IGNORECASE,
)
_OTHER_SITES = {
    *("linkedin", "facebook", "instagram", "twitter", "youtube", "tiktok", "github", "medium"),
    *("google", "microsoft", "apple", "glassdoor", "indeed", "duunitori", "jobteaser", "jobly"),
    *("greenhouse", "lever", "ashbyhq", "teamtailor", "recruitee", "workable", "myworkdayjobs"),
    *("smartrecruiters", "personio", "bamboohr", "talentadore", "recruiter", "example", "gmail"),
    *("webropol", "typeform", "calendly", "spotify", "vimeo", "wikipedia", "europa", "bit"),
    *("oikotie", "monster", "kuntarekry", "valtiolle", "laura", "rekrytointi", "thehub", "x"),
    # Where many employers have their ads
    *("academicpositions", "adzuna", "arbeitnow", "arbeitsagentur", "arbetsformedlingen"),
    *("careerjet", "cvkeskus", "cvonline", "englishjobs", "eurojobs", "euraxess", "finn"),
    *("himalayas", "infojobs", "irishjobs", "jobbnorge", "jobbsafari", "jobcrawls", "jobindex"),
    *("jobsinhelsinki", "jobrapido", "jooble", "justjoin", "nofluffjobs", "pracuj", "remoteok"),
    *("remotive", "stepstone", "talent", "totaljobs", "tyomarkkinatori", "welcometothejungle"),
    *("wellfound", "weworkremotely", "workinfinland", "xing", "ycombinator"),
}
# Words with a capital letter that are nobody's name.
_NOT_NAMES = set(
    """
    us you we i the this that these those our your my it its they he she who what why how where
    when all any some one two three four five six seven eight nine ten there here
    role job jobs position positions team teams company companies office offices work life career
    careers culture people mission vision values benefits perks salary compensation requirements
    responsibilities qualifications skills experience education about more join apply application
    applications interview process opportunity opportunities location locations remote hybrid
    engineering product products design data software platform technology tech ai ml it hr sales
    marketing finance legal operations security research science business customer customers
    english finnish swedish german europe european nordic nordics eu eea emea uk usa us
    monday tuesday wednesday thursday friday saturday sunday january february march april may june
    july august september october november december summer winter spring fall today tomorrow
    bachelor master masters phd bsc msc degree university school
    senior junior lead staff principal head manager director engineer developer
    me sinä sinun meidän hän he tämä nämä työ tehtävä tehtävän rooli roolissa tarjoamme etsimme
    haemme toivomme odotamme arvostamme hakemus hakuaika lisätietoja yhteystiedot suomi suomen
    vi du din dina vår våra om jobbet rollen tjänsten
    wir du sie ihr ihre dein deine unser unsere das die der über
    det den detta denna här hur vad när som för att alla både dessutom dette her hvad hvis hvor når
    es dies diese dieses wenn ob was wie als mit bei auf se kun jos kaikki sekä lisäksi olet
    working being having if as in on at for to from with by of is are be do can will not no yes
    you\'ll we\'re we\'ll it\'s while since once because so then now new great good every each both
    please note equal opportunity employer candidate candidates applicant applicants
    become hire hiring looking welcome learn read see find discover
    full-time part-time full part time
    covid gdpr cv ote b2b b2c saas ceo cto coo cfo vp svp r&d
    """.split()  # noqa: SIM905
) | {fold(name) for name in LANGUAGE_NAMES.values()}


def employer_in(text: str, *, hints: Collection[str] = ()) -> str | None:
    """The employer an ad talks about, or None when that isn't clear. `hints` are other names it
    may have, such as the one of the site it's on."""
    scores: dict[str, float] = defaultdict(float)
    spelled: dict[str, Counter[str]] = defaultdict(Counter)

    def add(name: str, worth: float) -> None:
        if key := key_of(name):
            scores[key] += worth
            spelled[key][name] += 1

    for worth, pattern in _PLACES:
        # The same line ten times isn't ten times as sure.
        for name, times in Counter(_names(pattern, text)).items():
            add(name, worth * (1 + 0.25 * min(times - 1, 4)))
    for name, times in Counter(_names(_IN_A_SENTENCE, text)).items():
        if times >= OFTEN and not skill_named(key_of(name)):
            add(name, 1)
    letters = f" {fold(text)} "
    for hint in hints:
        # In the title of the page, and more than once in the ad.
        if (name := clean_name(hint)) and letters.count(f" {key_of(name)} ") >= 2:
            add(name, 1)
    if not scores:
        return None
    labels = _sites_in(text)
    known = {key_of(hint) for hint in hints} - {""}
    for key in scores:
        often = letters.count(f" {key} ")
        scores[key] += min(often, 2 * OFTEN) * 0.5
        joined = key.replace(" ", "")
        if any(_same_name(joined, label) for label in labels):
            scores[key] += 4
        if key in known:
            scores[key] += 4
        # "Kubernetes is a plus" is about a tool, unless the ad names it all the time.
        if often < 2 * OFTEN and skill_named(key) and not (key in known or joined in labels):
            scores[key] -= 3
    # "Tuuli" and "Tuuli Energy" are one employer, so what's found for one counts for the other.
    together = {
        key: score + sum(more / 2 for other, more in scores.items() if _longer(other, key))
        for key, score in scores.items()
    }
    best = max(together, key=lambda key: together[key])
    others = [score for key, score in scores.items() if key != best and not _related(key, best)]
    if together[best] < ENOUGH or together[best] < max(others, default=0) * AHEAD:
        return None
    longer = [key for key in scores if _longer(key, best) and scores[key] >= scores[best] / 2]
    best = max(longer, key=lambda key: scores[key], default=best)
    return spelled[best].most_common(1)[0][0]


def _sites_in(text: str) -> set[str]:
    """What's in the web and email addresses of an ad: `kaarnavene` for jobs@kaarnavene.fi."""
    found = {match[1].lower() for match in _DOMAIN.finditer(text)}
    return {label.replace("-", "") for label in found if label not in _OTHER_SITES}


def has_a_site_in(text: str, name: str) -> bool:
    """Whether the ad has a web or email address with this name."""
    joined = key_of(name).replace(" ", "")
    return any(_same_name(joined, label) for label in _sites_in(text))


def owner_of(site: str, names: Collection[str]) -> str | None:
    """Whose site it is, when one of the names in the title of its page is in its address too:
    "Backend Developer | Kaarnavene Labs" on careers.kaarnavene.fi."""
    labels = [label.replace("-", "") for label in site.lower().split(".")[:-1]]
    for name in names:
        known = clean_name(name)
        joined = key_of(known).replace(" ", "") if known else ""
        if len(joined) < 3 or joined in _OTHER_SITES:
            continue
        if any(_same_name(joined, label) for label in labels if label not in _OTHER_SITES):
            return known
    return None


def _same_name(name: str, label: str) -> bool:
    """`tuuli` and `tuulicareers`, `kaarnavenelabs` and `kaarnavene`."""
    shorter, longer = sorted((name, label), key=len)
    return len(shorter) >= 3 and longer.startswith(shorter) and len(longer) - len(shorter) <= 8


def _longer(one: str, other: str) -> bool:
    """`tuuli energy` and `tuuli`"""
    return one.startswith(f"{other} ")


def _related(one: str, other: str) -> bool:
    return _longer(one, other) or _longer(other, one)


def _names(pattern: re.Pattern[str], text: str) -> Iterator[str]:
    for found in pattern.finditer(text):
        if name := clean_name(found["name"]):
            yield name


def clean_name(said: str) -> str | None:
    """A name without what doesn't belong to it, or None when it isn't one."""
    name = re.sub(r"['\u2019]s$", "", " ".join(said.split())).strip(" ,.:;!?")
    words = name.split()
    while words and fold(words[0]) in ("at", "the", "join", "about", "why", "and", "but", "as"):
        words.pop(0)
    if not words or len(name) > 60:
        return None
    name = " ".join(words)
    folded = fold(name)
    # "Business, Sales & Marketing" is a department.
    letters = [each for word in words if (each := fold(word))]
    if len(folded) < 2 or folded.isdigit() or all(word in _NOT_NAMES for word in letters):
        return None
    if fold(words[0]) in _NOT_NAMES and len(words) == 1:
        return None
    found = place([name])
    if (found.countries or found.regions) and not found.unread:
        return None
    # "Senior Backend Developer" is nobody's name. "Pikkulokki Logistics" can be one.
    return None if ends_in_someone(name) and roles_in(name) else name


_LEGAL = re.compile(rf"\s{LEGAL_FORM}$")


def without_legal_form(name: str) -> str:
    return _LEGAL.sub("", name).strip(" ,") or name


def key_of(name: str) -> str:
    return fold(without_legal_form(name))
