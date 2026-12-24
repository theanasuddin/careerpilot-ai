"""How well the rules read ads.

Each ad in `data/ads` is made up, with its answers under `[expected]`. The lines that count as
must-haves or as a plus are marked in the ad itself, with `data-is`.
"""

import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, time
from functools import cached_property
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from careerpilot.db.models import Job
from careerpilot.jobs.reading import read_ad
from careerpilot.reading.skills import slugify
from careerpilot.sources.text import guess_language, html_to_text, sanitize_html

ADS = Path(__file__).parent / "data" / "ads"

# What we ask about every ad, with the name in the report.
FIELDS = {
    "must": "Lines with a must-have",
    "nice": "Lines with a plus",
    "must_skills": "Skills they need",
    "nice_skills": "Skills that are a plus",
    "languages": "Languages",
    "finnish": "Whether they need Finnish",
    "years": "Years of experience",
    "seniority": "Level",
    "degree": "Degree",
    "conditions": "Work permit, citizenship, clearance",
    "roles": "Kind of work",
    "closes": "Last day to apply",
}


@dataclass(frozen=True)
class Ad:
    name: str
    title: str
    company: str
    html: str
    listed: datetime
    expected: Mapping[str, frozenset[str]]

    @cached_property
    def job(self) -> Job:
        """The ad as a job board's connector would store it."""
        html = sanitize_html(self.html)
        text = html_to_text(html)
        return Job(
            id=0, title=self.title, company_name=self.company, description_html=html,
            description_text=text, language=guess_language(text), listed_at=self.listed,
            cities=[], countries=[],
        )  # fmt: skip

    @cached_property
    def found(self) -> Mapping[str, frozenset[str]]:
        return answers(read_ad(self.job))

    def wrong(self) -> list[str]:
        return [field for field in FIELDS if self.found[field] != self.expected[field]]


def read_ads() -> list[Ad]:
    return [read_ad_file(path) for path in sorted(ADS.glob("*.toml"))]


def read_ad_file(path: Path) -> Ad:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    marked = _Marked()
    marked.feed(data["html"])
    given = data["expected"]
    expected = {
        "must": frozenset(marked.lines["must"]),
        "nice": frozenset(marked.lines["nice"]),
        "must_skills": frozenset(map(slugify, given.pop("must_skills", []))),
        "nice_skills": frozenset(map(slugify, given.pop("nice_skills", []))),
        "languages": frozenset(given.pop("languages", [])),
        "conditions": frozenset(given.pop("conditions", [])),
        "roles": frozenset(given.pop("roles", [])),
        "degree": _one(_degree(given.pop("degree", None))),
    }
    for field in ("finnish", "years", "seniority", "closes"):
        expected[field] = _one(given.pop(field, None))
    if given:
        raise ValueError(f"{path.name} expects something we don't ask about: {', '.join(given)}")
    listed = datetime.combine(data["listed"], time(9), UTC)
    return Ad(path.stem, data["title"], data["company"], data["html"], listed, expected)


def answers(row: Mapping[str, Any]) -> dict[str, frozenset[str]]:
    """What our rules said about an ad, in the terms of `FIELDS`."""
    return {
        "must": frozenset(line["text"] for line in row["must"]),
        "nice": frozenset(line["text"] for line in row["nice"]),
        "must_skills": frozenset(row["must_skills"]),
        "nice_skills": frozenset(row["nice_skills"]),
        "languages": frozenset(
            f"{'|'.join(sorted(each['codes']))} {each['need']}" for each in row["languages"]
        ),
        "conditions": frozenset(each["kind"] for each in row["conditions"]),
        "roles": frozenset(row["roles"]),
        "degree": _one(_degree(row["degree"])),
        "finnish": _one(row["finnish"]),
        "years": _one(row["years"]),
        "seniority": _one(row["seniority"]),
        "closes": _one(row["closes_on"]),
    }


def _one(value: object) -> frozenset[str]:
    return frozenset() if value is None else frozenset([str(value)])


def _degree(need: Mapping[str, Any] | None) -> str | None:
    if need is None:
        return None
    ways_in = " or experience" if need["or_experience"] else ""
    return f"{need['level']}{ways_in}, {'required' if need['required'] else 'a plus'}"


class _Marked(HTMLParser):
    """Collects the text of everything with a `data-is`."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: dict[str, list[str]] = {"must": [], "nice": []}
        self._open: list[str | None] = []

    def handle_starttag(self, tag: str, attrs: Iterable[tuple[str, str | None]]) -> None:
        if tag == "br":
            return
        kind = dict(attrs).get("data-is")
        self._open.append(kind)
        if kind:
            self.lines[kind].append("")

    def handle_endtag(self, tag: str) -> None:
        self._open.pop()

    def handle_data(self, data: str) -> None:
        kind = next((kind for kind in self._open if kind), None)
        if kind:
            self.lines[kind][-1] += data
