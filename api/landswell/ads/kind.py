"""Whether a page has an ad for one job on it, a list of jobs, or neither.

A page that says for search engines which job it's about needs no guessing. The others do: a
careers page, a search and a page that asks whether you're a robot have titles and texts too.
"""

import re
from urllib.parse import unquote, urlsplit

from landswell.ads.someone import names_someone
from landswell.reading.blocks import parse_blocks, split_sections
from landswell.sources.text import html_to_text

# An ad has at least this many signs of being one.
_ENOUGH = 3
_JOBS = (
    r"(?:jobs?|positions?|vacanc(?:y|ies)|openings?|roles|opportunities|\w{0,20}(?:työpaikat|"
    r"työpaikkaa|työpaikkoja|stellen|jobb)|tehtävät|tjänster|stillinger|(?:stellen|job)angebote)"
)
_A_LIST = re.compile(
    rf"^\d[\d ,.]*\+? .*\b{_JOBS}\b|(?<![,\u2013-] )\b{_JOBS}(?: 20\d\d)?$|"
    r"\bavoim(?:et|en|ien) työpaik(?:at|an|kojen)\b|"
    rf"^(?:(?:find|search|browse|see|view|explore|our|all|open|current|available|latest|new|"
    rf"job|more|avoimet|lediga|ledige|offene|aktuelle|uudet|uusimmat) )+(?:\w+ ){{0,2}}?{_JOBS}\b|"
    rf"\b{_JOBS} (?:in|at|for|near|with|from|i|på|bei|sijainnissa|paikkakunnalla)\b|"
    rf"^(?:{_JOBS}|careers?|join us|work with us|open applications?|ura|urasivut|"
    r"tule meille töihin|karriär|karriere)(?: (?:at|in|with|hos|bei) .+)?$",
    re.IGNORECASE,
)
_A_WALL = re.compile(
    r"\bvahvistus vaaditaan|\bjust a moment\b|\b(?:are|if) you(?:'re| are)? (?:a |not a )?"
    r"(?:human|robot|bot)\b|\bverify(?:ing)? (?:that )?you(?:'re| are) (?:a )?human|"
    r"\baccess (?:is |has been |to this page has been )?denied\b|\bpardon our interruption\b|"
    r"\battention required\b|\bunusual (?:traffic|activity)\b|\bsecurity (?:check|verification)\b|"
    r"\bchecking your browser\b|\bone more step\b|\bhuman verification\b|\ben ole robotti\b|"
    r"\brequest (?:blocked|rejected)\b|\benable (?:javascript and )?cookies to continue\b",
    re.IGNORECASE,
)
# What ads talk about, in the languages that our reader knows.
_SIGNS = tuple(
    re.compile(words, re.IGNORECASE)
    for words in (
        r"\b(?:experience|kokemus\w*|kokemuk\w*|erfarenhet\w*|erfaring\w*|erfahrung\w*)\b",
        r"\b(?:skills?|knowledge|osaami\w+|taido\w*|kunskap\w*|kompeten\w+|kenntnisse\w*)\b",
        r"\b(?:apply|application|cv|r[ée]sum[ée]|hakemu\w+|hae|ansök\w*|ansøg\w*|søknad\w*|"
        r"bewerb\w+)\b",
        r"\b(?:responsib\w+|you(?:'ll| will)|your role|tasks|tehtävä\w*|työtehtäv\w+|vastaat|"
        r"arbetsuppgift\w*|du kommer|oppgaver|opgaver|aufgaben)\b",
        r"\b(?:we (?:offer|are looking|look for)|we're looking|looking for|tarjoamme|etsimme|"
        r"haemme|vi (?:söker|erbjuder|søger|søker|tilbyder|tilbyr)|wir (?:suchen|bieten))\b",
        r"\b(?:degree|bachelor|master'?s|tutkinto\w*|koulutus\w*|utbildning\w*|examen|"
        r"uddannelse\w*|utdanning\w*|studium|abschluss)\b",
        r"\b(?:salary|benefits|palkka\w*|työsuhde\w*|etuj?\w*|lön\w*|förmåner|gehalt\w*|"
        r"full[- ]time|kokoaikai\w+|vakitui\w+|heltid|vollzeit|permanent|fixed-term)\b",
    )
)


# The last part of an address like /en/careers, /avoimet-tyopaikat or /remote-python-jobs.
_ABOUT_JOBS = re.compile(
    r"(?:^|[-_])(?:careers?|jobs|positions|vacancies|openings|opportunities|join-us|"
    r"work-with-us|ty[öo]paikat|rekry|rekrytointi|ura|t[öo]ihin(?:-meille)?|jobb|lediga-tjanster|"
    r"karri[äa]r|karriere|stillinger|stellen(?:angebote)?)(?:\.\w{2,5})?$",
    re.IGNORECASE,
)


def lists_jobs(heading: str) -> bool:
    """ "23 open positions", "Software Engineer Jobs in Helsinki", "Avoimet työpaikat" """
    return _A_LIST.search(" ".join(heading.split())[:200]) is not None


def is_a_front_page(url: str) -> bool:
    """Where a site or its part about jobs begins. Single ads have a name or a number."""
    parts = urlsplit(url)
    if parts.fragment or re.search(r"\d", parts.query):
        return False
    last = unquote(parts.path).strip("/").rsplit("/", 1)[-1]
    return not last or _ABOUT_JOBS.search(last[-60:]) is not None


def is_a_wall(heading: str | None, text: str) -> bool:
    """A page that wants to see a person before it shows anything."""
    return len(text) < 3_000 and _A_WALL.search(f"{heading or ''}\n{text}") is not None


def reads_like_an_ad(title: str | None, html: str, url: str) -> bool:
    """For a page that says nothing for search engines."""
    if title is None or lists_jobs(title):
        return False
    kinds = {section.kind for section in split_sections(parse_blocks(html))}
    doubts = (not names_someone(title)) + is_a_front_page(url)
    if doubts:
        # Careers pages talk about experience, benefits and applying as well, but not under one
        # heading for the work and another for what it takes.
        return doubts == 1 and "duties" in kinds and bool(kinds & {"must", "nice"})
    text = html_to_text(html)
    signs = 1 + sum(sign.search(text) is not None for sign in _SIGNS)
    return signs + len(kinds & {"must", "nice", "duties"}) >= _ENOUGH
