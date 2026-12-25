"""The ad on a web page, when the page has no data about its job, or too little.

Around an ad there are menus, a cookie notice, forms and other jobs. They give themselves away by
what their boxes are called, and because they're made of links. What's left has the ad in it: the
smallest part of the page that holds nearly all there is to read.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from itertools import islice
from urllib.parse import urljoin, urlsplit

from lxml.etree import _Element

from landswell.ads.facts import could_be_title
from landswell.ads.found import OtherJob
from landswell.ads.labels import is_a_term, is_button, label_kind
from landswell.ads.someone import names_someone
from landswell.ads.tidy import SKIPPED, Piece, pieces_of, says_more_than, text_of
from landswell.reading.roles import roles_in
from landswell.sources.text import fold

# Smaller parts than this hold less than nearly everything.
_NEARLY_ALL = 0.85
# A box with a telling name and more than this in it is the page itself. A page with a cookie
# notice often says so on its largest box.
_TOO_MUCH = 0.4
# Lines above the ad that can say where the job is, and lines beside or below it.
_ABOVE = 12
_BELOW = 60
# With this many links to jobs that look alike, a page has a list of them.
_A_LIST = 3
MOST_JOBS = 40
_MOST_LINKS = 3_000
_LARGEST_CARD = 80
_ON_A_CARD = {"h2", "h3", "h4", "h5"}
_MOST_HEADINGS = 60
_MOST_NAMES = 12
_LONGEST_NAME = 300

_NOT_THE_AD = {"nav", "dialog", "menu", "footer", "form"}
_ROLES = {"navigation", "dialog", "alertdialog", "search", "menu", "menubar", "contentinfo"}
_ALWAYS = (
    r"cookie\w*|consent\w*|gdpr|onetrust|cybot\w*|usercentrics|didomi|truste|breadcrumbs?|"
    r"newsletter|share|sharing|social|socials|skip|chat\w*|captcha|recaptcha"
)
_NAMES = re.compile(
    rf"\b(?:{_ALWAYS}|related|similar|recommend\w*|suggest\w*|navbar|navigation|nav|menu|"
    r"modal|popup|popover|overlay|toast|pagination|pager|login|signin|signup|subscribe|"
    r"footer|advert\w*|ads|promo\w*|teaser|carousel|other jobs|more jobs|latest jobs|"
    r"job alerts?)\b",
    re.IGNORECASE,
)
# Where a page has links to jobs that aren't on its list.
_OTHER_PLACES = re.compile(r"\b(?:related|similar|recommend\w*|breadcrumbs?)\b", re.IGNORECASE)
_MENUS = {"nav", "footer"}
# What sites write about jobs: "/blog/job-description/backend-developer"
_ARTICLES = re.compile(
    r"/(?:blogs?|blogi|news|uutiset|nyheter|articles?|artikkelit|artiklar|guides?|stories|"
    r"magazine|podcasts?)/",
    re.IGNORECASE,
)
_NOTICE = re.compile(rf"\b(?:{_ALWAYS})\b", re.IGNORECASE)
# From here on it's about other jobs.
_OTHERS = re.compile(
    r"^(?:similar|related|other|more|recommended|latest|further) (?:open )?"
    r"(?:jobs?|positions?|roles?|vacanc\w+|openings?|opportunit\w+|careers?)\b|"
    r"^(?:people also viewed|you (?:might|may) also (?:like|be interested).*|"
    r"jobs? (?:you may|you might|like this|for you|near).*|more from .{2,40}|explore more.*|"
    r"see (?:also|more jobs).*|get notified.*|set alert.*|create (?:a )?job alert.*|"
    r"samankaltais\w+.*|muita (?:avoimia )?(?:työpaikkoja|tehtäviä).*|lisää työpaikkoja.*|"
    r"katso myös.*|liknande (?:jobb|tjänster|annonser).*|fler (?:lediga )?jobb.*|"
    r"andra (?:jobb|lediga).*|ähnliche (?:jobs|stellen).*|weitere (?:jobs|stellen).*|"
    r"lignende (?:jobs?|stillinger).*|flere (?:jobs?|stillinger).*)$",
    re.IGNORECASE,
)
_SEPARATORS = re.compile(r"(?<!\s)\s++(?:[|\u00b7\u2022\u00bb\u203a\u2013\u2014-]|::)\s++|::")
_AROUND_NAMES = re.compile(
    rf"{_SEPARATORS.pattern}|,|(?<!\s)\s++(?:at|hos|bei|hiring)\s++", re.IGNORECASE
)


@dataclass
class PageAd:
    title: str | None = None
    # The ad by itself.
    pieces: list[Piece] = field(default_factory=list)
    # The ad with the lines above and beside it.
    text: str = ""
    # Names in the title of the page. One of them may be the employer's.
    names: list[str] = field(default_factory=list)


def heading_of(page: _Element) -> str | None:
    """The title of the job that the page is about."""
    body = page.find("body")
    return None if body is None else _heading(body, list(islice(_names_of(page), _MOST_NAMES)))


def read_page(page: _Element, url: str, heading: str | None) -> PageAd:
    """`heading` is what `heading_of` says about the page. The page is taken apart on the way."""
    body = page.find("body")
    if body is None:
        return PageAd(title=heading)
    names = [*islice(_names_of(page), _MOST_NAMES), *islice(_site_names(page), _MOST_NAMES)]
    _drop_noise(body)
    pieces = pieces_of(body)
    inside = set(_main_part(body).iter())
    ad = [index for index, piece in enumerate(pieces) if piece.source in inside]
    if not ad:
        return PageAd(title=heading, names=_others_named(names, heading))
    above = _above(pieces[: ad[0]], heading)
    main = list(_without_others(pieces[ad[0] : ad[-1] + 1]))
    below = list(_without_others(pieces[ad[-1] + 1 :]))[:_BELOW]
    lines = [piece.text for piece in [*above, *main, *below] if not is_button(piece.text)]
    return PageAd(
        title=heading,
        pieces=main,
        text="\n".join([heading, *lines] if heading else lines),
        names=_others_named(names, heading),
    )


def jobs_on(page: _Element, url: str) -> list[OtherJob]:
    """The jobs that a page links to, when it's a list of them. The addresses of jobs look alike
    and have a number or a title in them, which tells them from a menu with kinds of work."""
    alike: dict[tuple[str, int, str], dict[str, OtherJob]] = defaultdict(dict)
    elsewhere: dict[_Element, bool] = {}
    for link in islice(page.iter("a"), _MOST_LINKS):
        place = (link.get("href") or "").strip()
        address = urljoin(url, place).split("#")[0]
        parts = urlsplit(address)
        if not place or parts.scheme not in ("http", "https") or address == url.split("#")[0]:
            continue
        if _ARTICLES.search(parts.path) or _is_elsewhere(link.getparent(), elsewhere):
            continue
        *folders, name = parts.path.strip("/").split("/")
        is_a_job = re.search(r"\d{4}|[^_-][_-]+[^_-]+[_-]+[^_-]", f"{name}?{parts.query}"[:300])
        title = _title_of(link)
        if is_a_job and title and (names_someone(title) or roles_in(title)):
            kind = (parts.netloc, len(folders), folders[0] if folders else "")
            alike[kind].setdefault(address, OtherJob(title, address))
    jobs = list(max(alike.values(), key=len, default={}).values())
    return jobs[:MOST_JOBS] if len(jobs) >= _A_LIST else []


def _is_elsewhere(box: _Element | None, known: dict[_Element, bool]) -> bool:
    """In a menu, or among jobs like this one. `known` is what we've found out about boxes."""
    around: list[_Element] = []
    while box is not None and box not in known:
        around.append(box)
        box = box.getparent()
    said = box is not None and known[box]
    for each in reversed(around):
        said = said or each.tag in _MENUS or _OTHER_PLACES.search(_name(each)) is not None
        known[each] = said
    return said


