"""Greenhouse job boards: boards-api.greenhouse.io, or boards.eu.greenhouse.io for boards
hosted in the EU."""

from typing import Any
from urllib.parse import quote

import httpx

from careerpilot.sources.base import (
    Board,
    NormalizedJob,
    SourceError,
    first_text,
    get,
    parse_time,
    without,
)
from careerpilot.sources.text import employment_type_from, unescape_html, work_mode_from

HOSTS = {"us": "https://boards-api.greenhouse.io", "eu": "https://boards.eu.greenhouse.io"}

# Custom fields some boards use for the kind of contract.
_TYPE_FIELDS = ("employment", "time type", "job type", "contract", "commitment")


class GreenhouseSource:
    ats = "greenhouse"

    def board_url(self, board: Board) -> str:
        return f"{HOSTS[board.region]}/v1/boards/{quote(board.token, safe='')}/jobs?content=true"

    async def fetch(self, client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
        response = await get(client, self.board_url(board), board)
        try:
            jobs = response.json()["jobs"]
        except (ValueError, KeyError, TypeError) as exc:
            raise SourceError("Greenhouse sent something we couldn't read.") from exc
        return [self.normalize(job) for job in jobs if job.get("id") and job.get("title")]

    def normalize(self, job: dict[str, Any]) -> NormalizedJob:
        location = first_text((job.get("location") or {}).get("name"))
        title = job["title"].strip()
        type_labels = [
            str(field.get("value"))
            for field in job.get("metadata") or []
            if isinstance(field, dict)
            and field.get("value")
            and any(name in str(field.get("name", "")).lower() for name in _TYPE_FIELDS)
        ]
        departments = [d.get("name") for d in job.get("departments") or [] if isinstance(d, dict)]
        return NormalizedJob(
            source="greenhouse",
            external_id=str(job["id"]),
            title=title,
            url=job.get("absolute_url") or "",
            description_html=unescape_html(job.get("content")),
            company_name=first_text(job.get("company_name")),
            department=first_text(*departments),
            locations=[location] if location else [],
            work_mode=work_mode_from(location, title),
            employment_type=employment_type_from(title) or employment_type_from(*type_labels),
            language=first_text(job.get("language")),
            published_at=parse_time(job.get("first_published") or job.get("updated_at")),
            raw=without(job, "content"),
        )
