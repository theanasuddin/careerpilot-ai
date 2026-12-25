"""What someone gives us, a web page or a text, and the ad we find in it.

What a page says for search engines counts first, then its headings and its labels, then the ad's
own sentences. Whatever nobody says stays empty, so the person is asked for it.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal
from urllib.parse import urlsplit

from landswell.ads.employer import owner_of
from landswell.ads.facts import Facts, clean_title, facts_in
from landswell.ads.found import FoundAd, OtherJob
from landswell.ads.kind import is_a_front_page, is_a_wall, lists_jobs, reads_like_an_ad
from landswell.ads.page import ad_alone, heading_of, jobs_on, read_page
from landswell.ads.plain import text_to_html
from landswell.ads.posting import SeveralJobs, posting_for, posting_on
from landswell.ads.tidy import Piece, is_endless, parse_html, pieces_of, pieces_to_html
from landswell.reading.blocks import parse_blocks
from landswell.reading.closing import closing_day, read_closing
from landswell.reading.people import read_people
from landswell.reading.salary import read_salary, salary_from
from landswell.sources.locations import place
from landswell.sources.text import (
    employment_type_from,
    even_out,
    fold,
    guess_language,
    html_to_text,
    in_plain_letters,
    work_mode_from,
)

# Less than this can't say what a job is about.
MIN_TEXT = 200
MAX_TEXT = 40_000
# The data for search engines is sometimes only the first lines of the ad.
_MOST_OF_IT = 0.6
# An ad that doesn't say when it came out can be this old, and its last day can have passed.
_LATELY = timedelta(days=100)
_CLOSED = re.compile(
    r"\bno longer (?:active|available|accepting|open|posted|online|exists?)\b|"
    r"\b(?:has|have) (?:been filled|expired|(?:now )?closed)\b|"
    r"\b(?:position|job|vacancy|role|posting|ad) (?:is|was) (?:already |now )?"
    r"(?:filled|closed|expired|removed)\b|\bapplications? (?:are|is) (?:now )?closed\b|"
    r"\b(?:hakuaika|haku) (?:on|tähän \w+ on) (?:jo )?(?:päättynyt|umpeutunut|sulkeutunut)\b|"
    r"\b(?:ilmoitus|työpaikka|paikka|tehtävä) (?:on (?:jo )?(?:vanhentunut|poistettu|täytetty|"
    r"poistunut)|ei ole enää)\b|\b(?:tjänsten|annonsen|jobbet) (?:är (?:redan )?(?:tillsatt|"
    r"borttagen|stängd)|finns inte längre|är inte längre)\b|\bansökningstiden har (?:gått ut|löpt)|"
    r"\b(?:stelle|anzeige) ist (?:nicht mehr|leider nicht mehr|bereits besetzt)\b",
    re.IGNORECASE,
)
_NOT_YET = re.compile(r"\b(?:when|once|as soon as|if|until|before|unless|kun|jos|när|om|sobald)\b")
_WORK_MODE = re.compile(
    r"\bhybrid (?:work\w*|model|role|position|set-?up|office)\b|\bwork\w* hybrid\b|"
    r"\b(?:fully|100 ?%) remote\b|\bremote(?:ly)?[- ](?:first|work\w*|role|position|friendly)\b|"
    r"\bwork (?:fully )?remotely\b|\bhybridi(?:työ|malli)\w*|\betätyö\w*",
    re.IGNORECASE,
)


# Why there's no ad: the page only fills itself in a browser, wants to see a person first, says
# that the job is gone, lists jobs, or is about something else.
type WhyNot = Literal["empty", "wall", "closed", "list", "other", "too_short", "too_long"]


class NoAd(Exception):
    """There's no ad in it that we can read. The message is for people."""

    def __init__(self, why: WhyNot, message: str, jobs: Sequence[OtherJob] = ()) -> None:
        super().__init__(message)
        self.why: WhyNot = why
        # The jobs on a list, so that people can say which one they mean.
        self.jobs = list(jobs)


@dataclass
class Look:
    ad: FoundAd
    # The page says that the job isn't open any more.
    closed: bool = False


def ad_on_page(content: bytes, url: str, today: date, *, charset: str | None = None) -> Look:
    page = parse_html(decoded(content, charset))
    site = urlsplit(url).netloc.removeprefix("www.")
    if page is None:
        raise NoAd("empty", f"{site} sent an empty page.")
    if is_endless(page):
        raise NoAd("too_long", f"The page of {site} is too long for one job ad.")
    heading = heading_of(page)
    try:
        posting = posting_on(page, url, heading)
    except SeveralJobs as several:
        raise _a_list(several.jobs or jobs_on(page, url)) from several
    others = jobs_on(page, url)
    around = read_page(page, url, heading)
    ad = posting or FoundAd()
    said, shown = len(html_to_text(ad.html)), pieces_to_html(around.pieces)
    if said < MIN_TEXT:
        # Without data for search engines, it has to look like an ad.
        if is_a_wall(heading, around.text):
            raise NoAd("wall", f"{site} wants to see a person before it shows the ad.")
        if not reads_like_an_ad(heading, shown, url):
            if _says_closed(around.text):
                raise NoAd("closed", f"{site} says that this job isn't open any more.")
            if others or (heading and lists_jobs(heading)):
                raise _a_list(others)
            if is_a_front_page(url):
                said = "That page isn't about one job. Open the job you mean, and add its address."
                raise NoAd("list", said)
            if len(html_to_text(shown)) < MIN_TEXT * 2:
                raise NoAd("empty", f"{site} only shows its ads in a browser.")
            raise NoAd("other", f"We don't see a job ad on this page of {site}.")
    ad.title = ad.title or around.title
    in_address = [label for label in site.split(".")[:-1] if len(label) > 3]
    facts = facts_in(around.text, hints=[*around.names, *in_address])
    ad.company = ad.company or facts.company or owner_of(site, around.names)
    if posting is None or said < min(MIN_TEXT, len(html_to_text(shown)) * _MOST_OF_IT):
        known = (ad.title, around.title, ad.company, ad.location, facts.location)
        ad.html = pieces_to_html(ad_alone(around.pieces, known))
    _complete(ad, facts, today)
    return Look(ad, closed=_says_closed(around.text) or _is_over(ad, today))


