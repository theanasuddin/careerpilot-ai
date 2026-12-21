"""Teamtailor career sites, read from their RSS feed (/jobs.rss)."""

from typing import Any
from xml.etree.ElementTree import Element

import httpx
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from careerpilot.sources.base import (
    Board,
    NormalizedJob,
    SourceError,
    WorkMode,
    first_text,
    get,
    join_place,
    parse_time,
)
from careerpilot.sources.text import employment_type_from, work_mode_from

TT = "{https://teamtailor.com/locations}"
REMOTE_STATUS: dict[str, WorkMode] = {
    "none": "onsite",
    "onsite": "onsite",
    "hybrid": "hybrid",
    "fully": "remote",
    "temporary": "remote",
}


def host_for(token: str) -> str:
    """Most sites live at {token}.teamtailor.com; some on the employer's own domain."""
    return token if "." in token else f"{token}.teamtailor.com"


def _text(element: Element | None, tag: str) -> str | None:
    if element is None:
        return None
    child = element.find(tag)
    return first_text(child.text if child is not None else None)


class TeamtailorSource:
    ats = "teamtailor"

    def board_url(self, board: Board) -> str:
        return f"https://{host_for(board.token)}/jobs.rss"

    async def fetch(self, client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
        response = await get(client, self.board_url(board), board)
        try:
            root = ElementTree.fromstring(response.content)
        except (ElementTree.ParseError, DefusedXmlException) as exc:
            raise SourceError("Teamtailor sent something we couldn't read.") from exc
        channel = root.find("channel")
        if channel is None:
            raise SourceError("Teamtailor sent something we couldn't read.")
        company = _text(channel, "title")
        jobs = [self.normalize(item, company) for item in channel.findall("item")]
        return [job for job in jobs if job.external_id and job.title]

    def normalize(self, item: Element, company: str | None) -> NormalizedJob:
        title = _text(item, "title") or ""
        locations: list[str] = []
        for place in item.findall(f"{TT}locations/{TT}location"):
            text = join_place(*(_text(place, f"{TT}{tag}") for tag in ("name", "city", "country")))
            if text:
                locations.append(text)
        remote = (_text(item, "remoteStatus") or "").lower()
        raw: dict[str, Any] = {
            "guid": _text(item, "guid"),
            "link": _text(item, "link"),
            "pubDate": _text(item, "pubDate"),
            "remoteStatus": remote or None,
            "department": _text(item, f"{TT}department"),
            "role": _text(item, f"{TT}role"),
            "locations": locations,
        }
        return NormalizedJob(
            source="teamtailor",
            external_id=_text(item, "guid") or _text(item, "link") or "",
            title=title,
            url=_text(item, "link") or "",
            description_html=_text(item, "description") or "",
            company_name=_text(item, "company_name") or company,
            department=_text(item, f"{TT}department"),
            locations=locations,
            work_mode=REMOTE_STATUS.get(remote) or work_mode_from(*locations, title),
            employment_type=employment_type_from(title, _text(item, f"{TT}role")),
            published_at=parse_time(_text(item, "pubDate")),
            raw=raw,
        )
