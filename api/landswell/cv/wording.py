"""The words that Landswell puts on a CV or a letter by itself, such as the headings. They're in
the language of the rest.

They follow the guides to CVs in Finland, Sweden and Germany, and so do the dates.
docs/decisions/0013-cvs-in-other-languages.md has the links.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Literal

from landswell.profile.shapes import ItemKind
from landswell.reading.language_names import (
    LANGUAGE_NAMES,
    NAMES_IN_FINNISH,
    NAMES_IN_GERMAN,
    NAMES_IN_SWEDISH,
    LanguageCode,
)
from landswell.reading.spelling import is_english

PaperLanguage = Literal["en", "fi", "sv", "de"]
# What people often put on a CV under a heading of their own.
OwnKind = Literal["interests", "references", "military service", "driving licence"]
# The parts of a CV whose heading comes from us.
Headed = Literal["summary", "skills", ItemKind, "languages"]
# What someone calls these parts instead. That's in one language, so another has none of it.
type Called = Mapping[PaperLanguage, Mapping[Headed, str]]

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass(frozen=True)
class Wording:
    # The language and the country, for whatever checks the spelling.
    code: str
    headings: Mapping[Headed, str]
    # "Programming: Python, SQL". Those that aren't here keep their name from the catalog.
    kinds: Mapping[str, str]
    # What people call the parts that we have no place for. The first one is what we'd say.
    own: Mapping[OwnKind, tuple[str, ...]]
    # Of the languages, and what their level is called when it's the first one.
    names: Mapping[LanguageCode, str]
    native: str
    # "Aug 2024" or "8/2024".
    month: Callable[[int, int], str]
    # What still goes on has this after its dash, or alone when nobody knows since when.
    still: str
    now: str
    # "24 December 2026", on a letter.
    day: Callable[[date], str]
    # "page 2 of 3"
    page: str
    of: str
    # "Application for Data Engineer"
    application: str
    # What a file is: a CV, a letter, and a letter with the CV behind it.
    cv: str
    letter: str
    both: str
    # "Signature of Mira Lind", for people who have a picture read to them.
    signature: str

    def dates(self, start: str | None, end: str | None, is_current: bool) -> str:
        """ "Jan 2022 - Present", the way CVs and the systems that read them write it."""
        first, last = self._month(start), self._month(end)
        if is_current:
            return f"{first} \u2013 {self.still}".rstrip() if first else self.now
        return f"{first} \u2013 {last}" if first and last and first != last else last or first

    def _month(self, value: str | None) -> str:
        year, _, month = (value or "").partition("-")
        return self.month(int(month), int(year)) if month else year

    def language(self, code: str, level: str) -> str:
        """ "English (C1)" """
        name = self.names.get(code, code)  # type: ignore[call-overload]
        return f"{name} ({self.native if level == 'native' else level.upper()})"

    def kind(self, group: str) -> str:
        return self.kinds.get(group, group)

    def own_heading(self, typed: str) -> str:
        """ "Interests" is "Harrastukset" on a CV in Finnish. What's in this language already, and
        what we don't know, stays the way they typed it."""
        kind = own_kind(typed)
        known = self.own[kind] if kind else (typed,)
        return typed if any(_same(typed, each) for each in known) else known[0]


def _same(heading: str, other: str) -> bool:
    return " ".join(heading.split()).strip(" :").casefold() == other.casefold()


def _in_numbers(month: int, year: int) -> str:
    return f"{month}/{year}"


_SWEDISH_MONTHS = (
    "januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september",
    "oktober", "november", "december",
)  # fmt: skip
_GERMAN_MONTHS = (
    "Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
    "Oktober", "November", "Dezember",
)  # fmt: skip

