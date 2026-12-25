"""The data about a job that a page has for search engines (`JobPosting` from schema.org).

Google asks for it, so most job sites and many employers have it: as JSON in a script, or spread
over the page in attributes (microdata, or RDFa on some). Sites fill it in in their own ways: the
text can be HTML, HTML written as text, or text without a line break, and the country can be a
code, a name or an object. Nothing in here is trusted more than what a person sees on the page.
"""

import html
import json
import re
from collections.abc import Iterable, Iterator, Mapping
from typing import Any

from lxml.etree import _Element
from lxml.html import tostring

from landswell.ads.found import FoundAd, OtherJob
from landswell.ads.plain import text_to_html
from landswell.ads.tidy import parse_html, tidy_html
from landswell.reading.people import Contact
from landswell.reading.salary import Salary, salary_from
from landswell.sources.base import join_place, parse_time
from landswell.sources.locations import EUROPE, OUTSIDE_EUROPE, country_name
from landswell.sources.text import employment_type_from, fold, html_to_text
from landswell.sources.urls import canonical_url

# Fields that some sites keep apart from the text, with a heading for each.
_MORE_TEXT = {
    "responsibilities": "Responsibilities",
    "qualifications": "Qualifications",
    "skills": "Skills",
    "experienceRequirements": "Experience",
    "educationRequirements": "Education",
    "jobBenefits": "Benefits",
}
_LONGEST_FACT = 2_000
type Data = Mapping[str, Any]


class SeveralJobs(Exception):
    """The page lists several jobs, and none of them is the one it's about."""

    def __init__(self, jobs: list[OtherJob]) -> None:
        super().__init__()
        # Those with an address of their own.
        self.jobs = jobs


def posting_on(page: _Element, url: str, title: str | None) -> FoundAd | None:
    """The job that the page is about. `title` is the largest heading on it."""
    jobs = [*_from_json(page), *_from_attributes(page)]
    jobs = [job for job in jobs if _text(job.get("title")) or job.get("description")]
    distinct = {(fold(_text(job.get("title")) or ""), _address(job)): job for job in jobs}
    if not distinct:
        return None
    return _as_an_ad(_the_one(list(distinct.values()), url, title))


def posting_for(page: _Element, url: str) -> FoundAd | None:
    """The job with this address, on a page that lists it among others."""
    job = _with_address([*_from_json(page), *_from_attributes(page)], url)
    return _as_an_ad(job) if job else None


def _the_one(jobs: list[Data], url: str, title: str | None) -> Data:
    if len(jobs) == 1:
        return jobs[0]
    if job := _with_address(jobs, url):
        return job
    wanted = fold(title or "")
    same = [job for job in jobs if wanted and fold(_text(job.get("title")) or "") == wanted]
    if same:
        # The one with the most to read, when a page has its job twice.
        return max(same, key=lambda job: len(str(job.get("description") or "")))
    raise SeveralJobs(
        [
            OtherJob(name, address)
            for job in jobs
            if (name := _text(job.get("title"))) and (address := _address(job))
        ]
    )


def _with_address(jobs: Iterable[Data], url: str) -> Data | None:
    here = canonical_url(url)
    return next(
        (job for job in jobs if (said := _address(job)) and canonical_url(said) == here), None
    )


def _address(job: Data) -> str | None:
    said = job.get("url") or job.get("@id")
    return said if isinstance(said, str) and said.startswith("http") else None


# JSON in a script

_COMMENT = re.compile(
    r"^\s*(?:<!--|//\s*<!\[CDATA\[|/\*<!\[CDATA\[\*/)|(?:--!?>|//\s*\]\]>|/\*\]\]>\*/)\s*$"
)
_LAST_COMMA = re.compile(r",(\s*[}\]])")


def _from_json(page: _Element) -> Iterator[Data]:
    for script in page.iter("script"):
        if "ld+json" not in (script.get("type") or "").lower():
            continue
        data = _read_json(script.text or "")
        nodes = list(_objects(data))
        by_id = {str(node["@id"]): node for node in nodes if "@id" in node and not _points(node)}
        for node in nodes:
            if _is_a(node, "JobPosting"):
                yield {key: _resolved(value, by_id) for key, value in node.items()}


def _read_json(text: str) -> object:
    text = _COMMENT.sub("", text).strip()
    for attempt in (text, _LAST_COMMA.sub(r"\1", text), html.unescape(text)):
        try:
            return json.loads(attempt, strict=False)
        except (ValueError, RecursionError):
            continue
    return None


