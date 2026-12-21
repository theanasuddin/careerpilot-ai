"""Lever postings: api.lever.co, or api.eu.lever.co for accounts hosted in the EU."""

import html
from typing import Any
from urllib.parse import quote

import httpx

from careerpilot.sources.base import (
    Board,
    NormalizedJob,
    SourceError,
    WorkMode,
    first_text,
    get,
    parse_time,
    without,
)
from careerpilot.sources.text import employment_type_from, work_mode_from

HOSTS = {"us": "https://api.lever.co", "eu": "https://api.eu.lever.co"}
WORKPLACE: dict[str, WorkMode] = {"onsite": "onsite", "hybrid": "hybrid", "remote": "remote"}
_LONG_FIELDS = (
    "description",
    "descriptionPlain",
    "descriptionBody",
    "descriptionBodyPlain",
    "opening",
    "openingPlain",
    "lists",
    "additional",
    "additionalPlain",
)


class LeverSource:
    ats = "lever"

    def board_url(self, board: Board) -> str:
        return f"{HOSTS[board.region]}/v0/postings/{quote(board.token, safe='')}?mode=json"

    async def fetch(self, client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
        response = await get(client, self.board_url(board), board)
        try:
            postings = response.json()
        except ValueError as exc:
            raise SourceError("Lever sent something we couldn't read.") from exc
        if not isinstance(postings, list):
            raise SourceError("Lever sent something we couldn't read.")
        return [self.normalize(p) for p in postings if p.get("id") and p.get("text")]

    def normalize(self, posting: dict[str, Any]) -> NormalizedJob:
        categories = posting.get("categories") or {}
        title = posting["text"].strip()
        locations = [
            text
            for text in dict.fromkeys(
                [*(categories.get("allLocations") or []), categories.get("location")]
            )
            if isinstance(text, str) and text.strip()
        ]
        country = first_text(posting.get("country"))
        return NormalizedJob(
            source="lever",
            external_id=str(posting["id"]),
            title=title,
            url=posting.get("hostedUrl") or "",
            apply_url=first_text(posting.get("applyUrl")),
            description_html=self.description(posting),
            department=first_text(categories.get("team"), categories.get("department")),
            locations=locations,
            country_codes=[country] if country else [],
            work_mode=WORKPLACE.get(str(posting.get("workplaceType")))
            or work_mode_from(*locations, title),
            employment_type=employment_type_from(title)
            or employment_type_from(categories.get("commitment")),
            published_at=parse_time(posting.get("createdAt")),
            raw=without(posting, *_LONG_FIELDS),
        )

    @staticmethod
    def description(posting: dict[str, Any]) -> str:
        """Lever splits an ad into an intro, titled lists and a closing part."""
        parts = [posting.get("description") or ""]
        for section in posting.get("lists") or []:
            if not isinstance(section, dict):
                continue
            heading = html.escape((section.get("text") or "").strip())
            if heading:
                parts.append(f"<h3>{heading}</h3>")
            parts.append(f"<ul>{section.get('content') or ''}</ul>")
        parts.append(posting.get("additional") or "")
        return "".join(parts)
