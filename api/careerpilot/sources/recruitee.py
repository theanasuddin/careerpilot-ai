"""Recruitee career sites: {company}.recruitee.com/api/offers/."""

from typing import Any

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
from careerpilot.sources.text import employment_type_from

EMPLOYMENT: dict[str, EmploymentType] = {
    "fulltime": "full_time",
    "fulltime_permanent": "full_time",
    "fulltime_fixed_term": "contract",
    "parttime": "part_time",
    "parttime_permanent": "part_time",
    "parttime_fixed_term": "part_time",
    "freelance": "contract",
    "contract": "contract",
    "temporary": "contract",
    "internship": "internship",
    "traineeship": "internship",
}


class RecruiteeSource:
    ats = "recruitee"

    def board_url(self, board: Board) -> str:
        return f"https://{board.token}.recruitee.com/api/offers/"

    async def fetch(self, client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
        response = await get(client, self.board_url(board), board)
        try:
            offers = response.json()["offers"]
        except (ValueError, KeyError, TypeError) as exc:
            raise SourceError("Recruitee sent something we couldn't read.") from exc
        return [
            self.normalize(offer)
            for offer in offers
            if offer.get("id")
            and offer.get("title")
            and offer.get("status", "published") == "published"
        ]

    def normalize(self, offer: dict[str, Any]) -> NormalizedJob:
        title = offer["title"].strip()
        locations: list[str] = []
        codes: list[str] = []
        for place in offer.get("locations") or []:
            if not isinstance(place, dict):
                continue
            text = join_place(place.get("city"), place.get("state"), place.get("country"))
            if text:
                locations.append(text)
            if place.get("country_code"):
                codes.append(str(place["country_code"]))
        if not locations and first_text(offer.get("location")):
            locations.append(offer["location"].strip())
        if not codes and offer.get("country_code"):
            codes.append(str(offer["country_code"]))
        work_mode: WorkMode | None = None
        if offer.get("hybrid"):
            work_mode = "hybrid"
        elif offer.get("remote"):
            work_mode = "remote"
        elif offer.get("on_site"):
            work_mode = "onsite"
        return NormalizedJob(
            source="recruitee",
            external_id=str(offer["id"]),
            title=title,
            url=offer.get("careers_url") or "",
            apply_url=first_text(offer.get("careers_apply_url")),
            description_html=(offer.get("description") or "") + (offer.get("requirements") or ""),
            company_name=first_text(offer.get("company_name")),
            department=first_text(offer.get("department")),
            locations=locations,
            country_codes=codes,
            work_mode=work_mode,
            employment_type=employment_type_from(title)
            or EMPLOYMENT.get(str(offer.get("employment_type_code"))),
            published_at=parse_time(offer.get("published_at") or offer.get("created_at")),
            raw=without(offer, "description", "requirements", "translations", "open_questions"),
        )
