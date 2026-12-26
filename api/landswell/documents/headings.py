"""The headings of a CV that someone uploaded: where its parts begin, which language it's in, and
what they call the parts.

The CVs made here have headings of ours. Somebody who wrote "Professional experience" on theirs
may want to see that again, so the page with the design offers it.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping

from landswell.cv.wording import WORDINGS, Headed, PaperLanguage, language_of
from landswell.documents.draft import plain
from landswell.sources.text import guess_language

# "Certifications & Awards", "Selected projects and key skills" or "Kielitaito". People put these
# words together in any way.
_WORD = (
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
# Alone, the ones in front are the end of a sentence.
_WORDS = rf"(?:(?:core|key|personal|relevant|selected)\s+)?{_WORD}"
_NEXT = r"(?:\s*[,/&]\s*|\s+(?:(?:and|ja|och|und)\s+)?)"
_HEADING = re.compile(rf"{_WORDS}(?:{_NEXT}{_WORDS}){{0,4}}:?", re.IGNORECASE)

# Whole headings, because one more word can make it another part: "Education" and "Education and
# work". "&" counts as "and".
_NAMES: Mapping[PaperLanguage, Mapping[Headed, tuple[str, ...]]] = {
    "en": {
        "summary": (
            "about", "about me", "career objective", "career profile", "career summary",
            "executive summary", "introduction", "objective", "personal profile",
            "personal statement", "professional profile", "professional summary", "profile",
            "summary", "summary of qualifications",
        ),
        "skills": (
            "areas of expertise", "competences", "competencies", "computer skills",
            "core competences", "core competencies", "core skills", "digital skills", "expertise",
            "it skills", "key competencies", "key skills", "professional skills",
            "programming skills", "relevant skills", "skill set", "skills",
            "skills and competences", "skills and competencies", "skills and expertise",
            "skills and technologies", "skills and tools", "skills summary", "software skills",
            "tech stack", "technical competencies", "technical expertise",
            "technical proficiencies", "technical skills", "technologies",
            "technologies and tools", "tools and technologies",
        ),
        "experience": (
            "career", "career history", "employment", "employment history", "experience",
            "industry experience", "job experience", "professional background",
            "professional experience", "professional history", "relevant experience",
            "relevant work experience", "work", "work experience", "work history",
            "working experience",
        ),
        "project": (
            "academic projects", "course projects", "featured projects", "hobby projects",
            "key projects", "notable projects", "open source", "open source projects",
            "own projects", "personal projects", "projects", "relevant projects",
            "school projects", "selected projects", "side projects", "technical projects",
            "university projects",
        ),
        "education": (
            "academic background", "academic history", "academic qualifications", "degrees",
            "education", "education and qualifications", "education and training",
            "educational background", "studies",
        ),
        "certificate": (
            "certificates", "certificates and courses", "certifications",
            "certifications and courses", "certifications and licences",
            "certifications and licenses", "certifications and training", "courses",
            "courses and certificates", "courses and certifications",
            "licences and certifications", "licenses and certifications", "online courses",
            "professional certifications", "professional development", "training",
            "training and certifications", "trainings",
        ),
        "publication": (
            "academic publications", "articles", "list of publications", "papers",
            "publications", "publications and talks", "research publications",
            "scientific publications", "selected publications",
        ),
        "volunteering": (
            "extracurricular activities", "positions of trust", "voluntary work",
            "volunteer experience", "volunteer work", "volunteering",
            "volunteering and positions of trust", "volunteering experience",
        ),
        "languages": (
            "language proficiency", "language skills", "languages", "languages spoken",
            "spoken languages",
        ),
    },
    "fi": {
        "summary": (
            "ammatillinen profiili", "esittely", "lyhyesti", "minusta", "osaamisprofiili",
            "profiili", "tiivistelmä", "yhteenveto",
        ),
        "skills": (
            "ammatillinen osaaminen", "erityisosaaminen", "it-osaaminen", "it-taidot",
            "keskeinen osaaminen", "keskeiset taidot", "osaaminen", "osaaminen ja taidot",
            "osaamisalueet", "taidot", "taidot ja osaaminen", "tekninen osaaminen",
            "tekniset taidot", "tietotekniset taidot", "vahvuudet ja osaaminen", "ydinosaaminen",
        ),
        "experience": (
            "ammatillinen kokemus", "keskeinen työkokemus", "kokemus", "työhistoria",
            "työkokemus", "työura", "ura",
        ),
        "project": (
            "harrasteprojektit", "omat projektit", "opiskeluprojektit", "projektikokemus",
            "projektit", "valikoidut projektit",
        ),
        "education": (
            "koulutus", "koulutus ja tutkinnot", "koulutustausta", "opinnot", "tutkinnot",
        ),
        "certificate": (
            "kurssit", "kurssit ja sertifikaatit", "kurssit ja todistukset", "lisäkoulutus",
            "sertifikaatit", "sertifikaatit ja kurssit", "sertifikaatit ja koulutukset",
            "sertifioinnit", "täydennyskoulutus",
        ),
        "publication": ("artikkelit", "julkaisut", "valikoidut julkaisut"),
        "volunteering": (
            "järjestötoiminta", "luottamustehtävät", "luottamustehtävät ja vapaaehtoistyö",
            "luottamustoimet", "vapaaehtoistoiminta", "vapaaehtoistyö",
            "vapaaehtoistyö ja luottamustehtävät",
        ),
        "languages": ("kielet", "kielitaidot", "kielitaito"),
    },
    "sv": {
        "summary": ("kort om mig", "om mig", "profil", "sammanfattning"),
        "skills": (
            "färdigheter", "it-kompetens", "it-kunskaper", "kompetens", "kompetenser",
            "kunskaper", "kunskaper och färdigheter", "nyckelkompetenser", "teknisk kompetens",
            "tekniska färdigheter", "tekniska kunskaper",
        ),
        "experience": (
            "anställningar", "arbetslivserfarenhet", "arbetserfarenhet", "erfarenhet",
            "relevant erfarenhet", "yrkeserfarenhet", "yrkeslivserfarenhet",
        ),
        "project": ("egna projekt", "projekt", "utvalda projekt"),
        "education": ("studier", "utbildning", "utbildningar", "utbildningsbakgrund"),
        "certificate": (
            "certifieringar", "certifieringar och kurser", "certifikat", "certifikat och kurser",
            "kurser", "kurser och certifikat", "kurser och certifieringar", "vidareutbildning",
        ),
        "publication": ("artiklar", "publikationer", "utvalda publikationer"),
        "volunteering": (
            "engagemang", "frivilligarbete", "föreningsliv", "förtroendeuppdrag",
            "förtroendeuppdrag och frivilligarbete", "ideellt arbete", "ideellt engagemang",
        ),
        "languages": ("språk", "språkkunskaper"),
    },
    "de": {
        "summary": (
            "berufliches profil", "kurzprofil", "profil", "zu meiner person", "zusammenfassung",
            "über mich",
        ),
        "skills": (
            "edv-kenntnisse", "fachkenntnisse", "fachliche kompetenzen", "fähigkeiten",
            "fähigkeiten und kenntnisse", "it-kenntnisse", "kenntnisse",
            "kenntnisse und fähigkeiten", "kernkompetenzen", "kompetenzen",
            "technische fähigkeiten", "technische kenntnisse",
        ),
        "experience": (
            "arbeitserfahrung", "berufliche erfahrung", "berufliche laufbahn",
            "beruflicher werdegang", "berufserfahrung", "berufspraxis", "praktische erfahrung",
            "praxiserfahrung", "werdegang",
        ),
        "project": (
            "ausgewählte projekte", "eigene projekte", "persönliche projekte",
            "projekterfahrung", "projekte",
        ),
        "education": (
            "akademische ausbildung", "ausbildung", "ausbildung und studium", "bildung",
            "bildungsweg", "studium", "studium und ausbildung",
        ),
        "certificate": (
            "fortbildungen", "kurse und zertifikate", "weiterbildung",
            "weiterbildung und zertifikate", "weiterbildungen", "zertifikate",
            "zertifikate und weiterbildungen", "zertifizierungen",
        ),
        "publication": (
            "artikel", "ausgewählte veröffentlichungen", "publikationen", "veröffentlichungen",
        ),
        "volunteering": (
            "ehrenamt", "ehrenamtliche tätigkeiten", "ehrenamtliches engagement", "engagement",
            "freiwilliges engagement", "soziales engagement",
        ),
        "languages": ("sprachen", "sprachkenntnisse"),
    },
}  # fmt: skip
# Next to these there's a second heading for the same part. Ours has only one of each, so
# "Relevant experience" would say too much.
_SECOND: Mapping[PaperLanguage, Mapping[Headed, tuple[str, ...]]] = {
    "en": {
        "skills": (
            "additional skills", "hard skills", "interpersonal skills", "other skills",
            "personal skills", "soft skills",
        ),
        "experience": (
            "additional experience", "earlier experience", "internships", "other experience",
            "other work experience", "previous experience", "research experience",
            "teaching experience",
        ),
        "project": ("other projects",),
        "education": ("further education", "other education"),
    },
    "fi": {
        "skills": ("muu osaaminen", "muut taidot"),
        "experience": ("aiempi työkokemus", "muu työkokemus"),
        "project": ("muut projektit",),
        "education": ("muu koulutus", "muut opinnot"),
    },
    "sv": {
        "skills": ("personliga egenskaper", "övriga kunskaper"),
        "experience": ("annan erfarenhet", "tidigare erfarenhet", "övrig erfarenhet"),
        "education": ("övrig utbildning",),
    },
    "de": {
        "skills": ("persönliche fähigkeiten", "soft skills", "sonstige kenntnisse"),
        "experience": ("praktika", "weitere erfahrung"),
        "education": ("schulbildung", "schulische ausbildung"),
    },
}  # fmt: skip


def _parts_by_name(language: PaperLanguage) -> dict[str, Headed]:
    parts: dict[str, Headed] = {}
    for table in (_NAMES, _SECOND):
        for part, names in table[language].items():
            parts.update(dict.fromkeys(names, part))
    return parts


_PARTS: Mapping[PaperLanguage, Mapping[str, Headed]] = {
    language: _parts_by_name(language) for language in _NAMES
}
# Headings of one language only, so they tell which one it is.
_TELLING: Mapping[PaperLanguage, frozenset[str]] = {
    language: frozenset(names).difference(*(_PARTS[other] for other in _PARTS if other != language))
    for language, names in _PARTS.items()
}
# In a heading in capitals, these aren't words.
_SHORT = frozenset({"ai", "edv", "ict", "it", "ml"})
_LETTERS = re.compile(r"[^\W\d_]+")
# German has a capital on every noun, and hardly ever anything else in a heading.
_SMALL_IN_GERMAN = frozenset({"meiner", "mich", "und"})


def _name(line: str) -> str:
    """As it's in the tables."""
    return plain(line).replace("&", "and").strip(" :")


