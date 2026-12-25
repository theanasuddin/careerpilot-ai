"""Jobs that people add: first a look at what they give us, then the job itself.

Nothing is stored before they've seen what we found, except for a job on a board that we can
read: that one comes in with the rest of its board, for everyone.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator, Sequence
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy import select

from landswell.ads.files import MOST_FILES, Drawn, open_files
from landswell.ads.found import FoundAd
from landswell.api.job_views import find_job, job_out, summary
from landswell.api.schemas import (
    ERROR_RESPONSES,
    ContactOut,
    ErrorOut,
    FoundAdOut,
    JobFactsIn,
    JobIn,
    JobOut,
    LookIn,
    LookOut,
    OtherJobOut,
    PageIn,
)
from landswell.applications import board
from landswell.core.auth import CurrentUser, CurrentUserDep
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.core.outside import Outside
from landswell.db import repositories
from landswell.db.models import Job
from landswell.db.usage import DAILY_LIMITS, give_back, use_one
from landswell.documents.extract import UnreadableFile
from landswell.jobs.added import NotAnAd, add_job, correct_job
from landswell.jobs.finding import (
    Found,
    link_in,
    look_at_file,
    look_at_link,
    look_at_page,
    look_at_pictures,
    look_at_text,
)
from landswell.jobs.search import read_viewer
from landswell.reading.people import Contact
from landswell.reading.salary import salary_said
from landswell.sources.base import make_client
from landswell.sources.locations import place

router = APIRouter(tags=["jobs"], responses=ERROR_RESPONSES)


async def open_outside() -> AsyncIterator[Outside]:
    async with Outside() as outside:
        yield outside


OutsideDep = Annotated[Outside, Depends(open_outside)]

_LIMITED: dict[int | str, dict[str, Any]] = {
    429: {"model": ErrorOut, "description": "Today's share is used up"}
}
_NOT_THEIRS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorOut, "description": "No such job among those they added"}
}


# A look


@router.post("/jobs/look", responses=_LIMITED)
async def look(
    body: LookIn, user: CurrentUserDep, session: SessionDep, outside: OutsideDep
) -> LookOut:
    """The job in a link or in the text of an ad. Without one, the answer says why."""
    link = link_in(body.text)
    if link is None:
        found = await look_at_text(session, user.id, body.text, html=body.html)
        return await _look_out(session, user, found)
    if user.in_demo:
        raise ApiError(
            403,
            "demo",
            "The demo doesn't open links. Paste the text of the ad instead, and you'll see how "
            "Mira fits.",
        )
    await repositories.get_or_create_profile(session, user.id, user.email)
    if not await use_one(session, user.id, "open_link"):
        raise ApiError(
            429,
            "daily_limit",
            f"You've had {DAILY_LIMITS['open_link']} links opened today. You can still paste the "
            "text of an ad.",
        )
    await session.commit()
    async with make_client() as client:
        found = await look_at_link(
            session, client, outside, user.id, link, listed_on=body.listed_on
        )
    await session.commit()
    return await _look_out(session, user, found)


@router.post("/jobs/look/page")
async def look_at_their_page(body: PageIn, user: CurrentUserDep, session: SessionDep) -> LookOut:
    """The same for a page that someone's own browser has open. Many sites turn programs away,
    and some only write their ads once they're in a browser."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    async with make_client() as client:
        found = await look_at_page(
            session, None if user.in_demo else client, user.id, body.url, body.html.encode()
        )
    await session.commit()
    return await _look_out(session, user, found)


# Vercel lets no more than 4.5 MB through.
MOST_BYTES = 4_000_000