WORDINGS: dict[PaperLanguage, Wording] = {
    "en": Wording(
        code="en-GB",
        headings={
            "summary": "Summary",
            "skills": "Skills",
            "experience": "Work experience",
            "project": "Projects",
            "education": "Education",
            "certificate": "Certificates",
            "publication": "Publications",
            "volunteering": "Volunteering",
            "languages": "Languages",
        },
        kinds={
            "Programming languages": "Programming",
            "AI and machine learning": "AI and ML",
            "Embedded and hardware": "Embedded",
            "Science and engineering": "Engineering",
            "Languages": "Languages",
        },
        own={
            "interests": (
                "Interests",
                "Hobbies",
                "Hobbies and interests",
                "Hobbies & interests",
                "Interests and hobbies",
                "Interests & hobbies",
                "Personal interests",
            ),
            "references": ("References", "Referees"),
            "military service": ("Military service", "National service"),
            "driving licence": (
                "Driving licence",
                "Driving license",
                "Driver's license",
                "Driver\u2019s license",
            ),
        },
        names=LANGUAGE_NAMES,
        native="native",
        month=lambda month, year: f"{MONTHS[month - 1]} {year}",
        still="Present",
        now="Present",
        day=lambda day: f"{day.day} {day:%B %Y}",
        page="page",
        of=" of ",
        application="Application for",
        cv="CV",
        letter="cover letter",
        both="application",
        signature="Signature of",
    ),
    "fi": Wording(
        code="fi-FI",
        headings={
            "summary": "Profiili",
            "skills": "Taidot",
            "experience": "Työkokemus",
            "project": "Projektit",
            "education": "Koulutus",
            "certificate": "Sertifikaatit",
            "publication": "Julkaisut",
            "volunteering": "Luottamustehtävät ja vapaaehtoistyö",
            "languages": "Kielitaito",
        },
        kinds={
            "Programming languages": "Ohjelmointi",
            "Web and mobile": "Web ja mobiili",
            "Data": "Data",
            "AI and machine learning": "Tekoäly",
            "Databases": "Tietokannat",
            "Cloud and DevOps": "Pilvi ja DevOps",
            "Testing": "Testaus",
            "Security": "Tietoturva",
            "Ways of working": "Työtavat",
            "Design and product": "Muotoilu ja tuotekehitys",
            "Business tools": "Yritysohjelmistot",
            "Embedded and hardware": "Sulautetut järjestelmät",
            "Science and engineering": "Tekniikka ja tiede",
            "Other": "Muut",
            "Languages": "Kielet",
        },
        own={
            "interests": (
                "Harrastukset",
                "Kiinnostuksen kohteet",
                "Harrastukset ja kiinnostuksen kohteet",
                "Vapaa-aika",
            ),
            "references": ("Suosittelijat", "Suosittelija"),
            "military service": ("Asevelvollisuus", "Varusmiespalvelus", "Asepalvelus"),
            "driving licence": ("Ajokortti",),
        },
        names=NAMES_IN_FINNISH,
        native="äidinkieli",
        month=_in_numbers,
        still="",
        now="nykyinen",
        day=lambda day: f"{day.day}.{day.month}.{day.year}",
        page="sivu",
        of="/",
        application="Hakemus:",
        cv="CV",
        letter="hakemuskirje",
        both="hakemus",
        signature="Allekirjoitus:",
    ),
    "sv": Wording(
        code="sv-SE",
        headings={
            "summary": "Profil",
            "skills": "Kompetenser",
            "experience": "Arbetslivserfarenhet",
            "project": "Projekt",
            "education": "Utbildning",
            "certificate": "Certifikat",
            "publication": "Publikationer",
            "volunteering": "Förtroendeuppdrag och frivilligarbete",
            "languages": "Språkkunskaper",
        },
        kinds={
            "Programming languages": "Programmering",
            "Web and mobile": "Webb och mobil",
            "Data": "Data",
            "AI and machine learning": "AI och ML",
            "Databases": "Databaser",
            "Cloud and DevOps": "Moln och DevOps",
            "Testing": "Testning",
            "Security": "Säkerhet",
            "Ways of working": "Arbetssätt",
            "Design and product": "Design och produkt",
            "Business tools": "Affärssystem",
            "Embedded and hardware": "Inbyggda system",
            "Science and engineering": "Teknik och vetenskap",
            "Other": "Övrigt",
            "Languages": "Språk",
        },
        own={
            "interests": ("Intressen", "Fritidsintressen", "Hobbyer", "Fritid"),
            "references": ("Referenser", "Referens", "Referenspersoner"),
            "military service": ("Värnplikt", "Militärtjänst", "Militärtjänstgöring"),
            "driving licence": ("Körkort",),
        },
        names=NAMES_IN_SWEDISH,
        native="modersmål",
        month=_in_numbers,
        still="",
        now="pågående",
        day=lambda day: f"{day.day} {_SWEDISH_MONTHS[day.month - 1]} {day.year}",
        page="sida",
        of=" av ",
        application="Ansökan:",
        cv="CV",
        letter="personligt brev",
        both="ansökan",
        signature="Underskrift:",
    ),
    "de": Wording(
        code="de-DE",
        headings={
            "summary": "Profil",
            "skills": "Kenntnisse",
            "experience": "Berufserfahrung",
            "project": "Projekte",
            "education": "Ausbildung",
            "certificate": "Zertifikate",
            "publication": "Veröffentlichungen",
            "volunteering": "Ehrenamt",
            "languages": "Sprachkenntnisse",
        },
        kinds={
            "Programming languages": "Programmierung",
            "Web and mobile": "Web und Mobile",
            "Data": "Daten",
            "AI and machine learning": "KI und ML",
            "Databases": "Datenbanken",
            "Cloud and DevOps": "Cloud und DevOps",
            "Testing": "Testen",
            "Security": "Sicherheit",
            "Ways of working": "Arbeitsweisen",
            "Design and product": "Design und Produkt",
            "Business tools": "Unternehmenssoftware",
            "Embedded and hardware": "Eingebettete Systeme",
            "Science and engineering": "Technik und Wissenschaft",
            "Other": "Sonstiges",
            "Languages": "Sprachen",
        },
        own={
            "interests": (
                "Interessen",
                "Hobbys",
                "Hobbies",
                "Hobbys und Interessen",
                "Interessen und Hobbys",
            ),
            "references": ("Referenzen", "Referenz"),
            "military service": ("Wehrdienst",),
            "driving licence": ("Führerschein",),
        },
        names=NAMES_IN_GERMAN,
        native="Muttersprache",
        month=lambda month, year: f"{month:02}/{year}",
        still="heute",
        now="heute",
        day=lambda day: f"{day.day}. {_GERMAN_MONTHS[day.month - 1]} {day.year}",
        page="Seite",
        of=" von ",
        application="Bewerbung als",
        cv="Lebenslauf",
        letter="Anschreiben",
        both="Bewerbung",
        signature="Unterschrift:",
    ),
}