def _boxes(element: _Element) -> Iterator[_Element]:
    """Those around it, up to the page itself."""
    while (element := element.getparent()) is not None and element.tag != "body":
        yield element


def _title_of(link: _Element) -> str | None:
    """The title of a job on its card, which can be one large link or have one that only says
    "Read more"."""
    lines = [line for piece in pieces_of(link) for line in piece.text.split("\n")]
    lines += [link.get("aria-label") or "", link.get("title") or ""]
    for card in islice(_boxes(link), 3):
        inside = islice(card.iter(), _LARGEST_CARD)
        heading = next((each for each in inside if each.tag in _ON_A_CARD), None)
        if heading is not None:
            lines.append(text_of(heading))
            break
    lines = [" ".join(line.split()) for line in lines]
    return next((line for line in lines if could_be_title(line)), None)


# What the page is called


def _names_of(page: _Element) -> Iterator[str]:
    """What the page says it's about, for other programs and for the tab."""
    for meta in page.iter("meta"):
        name = (meta.get("property") or meta.get("name") or "").lower()
        if name in ("og:title", "twitter:title") and (said := meta.get("content")):
            yield " ".join(said.split())[:_LONGEST_NAME]
    for title in page.iter("title"):
        if said := text_of(title):
            yield said[:_LONGEST_NAME]