def _objects(data: object, depth: int = 0) -> Iterator[dict[str, Any]]:
    if depth > 8:
        return
    if isinstance(data, list):
        for each in data:
            yield from _objects(each, depth + 1)
    elif isinstance(data, dict):
        yield data
        for value in data.values():
            if isinstance(value, dict | list):
                yield from _objects(value, depth + 1)


def _is_a(node: Data, kind: str) -> bool:
    kinds = node.get("@type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    return any(isinstance(each, str) and re.split(r"[/#:]", each)[-1] == kind for each in kinds)


def _points(node: Data) -> bool:
    """Whether it only says where the real one is: {"@id": "#employer"}."""
    return "@id" in node and set(node) <= {"@id", "@type"}


def _resolved(value: object, by_id: Mapping[str, Data]) -> object:
    if isinstance(value, dict) and _points(value):
        return by_id.get(str(value["@id"]), value)
    return value


# Attributes on the page itself

_STYLES = (("itemscope", "itemtype", "itemprop"), ("typeof", "typeof", "property"))


def _from_attributes(page: _Element) -> Iterator[Data]:
    for scope, kind, name in _STYLES:
        for element in page.iter():
            if isinstance(element.tag, str) and "JobPosting" in (element.get(kind) or ""):
                yield _properties(element, scope, kind, name)


def _properties(element: _Element, scope: str, kind: str, name: str) -> dict[str, Any]:
    found: dict[str, Any] = {"@type": re.split(r"[/#:]", element.get(kind) or "")[-1]}
    waiting = list(reversed(element))
    while waiting:
        child = waiting.pop()
        if not isinstance(child.tag, str):
            continue
        inside = child.get(scope) is not None
        for key in (child.get(name) or "").split():
            key = key.rsplit(":", 1)[-1]
            value = _properties(child, scope, kind, name) if inside else _value(child, key)
            if key not in found:
                found[key] = value
            elif key in ("jobLocation", "employmentType"):
                before = found[key]
                found[key] = [*(before if isinstance(before, list) else [before]), value]
        if not inside:
            waiting += reversed(child)
    return found


def _value(element: _Element, key: str) -> str:
    if (said := element.get("content")) is not None:
        return said
    if element.tag in ("a", "link") and element.get("href"):
        return element.get("href") or ""
    if element.tag == "time" and element.get("datetime"):
        return element.get("datetime") or ""
    if key == "description" or key in _MORE_TEXT:
        return inner_html(element)
    return " ".join("".join(_strings(element)).split())


def _strings(element: _Element) -> Iterator[str]:
    yield from (str(text) for text in element.itertext())


def inner_html(element: _Element) -> str:
    parts = [html.escape(element.text or "")]
    parts += [str(tostring(child, encoding="unicode")) for child in element]
    return "".join(parts)


# What it says


def _as_an_ad(job: Data) -> FoundAd:
    title = _text(job.get("title")) or _text(job.get("name"))
    codes, location, remote = _places(job)
    published = parse_time(job.get("datePosted"))
    closes = parse_time(job.get("validThrough"))
    kinds = job.get("employmentType")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    said = " ".join(str(kind).replace("_", " ") for kind in kinds if kind)
    return FoundAd(
        html=tidy_html(_description(job)),
        title=title,
        company=_company(job.get("hiringOrganization")),
        location=location,
        work_mode="remote" if remote else None,
        # "Trainee" in the title says more than FULL_TIME.
        employment_type=employment_type_from(title or "")
        or employment_type_from(said.replace("INTERN", "internship")),
        published_on=published.date() if published else None,
        closes_on=closes.date() if closes else None,
        salary=_salary(job.get("baseSalary") or job.get("estimatedSalary"), codes),
        contacts=list(_contacts(job.get("applicationContact"))),
    )


def _text(value: object) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    if not isinstance(value, str):
        return None
    # Some sites escape a title twice: "R&amp;amp;D".
    said = html.unescape(html.unescape(value[:_LONGEST_FACT]))
    return " ".join(html_to_text(said).split()) or None


def _description(job: Data) -> str:
    parts = [_formatted(job.get("description"))]
    whole = _words(parts[0])
    for key, heading in _MORE_TEXT.items():
        more = _formatted(job.get(key))
        words = _words(more)
        # Often it's the same text once more.
        if len(words) > 40 and words[:200] not in whole:
            parts.append(f"<h3>{heading}</h3>{more}")
    return "".join(parts)


def _words(source: str) -> str:
    page = parse_html(source)
    return "" if page is None else fold(" ".join(_strings(page)))


_TAG = re.compile(r"<(?:p|br|ul|ol|li|div|h[1-6]|strong|b|span|em)\b", re.IGNORECASE)
_WRITTEN_TAG = re.compile(r"&(?:amp;)*lt;/?(?:p|br|ul|ol|li|div|h[1-6]|strong|b|span|em)\b", re.I)


def _formatted(value: object) -> str:
    """HTML, whatever the site sent: HTML, HTML written as text, or plain text."""
    if isinstance(value, list):
        return "".join(_formatted(each) for each in value)
    if not isinstance(value, str) or not value.strip():
        return ""
    for _ in range(2):
        if not _TAG.search(value) and _WRITTEN_TAG.search(value):
            value = html.unescape(value)
    return value if _TAG.search(value) else text_to_html(html.unescape(value))


def _company(value: object) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, dict):
        value = value.get("name") or value.get("legalName")
    name = _text(value)
    # What Google asks sites to write when the employer doesn't want to be named.
    return None if name is None or name.lower() in ("confidential", "n/a", "-") else name[:120]


def _places(job: Data) -> tuple[list[str], str | None, bool]:
    """The countries, the places in words, and whether the job is remote."""
    codes: list[str] = []
    named: list[str] = []
    places = job.get("jobLocation")
    for place in places if isinstance(places, list) else [places]:
        code, words = _place(place)
        if code and code not in codes:
            codes.append(code)
        if words and words not in named:
            named.append(words)
    remote = "telecommute" in str(job.get("jobLocationType") or "").lower()
    if remote and not named:
        areas = job.get("applicantLocationRequirements")
        for area in areas if isinstance(areas, list) else [areas]:
            code, words = _place(area)
            if words and words not in named:
                named.append(words)
    return codes, "; ".join(named[:6]) or None, remote


def _place(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, str):
        return None, _text(value)
    if not isinstance(value, dict):
        return None, None
    address = value.get("address")
    if isinstance(address, str):
        return None, _text(address)
    if isinstance(address, list):
        address = address[0] if address else None
    parts = address if isinstance(address, dict) else value
    country = parts.get("addressCountry")
    country = _text(country.get("name") if isinstance(country, dict) else country)
    code = country.upper() if country and len(country) == 2 else None
    known = code in EUROPE or code in OUTSIDE_EUROPE
    town = _text(parts.get("addressLocality")) or _text(parts.get("addressRegion"))
    if town:
        town = re.sub(r"^(?:sijainti|location|paikkakunta|ort|plats)\b[\s:]+", "", town, flags=re.I)
        town = town.title() if town.isupper() and len(town) > 3 else town
    words = join_place(town, country_name(code) if code and known else country)
    return (code if known else None), words or _text(value.get("name"))


_PER = {"HOUR": "hour", "DAY": "day", "WEEK": "week", "MONTH": "month", "YEAR": "year"}


def _salary(value: object, countries: list[str]) -> Salary | None:
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, str):
        return salary_from(value, countries)
    if not isinstance(value, dict):
        return None
    currency = value.get("currency") or value.get("salaryCurrency") or "EUR"
    amount = value.get("value", value)
    per = _PER.get(str(value.get("unitText") or "").upper())
    if isinstance(amount, dict):
        per = _PER.get(str(amount.get("unitText") or "").upper(), per)
        currency = amount.get("currency") or currency
        low, high = amount.get("minValue"), amount.get("maxValue")
        numbers = [low, high] if low or high else [amount.get("value")]
    else:
        numbers = [amount]
    said = [str(number).strip() for number in numbers if number not in (None, "", 0, "0")]
    if not said:
        return None
    amounts = " - ".join(f"{currency} {number}" for number in said)
    return salary_from(f"{amounts} per {per}" if per else amounts, countries)


def _contacts(value: object) -> Iterator[Contact]:
    for each in value if isinstance(value, list) else [value]:
        if isinstance(each, dict):
            email = (_text(each.get("email")) or "").removeprefix("mailto:") or None
            contact = Contact(_text(each.get("name")), None, email, _text(each.get("telephone")))
            if contact != Contact():
                yield contact
