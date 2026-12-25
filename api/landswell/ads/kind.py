"""Whether a page has an ad for one job on it, a list of jobs, or neither.

A page that says for search engines which job it's about needs no guessing. The others do: a
careers page, a search and a page that asks whether you're a robot have titles and texts too.
"""

import re

from landswell.reading.blocks import parse_blocks, split_sections
from landswell.reading.roles import roles_in
from landswell.sources.text import html_to_text

# An ad has at least this many signs of being one.
_ENOUGH = 3
_JOBS = (
    r"(?:jobs?|positions?|vacanc(?:y|ies)|openings?|roles|opportunities|työpaikat|"
    r"työpaikkaa|työpaikkoja|tehtävät|jobb|tjänster|stillinger|stellen(?:angebote)?|jobangebote)"
)
_A_LIST = re.compile(
    rf"^\d[\d ,.]*\+? .*\b{_JOBS}\b|"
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


def lists_jobs(heading: str) -> bool:
    """ "23 open positions", "Software Engineer Jobs in Helsinki", "Avoimet työpaikat" """
    return _A_LIST.search(" ".join(heading.split())[:200]) is not None


def is_a_wall(heading: str | None, text: str) -> bool:
    """A page that wants to see a person before it shows anything."""
    return len(text) < 3_000 and _A_WALL.search(f"{heading or ''}\n{text}") is not None


def reads_like_an_ad(title: str | None, html: str) -> bool:
    text = html_to_text(html)
    signs = sum(sign.search(text) is not None for sign in _SIGNS)
    signs += title is not None and bool(roles_in(title))
    kinds = {section.kind for section in split_sections(parse_blocks(html))}
    return signs + len(kinds & {"must", "nice", "duties"}) >= _ENOUGH and title is not None