def _site_names(page: _Element) -> Iterator[str]:
    for meta in page.iter("meta"):
        name = (meta.get("property") or meta.get("name") or "").lower()
        if name in ("og:site_name", "application-name") and (said := meta.get("content")):
            yield " ".join(said.split())[:_LONGEST_NAME]


def _heading(body: _Element, names: Collection[str]) -> str | None:
    """The heading that the page and its tab have in common, or else the first that reads like
    the title of a job."""
    said = [text_of(heading) for heading in islice(body.iter("h1"), _MOST_HEADINGS)]
    said += [text_of(heading) for heading in islice(body.iter("h2"), _MOST_HEADINGS)]
    said = [heading for heading in said if 3 <= len(heading) <= 200 and not is_button(heading)]
    known = [f" {fold(name)} " for name in names]
    for heading in said:
        if any(f" {fold(heading)} " in name for name in known) and roles_in(heading):
            return heading
    for heading in said:
        if could_be_title(heading):
            return heading
    for name in names:
        for part in _SEPARATORS.split(name):
            if could_be_title(part):
                return part.strip()
    # A kind of work that we don't know, on a page that has it as its only large heading.
    first = [text_of(heading) for heading in islice(body.iter("h1"), _MOST_HEADINGS)]
    first = [heading for heading in first if 3 <= len(heading) <= 120]
    return first[0] if len(first) == 1 else None


def _others_named(names: Collection[str], heading: str | None) -> list[str]:
    """Names in the title of the page: "Backend Developer - Kaarnavene Labs | Jobs"."""
    parts = Counter[str]()
    for name in names:
        rest = name.replace(heading, " | ") if heading else name
        for part in _AROUND_NAMES.split(rest):
            part = part.strip(" -\u2013\u2014|,:@")
            if 2 <= len(part) <= 60 and not roles_in(part) and not is_button(part):
                parts[part] += 1
    return list(parts)


# Which part of the page is the ad


def _drop_noise(body: _Element) -> None:
    whole = len(text_of(body)) or 1
    for element in list(body.iter()):
        if element is body or not isinstance(element.tag, str) or element.getparent() is None:
            continue
        if _is_a_notice(element) or (
            _is_noise(element) and not says_more_than(element, round(whole * _TOO_MUCH))
        ):
            _drop(element)