@router.post("/jobs/look/files", responses=_LIMITED)
async def look_at_their_files(
    request: Request,
    files: Annotated[list[UploadFile], File(max_length=MOST_FILES)],
    user: CurrentUserDep,
    session: SessionDep,
) -> LookOut:
    """The same for a file, or for several pictures of one ad. None of them is kept."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    try:
        opened = await asyncio.to_thread(open_files, await _contents(files))
    except UnreadableFile as exc:
        return await _look_out(session, user, Found(why="unreadable", said=str(exc)))
    if not isinstance(opened, Drawn):
        return await _look_out(session, user, await look_at_file(session, user.id, opened))
    if user.in_demo:
        raise ApiError(
            403,
            "demo",
            "A model reads pictures, and the demo doesn't ask one. Paste the text of an ad "
            "instead, and you'll see how Mira fits.",
        )
    if not await use_one(session, user.id, "read_picture"):
        raise ApiError(
            429,
            "daily_limit",
            f"You've had {DAILY_LIMITS['read_picture']} pictures read today. You can still paste "
            "the text of an ad.",
        )
    settings = request.app.state.settings
    found = await look_at_pictures(session, settings, user.id, opened.pictures)
    if found.why == "busy":
        await give_back(session, user.id, "read_picture")
    await session.commit()
    return await _look_out(session, user, found)


async def _contents(files: Sequence[UploadFile]) -> list[bytes]:
    contents: list[bytes] = []
    left = MOST_BYTES
    for file in files:
        contents.append(await file.read(left + 1))
        left -= len(contents[-1])
        if left < 0:
            raise ApiError(422, "file_too_large", "That's over 4 MB. Try a smaller file.")
    return contents


async def _look_out(session: SessionDep, user: CurrentUser, found: Found) -> LookOut:
    job = None
    if found.job_id is not None:
        viewer = await read_viewer(session, user.id)
        job = summary(await find_job(session, found.job_id, user.id), viewer)
    return LookOut(
        ad=_ad_out(found.ad, closed=found.closed) if found.ad else None,
        job=job,
        url=found.url,
        why=found.why,
        said=found.said,
        jobs=[OtherJobOut.model_validate(each) for each in found.jobs],
        copied_by=found.copied_by,
    )


def _ad_out(ad: FoundAd, *, closed: bool) -> FoundAdOut:
    return FoundAdOut(
        title=ad.title,
        company=ad.company,
        location=ad.location,
        work_mode=ad.work_mode,
        employment_type=ad.employment_type,
        published_on=ad.published_on,
        closes_on=ad.closes_on,
        closing_text=ad.closing_text,
        salary=str(ad.salary) if ad.salary else None,
        salary_text=ad.salary.text if ad.salary else None,
        contacts=[ContactOut.model_validate(each) for each in ad.contacts],
        html=ad.html,
        closed=closed,
    )


# Their own jobs


@router.post("/jobs", responses=_LIMITED)
async def add(body: JobIn, user: CurrentUserDep, session: SessionDep) -> JobOut:
    """Add a job. Only the person who adds it sees it."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    if not await use_one(session, user.id, "add_job"):
        raise ApiError(
            429,
            "daily_limit",
            f"You've added {DAILY_LIMITS['add_job']} jobs today. Try again tomorrow.",
        )
    ad = _as_an_ad(body)
    ad.html, ad.published_on = body.html, body.published_on
    try:
        job_id = await add_job(session, user.id, ad, body.url)
    except NotAnAd as exc:
        raise ApiError(422, "not_an_ad", str(exc), field="html") from exc
    await session.commit()
    return await job_out(session, job_id, user.id)


@router.put("/jobs/{job_id}", responses=_NOT_THEIRS)
async def correct(
    job_id: int, body: JobFactsIn, user: CurrentUserDep, session: SessionDep
) -> JobOut:
    """Correct what a job of one's own says about itself. The ad stays as it is."""
    await correct_job(session, await _own(session, job_id, user.id), _as_an_ad(body), body.url)
    await session.commit()
    return await job_out(session, job_id, user.id)


@router.delete(
    "/jobs/{job_id}",
    status_code=204,
    responses={
        **_NOT_THEIRS,
        409: {"model": ErrorOut, "description": "There's an application for it"},
    },
)
async def delete(job_id: int, user: CurrentUserDep, session: SessionDep) -> None:
    """Delete a job of one's own. Those from job boards can't be deleted."""
    job = await _own(session, job_id, user.id)
    if not await board.let_go(session, user.id, job_id):
        raise ApiError(
            409,
            "started",
            "You've started an application for this job. Remove that first, if you're sure.",
        )
    await session.delete(job)
    await session.commit()


async def _own(session: SessionDep, job_id: int, user_id: uuid.UUID) -> Job:
    job = await session.scalar(select(Job).where(Job.id == job_id, Job.added_by == user_id))
    if job is None:
        raise ApiError(404, "not_found", "We couldn't find that job among the ones you added.")
    return job


def _as_an_ad(body: JobFactsIn) -> FoundAd:
    countries = place([body.location]).countries if body.location else []
    return FoundAd(
        title=body.title,
        company=body.company,
        location=body.location,
        work_mode=body.work_mode,
        employment_type=body.employment_type,
        closes_on=body.closes_on,
        salary=salary_said(body.salary, countries) if body.salary else None,
        contacts=[
            Contact(each.name, each.role, each.email, each.phone)
            for each in body.contacts
            if each.name or each.email or each.phone
        ],
    )