def is_heading(line: str) -> bool:
    """Whether another part of a CV begins here."""
    if _HEADING.fullmatch(line):
        return True
    name = _name(line)
    # The end of a sentence can be on a line of its own. It begins with a small letter, unless
    # it's a noun in German.
    return line[:1].isupper() and any(
        name in names and (language != "de" or " " in name or line.isupper())
        for language, names in _PARTS.items()
    )


def cv_language(text: str) -> str | None:
    """A CV has few full sentences, so its headings help to tell the language."""
    return _language_of_headings(text.split("\n")) or guess_language(text)


def _language_of_headings(lines: Iterable[str]) -> PaperLanguage | None:
    names = set(map(_name, lines))
    seen: Counter[PaperLanguage] = Counter()
    for language, telling in _TELLING.items():
        seen[language] = len(names & telling)
    [(language, most)] = seen.most_common(1)
    return language if most >= 2 else None


def headings_in(text: str, parts: Collection[Headed]) -> tuple[PaperLanguage, dict[Headed, str]]:
    """What these parts are called in a CV and in which language, when it's not what we'd call
    them. Where only the capitals differ, that's no reason to ask anyone, and there are none."""
    lines = text.split("\n")
    language = _language_of_headings(lines) or language_of(text)
    found: defaultdict[Headed, dict[str, str]] = defaultdict(dict)
    for line in lines:
        name = _name(line)
        if (part := _PARTS[language].get(name)) and part in parts:
            found[part].setdefault(name, _written(line.strip(" :"), language))
    usual = WORDINGS[language].headings
    theirs: dict[Headed, str] = {
        part: next(iter(names.values())) for part, names in found.items() if len(names) == 1
    }
    if all(plain(heading) == plain(usual[part]) for part, heading in theirs.items()):
        return language, {}
    return language, {part: said for part, said in theirs.items() if said != usual[part]}


def _written(heading: str, language: PaperLanguage) -> str:
    """The design has a choice of its own for capitals, so "WORK HISTORY" is "Work history"."""
    if heading.isupper():
        heading = _LETTERS.sub(lambda word: _small(word[0], language), heading)
    return heading[0].upper() + heading[1:]


def _small(word: str, language: PaperLanguage) -> str:
    lower = word.lower()
    if lower in _SHORT:
        return word
    is_noun = language == "de" and lower not in _SMALL_IN_GERMAN
    return word.capitalize() if is_noun else lower
