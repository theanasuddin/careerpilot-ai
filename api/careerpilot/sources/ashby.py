"""Ashby job boards through the public posting API."""

from typing import Any
from urllib.parse import quote

import httpx

from careerpilot.sources.base import (
    Board,
    EmploymentType,
    NormalizedJob,
    SourceError,
    WorkMode,
    first_text,
    get,
    join_place,
    parse_time,
    without,
)
from careerpilot.sources.text import employment_type_from, work_mode_from

API = "https://api.ashbyhq.com/posting-api/job-board"
WORKPLACE: dict[str, WorkMode] = {"OnSite": "onsite", "Hybrid": "hybrid", "Remote": "remote"}
EMPLOYMENT: dict[str, EmploymentType] = {
    "FullTime": "full_time",
    "PartTime": "part_time",
    "Intern": "internship",
    "Contract": "contract",
    "Temporary": "contract",
}


class AshbySource:
    ats = "ashby"

    def board_url(self, board: Board) -> str:
        return f"{API}/{quote(board.token, safe='')}?includeCompensation=true"

    async def fetch(self, client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
        response = await get(client, self.board_url(board), board)
        try:
            jobs = response.json()["jobs"]
        except (ValueError, KeyError, TypeError) as exc:
            raise SourceError("Ashby sent something we couldn't read.") from exc
        return [
            self.normalize(job)
            for job in jobs
            if job.get("id") and job.get("title") and job.get("isListed", True)
        ]

    def normalize(self, job: dict[str, Any]) -> NormalizedJob:
        title = job["title"].strip()
        places: list[dict[str, Any]] = [
            {"location": job.get("location"), "address": job.get("address")},
            *(job.get("secondaryLocations") or []),
        ]
        locations: list[str] = []
        for place in places:
            postal = ((place.get("address") or {}).get("postalAddress")) or {}
            text = join_place(
                place.get("location"), postal.get("addressLocality"), postal.get("addressCountry")
            )
            if text:
                locations.append(text)
        work_mode = WORKPLACE.get(str(job.get("workplaceType")))
        if work_mode is None and job.get("isRemote"):
            work_mode = "remote"
        return NormalizedJob(
            source="ashby",
            external_id=str(job["id"]),
            title=title,
            url=job.get("jobUrl") or "",
            apply_url=first_text(job.get("applyUrl")),
            description_html=job.get("descriptionHtml") or "",
            department=first_text(job.get("team"), job.get("department")),
            locations=locations,
            work_mode=work_mode or work_mode_from(*locations, title),
            employment_type=employment_type_from(title)
            or EMPLOYMENT.get(str(job.get("employmentType"))),
            published_at=parse_time(job.get("publishedAt")),
            raw=without(job, "descriptionHtml", "descriptionPlain"),
        )
