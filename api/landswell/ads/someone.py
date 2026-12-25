"""Words for people at work, such as developer, asiantuntija and utvecklare.

Titles of jobs nearly always have one: 1,362 of 1,396 real ones do. Names of employers and the
headings of careers pages hardly ever have, so the words tell them apart.
"""

import re

_ENGLISH = (
    r"accountant|administrator|advis[eo]r|advocate|ambassador|analyst|animator|apprentice|"
    r"architect|artist|assistant|associate|auditor|author|bookkeeper|buyer|candidate|chef|chief|"
    r"cleaner|clerk|coach|consultant|controller|coordinator|counsel|courier|designer|developer|"
    r"director|driver|editor|electrician|engineer|evangelist|executive|expert|fellow|founder|"
    r"generalist|hacker|head|instructor|intern|inspector|installer|lawyer|lead(?! (?:the|an?|our|"
    r"your|with|by|to|change)\b)|leader|lecturer|maintainer|manager|marketer|master|mechanic|"
    r"mentor|modell?er|nurse|officer|operator|owner|partner|pilot|planner|postdoc|practitioner|"
    r"president|principal|producer|professor|programmer|recruiter|representative|researcher|"
    r"scientist|seller|specialist|strategist|student|supervisor|teacher|technician|technologist|"
    r"tester|therapist|trainee|trainer|translator|tutor|worker|writer|[cers]?vp|c[efipt]o|ciso"
)
# These build longer words, and Finnish gives them endings: "ohjelmistokehittäjää".
_COMPOUNDS = (
    r"analyytik\w{1,5}|arkkiteh\w{1,5}|asentaj\w{1,4}|asiantunti\w{1,6}|assistent\w{1,4}|"
    r"avustaj\w{1,4}|edustaj\w{1,4}|esihenkil\w{1,4}|esimie\w{1,4}|harjoittelij\w{1,4}|"
    r"hoitaj\w{1,4}|insinöör\w{1,4}|johtaj\w{1,4}|kehittäj\w{1,4}|konsult\w{0,6}|koodar\w{1,4}|"
    r"koordinaattor\w{1,4}|kouluttaj\w{1,4}|lakimie\w{1,4}|myyj\w{1,4}|neuvoj\w{1,4}|"
    r"neuvottelij\w{1,4}|ohjelmoij\w{1,4}|opettaj\w{1,4}|osaaj\w{1,4}|päällik\w{1,5}|"
    r"rekrytoij\w{1,4}|suunnittelij\w{1,4}|testaaj\w{1,4}|toimittaj\w{1,4}|tuottaj\w{1,4}|"
    r"tutkij\w{1,4}|työntekij\w{1,4}|valmentaj\w{1,4}|vastaav\w{1,4}|ylläpitäj\w{1,4}|"
    r"analytiker|arkitekt(?:er)?|chef(?:er)?|doktorand(?:er)?|forskare|handläggare|"
    r"ingenjör(?:er)?|ledare|lärare|medarbetare|praktikant(?:er)?|samordnare|studerande|säljare|"
    r"tekniker|testare|utredare|utvecklare|forsker(?:e)?|ingeniør(?:er)?|konsulent(?:er)?|"
    r"leder(?:e)?|medarbej?der(?:e)?|rådgiver(?:e)?|udvikler(?:e)?|utvikler(?:e)?|"
    r"(?:architekt|berater|entwickler|forscher|ingenieur|leiter|mitarbeiter|referent|"
    r"sachbearbeiter|spezialist|student|techniker)(?:e[nr]?|in(?:nen)?|s)?"
)
# Work that's named after what it is.
_STAYS = (
    r"internship|apprenticeship|traineeship|thesis|(?:diplomi|opinnäyte|kesä|loppu)työ|"
    r"harjoittelu|\w{0,20}harjoittelupaikka|examensarbete|exjobb|praktikum|ausbildung"
)
_ANYWHERE = re.compile(
    rf"\b(?:(?:{_ENGLISH})s?|\w{{0,30}}(?:{_COMPOUNDS})|{_STAYS})\b", re.IGNORECASE
)
_LAST = re.compile(rf"(?:\b(?:{_ENGLISH})s?|{_COMPOUNDS})$", re.IGNORECASE)


def names_someone(title: str) -> bool:
    """ "Senior Backend Developer", "Verkkokaupan asiantuntija", "Summer internship 2027" """
    return _ANYWHERE.search(title[:200]) is not None


def ends_in_someone(name: str) -> bool:
    return _LAST.search(name[-60:]) is not None
