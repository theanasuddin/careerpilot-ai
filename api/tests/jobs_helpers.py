"""Building companies and board postings for job tests."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from landswell.ads.plain import text_to_html
from landswell.db.models import Company
from landswell.sources.base import NormalizedJob

AD = (
    "<p>You will design and run the data platform behind our delivery network, working "
    "with Python, SQL and Kafka in a team of eight engineers.</p>"
)


def an_ad(title: str, company: str, text: str, **facts: Any) -> dict[str, Any]:
    """What the web app sends to add a job from the text of its ad."""
    return {"title": title, "company": company, "html": text_to_html(text), **facts}


async def add_company(session: AsyncSession, slug: str = "wolt", **fields: Any) -> Company:
    values: dict[str, Any] = {
        "name": slug.title(),
        "ats": "greenhouse",
        "board_token": slug,
        "on_watchlist": True,
    }
    values.update(fields)
    company = Company(slug=slug, **values)
    session.add(company)
    await session.commit()
    return company


def posting(external_id: str = "1", **fields: Any) -> NormalizedJob:
    values: dict[str, Any] = {
        "source": "greenhouse",
        "title": "Data Engineer",
        "url": f"https://job-boards.greenhouse.io/wolt/jobs/{external_id}",
        "description_html": AD,
        "locations": ["Helsinki, Finland"],
        "work_mode": "hybrid",
        "employment_type": "full_time",
        "published_at": datetime(2026, 12, 1, tzinfo=UTC),
    }
    values.update(fields)
    return NormalizedJob(external_id=external_id, **values)