def ad_in_list(content: bytes, url: str, today: date, *, charset: str | None = None) -> Look | None:
    """The whole ad with this address, when a page with a list of jobs has it in its data."""
    page = parse_html(decoded(content, charset))
    ad = None if page is None or is_endless(page) else posting_for(page, url)
    if ad is None or len(words := html_to_text(ad.html)) < MIN_TEXT:
        return None
    # What else is on that page can be about any of its jobs, so only the ad's own words count.
    _complete(ad, facts_in(words), today)
    return Look(ad, closed=_is_over(ad, today))


def _a_list(jobs: Sequence[OtherJob]) -> NoAd:
    said = "That page lists several jobs. " + (
        "Which one do you mean?" if jobs else "Open the one you mean, and add its address."
    )
    return NoAd("list", said, jobs)


def ad_in_text(text: str, today: date, *, html: str | None = None) -> Look:
    """`html` is what the browser has for the same text, with its headings and lists."""
    text = even_out(text)
    if len(text) < MIN_TEXT:
        said = "That's too short for a job ad. Paste the whole ad, or its web address."
        raise NoAd("too_short", said)
    if len(text) > MAX_TEXT:
        raise NoAd("too_long", "That's too long for one job ad. Paste only the ad itself.")
    ad = FoundAd()
    facts = facts_in(text)
    pieces = _pieces(html, text) or _pieces(text_to_html(text), text) or []
    ad.html = pieces_to_html(ad_alone(pieces, (facts.title, facts.company, facts.location)))
    _complete(ad, facts, today)
    return Look(ad, closed=_says_closed(text) or _is_over(ad, today))


def decoded(content: bytes, charset: str | None = None) -> str:
    """Pages that say they're in another encoding are often in UTF-8 all the same."""
    stated = re.search(rb"<meta[^>]+charset=[\"']?\s*([\w-]+)", content[:4096], re.IGNORECASE)
    for name in ("utf-8-sig", charset, stated[1].decode() if stated else None):
        try:
            if name:
                return content.decode(name)
        except (UnicodeDecodeError, LookupError):
            continue
    return content.decode("cp1252", errors="replace")


def _pieces(html: str | None, text: str) -> list[Piece] | None:
    """The formatted copy, when it says the same as the text that the person saw."""
    page = parse_html(in_plain_letters(html)) if html else None
    if page is None or is_endless(page):
        return None
    pieces = pieces_of(page)
    length = len(fold(text))
    same = abs(sum(len(fold(piece.text)) + 1 for piece in pieces) - length) <= 0.2 * length
    return pieces if same else None


# The rest of the facts


def _complete(ad: FoundAd, facts: Facts, today: date) -> None:
    """Fill in from the words what nothing else has said."""
    words, said = html_to_text(ad.html), facts.said
    ad.fill_from(FoundAd(title=facts.title, company=facts.company, location=facts.location))
    if ad.title:
        ad.title = clean_title(ad.title, ad.company)
    blocks = parse_blocks(ad.html)
    # Many sites tell search engines a day that nobody has set, so the ad's own words go first.
    listed = ad.published_on or today
    closing = read_closing(blocks, listed) or read_closing(blocks, listed - _LATELY)
    if closing:
        ad.closes_on, ad.closing_text = closing.on, closing.text
    elif day := closing_day(said.get("closes_on", ""), listed):
        ad.closes_on = day
    where = place([ad.location] if ad.location else [])
    cue = _WORK_MODE.search(words)
    ad.fill_from(
        FoundAd(
            work_mode=work_mode_from(said.get("work_mode"))
            or work_mode_from(ad.title, ad.location, cue.group() if cue else None),
            employment_type=employment_type_from(ad.title)
            or employment_type_from(said.get("employment_type")),
            salary=read_salary(blocks, where.countries)
            or salary_from(said.get("salary", ""), where.countries),
            contacts=read_people(blocks),
            language=guess_language(words),
        )
    )


def _says_closed(text: str) -> bool:
    return any(
        len(line) <= 160 and _CLOSED.search(line) and not _NOT_YET.search(line.lower())
        for line in text.split("\n")
    )


def _is_over(ad: FoundAd, today: date) -> bool:
    return ad.closes_on is not None and ad.closes_on < today
