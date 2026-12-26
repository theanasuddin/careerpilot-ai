"""Which documents an ad asks for, in its own words.

Of 1,403 ads that we looked at, nearly all want a CV and nothing else by name. The words for the
rest have other meanings there: a product portfolio, clear recommendations, a certification that
comes with the job. So a word only counts where the sentence is about applying.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal, get_args

from landswell.cv.wording import PaperLanguage
from landswell.letters.text import sentences_of

Wanted = Literal[
    "cv", "letter", "work_sample", "transcript", "diploma", "work_certificate", "certificate",
    "reference",
]  # fmt: skip

_WORDS: dict[Wanted, str] = {
    "cv": r"cv(?:[:\u2019']?(?:s[ie]|n|t|si))?|r[eé]sum[eé]|curriculum vitae|ansioluettelo\w*|"
    r"meritförteckning|lebenslauf\w*",
    "letter": r"cover(?:ing)? letters?|motivation(?:al)? letters?|letters? of motivation|"
    r"hakemuskirj\w+|saatekirj\w+|vapaamuotoi\w+ hakemu\w+|motivaatiokirj\w+|personligt brev|"
    r"personliga brev|följebrev|motivationsbrev|(?:motivations|bewerbungs)?anschreiben|"
    r"motivationsschreiben",
    "work_sample": r"portfolios?|portfoliota?si|portfolion|(?:work|writing|code|design) samples?|"
    r"(?:samples?|examples?) of (?:your |previous |past |earlier )*(?:work|code|writing|projects)|"
    r"työnäyt\w+|arbetsprov\w*|arbeitsprobe\w*",
    "transcript": r"(?:academic |study |grade )?transcripts?(?: of (?:academic )?(?:records?|"
    r"studies|grades))?|study records?|opintosuoritusot\w+|suoritusotte\w+|opintorekisteriot\w+|"
    r"(?:studie|betygs|registerut|resultat)utdrag\w*|noten(?:übersicht|spiegel|auszug)|"
    r"leistungsnachweise?",
    "diploma": r"(?:degree|graduation) certificates?|diplomas?|copies of (?:your )?degrees?|"
    r"tutkintotodistu\w+|examens(?:bevis|betyg)|(?:abschluss|hochschul|bachelor|master)zeugnis\w*",
    "work_certificate": r"(?:work|employment|employer) certificates?|certificates? of employment|"
    r"työtodistu\w+|arbetsintyg|tjänstgöringsintyg|arbeitszeugnis\w*",
    "certificate": r"certificates|todistu(?:kset|ksesi|ksia|själjennö\w+)|"
    r"kopior av (?:betyg|intyg)|betyg och intyg|zeugnisse[ns]?|zertifikaten?|nachweisen?",
    "reference": r"references|referees|(?:reference|recommendation) letters?|"
    r"letters? of (?:recommendation|reference)|suosittelij\w+|suosituskirj\w+|referenser|"
    r"referenzen|referenzschreiben",
}
_NOUNS = {
    what: re.compile(rf"(?<![\w-])(?:{words})(?![\w-])", re.I) for what, words in _WORDS.items()
}
# A sentence about applying: what to send, attach or upload.
_APPLYING = re.compile(
    r"\b(?:attach|enclos(?:e|ing)|submit(?:ting)?|send(?:ing)?|upload(?:ing)?|"
    r"(?:to|you) apply|apply (?:with|by|now|today|via|through|here|using)|applying|"
    r"include (?:a |an |your |the |links? |copies )|provide (?:a |an |your |us )|"
    r"share (?:a |your )|add (?:an? |your |the )|you (?:can|may|could) (?:also )?(?:add|include)|"
    r"(?:your|the|an?) (?:job )?application|application (?:documents?|materials?|package)|"
    r"required documents|"
    r"liitä\w*|liitt?(?:eeksi|eenä|eet|ää|äen|ämällä)|lähetä\w*|lähettämällä|toimita\w*|jätä|"
    r"hakemu\w+|hakiess\w+|"
    r"bifoga\w*|skicka\w*|ansök\w*|"
    r"beifüg\w*|beizufügen|füge\w*|sende\w*|schick\w*|bewirb|bewerb\w+|hochladen|"
    r"unterlagen|einreich\w*)\b",
    re.I,
)
# The same words in another sense, for all that they stand in such a sentence.
_ANOTHER_SENSE = re.compile(
    r"\b(?:product|project|patent|ip|customer|client|application|service|property|brand|"
    r"investment|technology|solution|our|their|its|the|company['\u2019]s) portfolios?\b|"
    r"\bportfolios? (?:of|manage\w+|review\w*|compan\w+|strateg\w+|planning|governance)\b|"
    r"\b(?:security|ssl|tls|digital|root|client|x\.?509) certificates\b|"
    r"\b(?:manage|issue|renew|rotate)\w* certificates\b|"
    r"\b(?:background|reference) checks?\b|\bcheck(?:ing)? references\b",
    re.I,
)
# "A portfolio that shows how you work" is asked for wherever it stands.
_PORTFOLIO_THAT = re.compile(
    r"^\W*(?:an? |your |(?:a )?strong |link to (?:an? |your ))*(?:online )?portfolio\b"
    r"(?=.{0,40}\b(?:demonstrat|show|with (?:examples|work)|that|of (?:work|your|shipped)|"
    r"or (?:github|examples|work)))",
    re.I,
)
_OPTIONAL = re.compile(
    r"\b(?:optional(?:ly)?|if (?:you have|you like|available|applicable|any|relevant)|bonus|"
    r"(?:is|as) a plus|feel free|voluntary|nice to have|"
    r"you (?:can|may|could) (?:also|add|attach|include)|"
    r"halutessasi|mielellään|voit (?:myös|halutessasi)|valinnai\w+|gärna|om du (?:har|vill)|"
    r"valfri\w*|gerne|optional|falls vorhanden|wenn du (?:magst|möchtest|hast))\b",
    re.I,
)
_LETTER = _WORDS["letter"]
_NO_LETTER = re.compile(
    rf"\b(?:no|without an?|instead of an?|skip the|forget the|don['\u2019]t need an?|"
    rf"do not need an?|(?:not|don['\u2019]t) (?:require|ask for|want|read) (?:an? )?|"
    rf"no need (?:for|to (?:write|send|attach)) an?|ei (?:tarvita|vaadita)|"
    rf"emme (?:tarvitse|kaipaa)|ilman|inget|ingen|utan|kein|ohne)\s"
    rf"(?:formal |separate |erillis\w+ )?(?:{_LETTER})|"
    rf"(?:{_LETTER})\s(?:is |are |ist |är )?(?:not (?:required|needed|necessary|mandatory)|"
    r"unnecessary|optional|ei (?:tarvita|ole)|behövs inte|nicht (?:nötig|erforderlich|notwendig))",
    re.I,
)
_ONE_FILE = re.compile(
    r"\b(?:(?:as|in|into) (?:a single|one)(?: combined)? (?:pdf|file|document)|"
    r"single pdf|one pdf|yhtenä (?:pdf|tiedostona)|yhdessä (?:pdf|tiedostossa)|"
    r"i en (?:pdf|fil)|als eine? (?:pdf|datei)|in einer (?:pdf|datei))",
    re.I,
)
_PAPERS = (
    r"(?:cv|r[eé]sum[eé]|cover letter|application|documents|hakemu\w+|ansökan|bewerbung\w*|"
    r"unterlagen|lebenslauf)"
)
_LANGUAGES: tuple[tuple[PaperLanguage, str], ...] = (
    ("en", r"in English|englanniksi|englanninkieli\w+|på engelska|(?:auf|in) englisch\w*"),
    ("fi", r"in Finnish|suomeksi|suomenkieli\w+|på finska|(?:auf|in) finnisch\w*"),
    ("sv", r"in Swedish|ruotsiksi|på svenska|(?:auf|in) schwedisch\w*"),
    ("de", r"in German|saksaksi|på tyska|(?:auf|in) deutsch\w*"),
)
_IN: dict[PaperLanguage, re.Pattern[str]] = {
    code: re.compile(rf"\b{_PAPERS}\b[^.!?]{{0,60}}\b(?:{words})\b", re.I)
    for code, words in _LANGUAGES
}
_LONGEST = 300


@dataclass(frozen=True)
class Ask:
    what: Wanted
    # The sentence that asks
    line: str
    optional: bool


@dataclass(frozen=True)
class Asked:
    documents: tuple[Ask, ...] = ()
    # The sentence that says a letter isn't needed
    no_letter: str | None = None
    # The one that wants everything in one file
    one_file: str | None = None
    # Which language they want it in, and where it says so
    written: PaperLanguage | None = None
    written_line: str | None = None

    def ask_for(self, what: Wanted) -> Ask | None:
        return next((ask for ask in self.documents if ask.what == what), None)


@lru_cache(maxsize=512)
def asked_in(ad: str) -> Asked:
    """`ad` is its plain text, line by line."""
    asks: dict[Wanted, Ask] = {}
    no_letter: str | None = None
    one_file: str | None = None
    written: PaperLanguage | None = None
    written_line: str | None = None
    for line in ad.split("\n"):
        for sentence in sentences_of(line.strip()):
            applying = _APPLYING.search(sentence)
            if no_letter is None and _NO_LETTER.search(sentence):
                no_letter = _short(sentence)
            if not applying:
                if _PORTFOLIO_THAT.search(sentence):
                    asks.setdefault("work_sample", _ask("work_sample", sentence))
                continue
            for what in get_args(Wanted):
                if what not in asks and _asks_for(what, sentence):
                    asks[what] = _ask(what, sentence)
            if one_file is None and _ONE_FILE.search(sentence):
                one_file = _short(sentence)
            if written is None:
                named: list[PaperLanguage] = [
                    code for code, words in _IN.items() if words.search(sentence)
                ]
                # "In Finnish or English" leaves it to them.
                if len(named) == 1:
                    written = named[0]
                    written_line = _short(sentence)
    if no_letter:
        asks.pop("letter", None)
    return Asked(tuple(asks.values()), no_letter, one_file, written, written_line)


def _asks_for(what: Wanted, sentence: str) -> bool:
    plain = _ANOTHER_SENSE.sub(lambda match: "." * len(match.group()), sentence)
    return _NOUNS[what].search(plain) is not None


def _ask(what: Wanted, sentence: str) -> Ask:
    # "Send us your CV and, if you like, a few words about yourself": nobody can do without a CV.
    optional = what != "cv" and _OPTIONAL.search(sentence) is not None
    return Ask(what, _short(sentence), optional)


def _short(sentence: str) -> str:
    sentence = sentence.strip(" -\u2022*\u00b7\t")
    if len(sentence) <= _LONGEST:
        return sentence
    return f"{sentence[:_LONGEST].rsplit(' ', 1)[0]} …"