def _is_a_notice(element: _Element) -> bool:
    """About cookies and the like. It can be longer than the ad."""
    if element.tag in ("main", "article") or not _NOTICE.search(_name(element)):
        return False
    return element.find(".//h1") is None and element.find(".//main") is None


def _is_noise(element: _Element) -> bool:
    if element.tag in _NOT_THE_AD or (element.get("role") or "").lower() in _ROLES:
        return True
    return bool(_NAMES.search(_name(element)))


def _name(element: _Element) -> str:
    """The class, the id and the label of a box, in separate words: "job-similarJobs__list" is
    "job similar Jobs list"."""
    said = " ".join(element.get(name) or "" for name in ("class", "id", "aria-label"))
    if len(said) > 1_000:
        return ""
    return re.sub(r"[-_:/]+", " ", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", said))


def _drop(element: _Element) -> None:
    """Take a box out of the page, and leave the words that come after it."""
    parent = element.getparent()
    if parent is None:
        return
    if element.tail:
        before = element.getprevious()
        if before is None:
            parent.text = (parent.text or "") + element.tail
        else:
            before.tail = (before.tail or "") + element.tail
    parent.remove(element)


def _main_part(body: _Element) -> _Element:
    weights = _weights(body)
    whole, here = weights[body], body
    while True:
        best = max(here, key=lambda child: weights.get(child, 0), default=None)
        if best is None or weights.get(best, 0) < whole * _NEARLY_ALL:
            return here
        here = best


def _weights(body: _Element) -> dict[_Element, int]:
    """How much there is to read in each part, not counting links."""
    weights: dict[_Element, int] = {}
    for element in reversed(list(body.iter())):
        if not isinstance(element.tag, str):
            continue
        said = len((element.text or "").strip())
        for child in element:
            said += weights.get(child, 0) + len((child.tail or "").strip())
        weights[element] = 0 if element.tag in SKIPPED or element.tag == "a" else said
    return weights


# Which lines belong to it


def _above(pieces: list[Piece], heading: str | None) -> list[Piece]:
    """The lines between the title and the ad. The employer is often right above the title."""
    title = next((index for index, piece in enumerate(pieces) if piece.text == heading), None)
    if title is None:
        return pieces[-_ABOVE:]
    return [*pieces[max(0, title - 2) : title], *pieces[title + 1 :][:_ABOVE]]


def _without_others(pieces: list[Piece]) -> Iterator[Piece]:
    """Up to where the page goes on to other jobs."""
    whole, read = sum(len(piece.text) for piece in pieces), 0
    for piece in pieces:
        about_others = len(piece.text) <= 80 and _OTHERS.match(piece.text.strip(" :"))
        if about_others and read > (whole - read) / 2:
            return
        yield piece
        read += len(piece.text)


def ad_alone(pieces: list[Piece], known: Collection[str | None]) -> list[Piece]:
    """The ad without what the app shows above it, such as the title and the place, without
    buttons, and without the other jobs below it. `known` is what we've found out."""
    facts = {fold(fact) for fact in known if fact}
    begins = 0
    for index, piece in enumerate(pieces[:_ABOVE]):
        parts = [part.strip() for part in re.split(r"[\u00b7|\n]", piece.text) if part.strip()]
        if all(is_button(part) or _says_only(part, facts) for part in parts):
            begins = index + 1
        elif len(piece.text) > 90 or piece.tag != "p":
            break
    return [piece for piece in _without_others(pieces[begins:]) if not is_button(piece.text)]


def _says_only(line: str, facts: Collection[str]) -> bool:
    """ "Backend Developer at Kaarnavene Labs, Tampere", when we know all three."""
    label, _, value = line.partition(":")
    rest = f" {fold(value if label_kind(label) else line)} "
    for fact in sorted(facts, key=len, reverse=True):
        rest = rest.replace(f" {fact} ", " ")
    left = [
        word for word in rest.split() if word not in ("at", "in", "hos", "i", "bei", "oy", "ab")
    ]
    return not left or is_a_term(" ".join(left))