def own_kind(heading: str) -> OwnKind | None:
    """What stands under it, if it's a heading that we know in some language."""
    for words in WORDINGS.values():
        for kind, called in words.own.items():
            if any(_same(heading, each) for each in called):
                return kind
    return None


# Small words that are common in one language and rare in the others, and what points begin with. We
# have no headings for the last three. Their CVs share some of the words, and aren't one of ours.
_TELLS = {
    language: frozenset(words.split())
    for language, words in {
        "fi": """
            ja on oli olen olin ovat sekä että myös tai joka jotka jossa jolla kanssa mukaan kuin
            kun eri noin yli osana avulla kautta aikana jälkeen lisäksi uuden oman kehitin
            toteutin suunnittelin rakensin vastasin tein siirsin ohjasin johdin testasin opetin
            autoin ylläpidin tehtävät työtehtävät vastuualueet kuului
            """,
        "sv": """
            och att är som för med av på till jag från även samt har inom
            genom vid också ett den det var över utvecklade byggde ansvarade skrev ledde
            arbetade ansvarig hjälpte undervisade planerade
            """,
        "de": """
            und der die das mit für von auf zu im des den dem ein eine einer als sowie durch
            bei zur zum ist ich nach aus wurde entwicklung verantwortlich aufbau leitung betreuung
            planung umsetzung konzeption unterstützung
            """,
        "da": "og af av til på som med for den det jeg har fra ved ikke",
        "nl": "en een het de van voor met die als is te bij door ik naar aan",
        "et": "ning kui ka või et mis see oma koos aasta",
    }.items()
}
# At least so many of a text's words, and at least two.
_ENOUGH = 0.03


def language_of(text: str) -> PaperLanguage:
    """The language of someone's CV or letter. It's English unless enough of it says otherwise."""
    if is_english(text):
        return "en"
    words = re.findall(r"[^\W\d_]+", text.lower())
    hits = {language: sum(word in tells for word in words) for language, tells in _TELLS.items()}
    *_, second, first = sorted(hits, key=lambda language: hits[language])
    sure = hits[first] >= max(2, _ENOUGH * len(words)) and hits[first] > hits[second]
    return first if sure and first in WORDINGS else "en"
