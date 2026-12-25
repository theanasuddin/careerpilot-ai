"""What someone gives us to add a job from, and what we make of it.

A link to a job board that we can read brings the job in, with the rest of its board. Any other
page is opened, and we look for the ad on it. A page can also come out of someone's own browser,
because many sites turn programs away. An ad can be in a file as well, or in a picture. Of an ad
that we find this way nothing is stored: the person looks at it first.
"""

import asyncio
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from typing import Literal
from urllib.parse import urlsplit

import httpx
from sqlalchemy import false, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell import SITE
from landswell.ads.employer import key_of
from landswell.ads.files import Drawn, SavedPage, Written, open_files
from landswell.ads.found import FoundAd, OtherJob
from landswell.ads.look import MIN_TEXT, Look, NoAd, WhyNot, ad_in_list, ad_in_text, ad_on_page
from landswell.ads.pictures import copy_out
from landswell.core import outside
from landswell.core.config import Settings
from landswell.core.outside import CannotOpen, Outside, Page, web_address
from landswell.db.models import Job
from landswell.documents.extract import UnreadableFile
from landswell.jobs.employers import CannotAdd, import_job_link
from landswell.jobs.reading import read_ads
from landswell.jobs.visible import listed_for, visible_to
from landswell.jobs.watchlist import teamtailor_hosts
from landswell.llm.providers import Picture
from landswell.llm.router import NoModelAvailable
from landswell.profile.shapes import LONGEST_ADDRESS
from landswell.sources.urls import JobLink, canonical_url, job_in_page, parse_job_url

# Sites whose terms forbid programs, or that never show them an ad. Their jobs come in by copying
# and pasting, so we don't even knock.
_BY_HAND = {"linkedin.com": "LinkedIn", "lnkd.in": "LinkedIn", "jobteaser.com": "JobTeaser"}
_LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.IGNORECASE)
_WEB_PAGES = {"text/html", "application/xhtml+xml"}
# What a phone shares has a title before the link, or a sentence.
_MOST_AROUND_A_LINK = 200

# Why there's no ad: what the page is, what became of opening it, a file that we can't read, or no
# model that has time for a picture.
type WhyNoAd = WhyNot | outside.Why | Literal["by_hand", "unreadable", "busy"]


@dataclass(frozen=True)
class Found:
    # A job that's here already, or since we looked. With an ad beside it, only a likely one.
    job_id: int | None = None
    ad: FoundAd | None = None
    # The page says that the job isn't open any more.
    closed: bool = False
    # Where the ad is, for the job's page.
    url: str | None = None
    why: WhyNoAd | None = None
    said: str | None = None
    # The jobs on a page that has a list of them.
    jobs: Sequence[OtherJob] = field(default_factory=tuple)
    # The model that copied the words out of a picture.
    copied_by: str | None = None


def link_in(text: str) -> str | None:
    """The address in what someone typed, pasted or shared, unless there's an ad around it."""
    text = text.strip()
    if re.fullmatch(r"[\w-]++(?:\.[\w-]++)++(?:[/?#]\S*+)?", text):
        return text
    links = links_in(text)
    around = len(text) - sum(map(len, links))
    return links[0] if len(links) == 1 and around <= _MOST_AROUND_A_LINK else None


def links_in(text: str) -> list[str]:
    """Every web address in a text, once each and in its order."""
    found = (link.rstrip(".,;:!?)]") for link in _LINK.findall(text[:5_000]))
    return list(dict.fromkeys(found))


async def look_at_link(
    session: AsyncSession,
    client: httpx.AsyncClient,
    outside: Outside,
    user_id: uuid.UUID,
    link: str,
    *,
    listed_on: str | None = None,
) -> Found:
    """Everything that a link can lead to. Commits before it opens a page, so that nothing in
    the database waits for a web site. The caller commits the rest. `listed_on` is the page where
    the person picked this job from a list."""
    try:
        url = str(web_address(link))
    except CannotOpen as exc:
        return Found(why=exc.why, said=str(exc))
    if known := await _here_already(session, user_id, url):
        return Found(job_id=known, url=url)
    if job := parse_job_url(url, teamtailor_hosts()):
        try:
            return Found(job_id=await _from_its_board(session, client, job), url=url)
        except CannotAdd as exc:
            if exc.code == "job_gone":
                return Found(url=url, why="gone", said=str(exc))
            # There's no room for the whole board, say. For one job there always is.
    if site := _by_hand(url):
        said = (
            f"{site} doesn't let programs read its ads. Open the ad there, copy its text and "
            "paste it here."
        )
        return Found(url=url, why="by_hand", said=said)
    await session.commit()
    try:
        page = await outside.open(url)
    except CannotOpen as exc:
        return Found(url=url, why=exc.why, said=str(exc))
    if page.kind not in _WEB_PAGES:
        return await _look_at_document(session, user_id, page)
    found = await look_at_page(session, client, user_id, page.url, page.content, page.charset)
    if found.why == "empty" and listed_on and (look := await _in_its_list(outside, listed_on, url)):
        return await _found(session, user_id, look, url)
    return found


async def _in_its_list(outside: Outside, listed_on: str, url: str) -> Look | None:
    """Some sites only write an ad once it's in a browser, and have all of its text in the data of
    their list."""
    try:
        page = await outside.open(listed_on)
    except CannotOpen:
        return None
    if page.kind not in _WEB_PAGES:
        return None
    return ad_in_list(page.content, url, _today(), charset=page.charset)


async def _look_at_document(session: AsyncSession, user_id: uuid.UUID, page: Page) -> Found:
    """Some links lead to a PDF or a Word file."""
    try:
        opened = await asyncio.to_thread(open_files, [page.content])
        if isinstance(opened, Drawn):
            # Reading it takes a model, and people have only so many pictures a day.
            raise UnreadableFile("This link leads to a picture of an ad. Save it and add the file.")
    except UnreadableFile as exc:
        return Found(url=page.url, why="unreadable", said=str(exc))
    found = await look_at_file(session, user_id, opened)
    return replace(found, url=_to_keep(page.url))


async def look_at_page(
    session: AsyncSession,
    client: httpx.AsyncClient | None,
    user_id: uuid.UUID,
    url: str,
    content: bytes,
    charset: str | None = None,
) -> Found:
    """A page that we've opened, or that someone's browser has given us. Without a client no job
    board is read, so it's the page itself that counts."""
    if known := await _here_already(session, user_id, url):
        return Found(job_id=known, url=url)
    if client and (job := parse_job_url(url, teamtailor_hosts()) or job_in_page(content, url)):
        try:
            return Found(job_id=await _from_its_board(session, client, job), url=url)
        except CannotAdd:
            pass
    try:
        look = ad_on_page(content, url, _today(), charset=charset)
    except NoAd as exc:
        return Found(url=url, why=exc.why, said=str(exc), jobs=exc.jobs)
    return await _found(session, user_id, look, url)


async def _found(session: AsyncSession, user_id: uuid.UUID, look: Look, url: str) -> Found:
    return Found(
        ad=look.ad,
        closed=look.closed,
        url=_to_keep(url),
        job_id=await _same_job(session, user_id, look.ad),
    )


async def look_at_text(
    session: AsyncSession, user_id: uuid.UUID, text: str, *, html: str | None = None
) -> Found:
    """An ad that someone has copied. `html` is the same with its formatting."""
    try:
        look = ad_in_text(text, _today(), html=html)
    except NoAd as exc:
        return Found(why=exc.why, said=str(exc))
    return Found(ad=look.ad, closed=look.closed, job_id=await _same_job(session, user_id, look.ad))


async def look_at_file(
    session: AsyncSession, user_id: uuid.UUID, file: Written | SavedPage
) -> Found:
    """An ad in a file that has words in it."""
    if isinstance(file, SavedPage):
        return await look_at_page(session, None, user_id, file.url, file.content, file.charset)
    # Printed from a page that we may know already.
    if file.url and (known := await _here_already(session, user_id, file.url)):
        return Found(job_id=known, url=file.url)
    found = await look_at_text(session, user_id, file.text, html=file.html)
    return replace(found, url=file.url)


async def look_at_pictures(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID, pictures: Sequence[Picture]
) -> Found:
    """An ad that a model has to read first. Commits before it asks one."""
    try:
        copied = await copy_out(session, settings, user_id, pictures)
    except NoModelAvailable:
        said = (
            "The models that read pictures are busy. Try again in a few minutes, or copy the "
            "ad's text and paste it."
        )
        return Found(why="busy", said=said)
    if copied.text is None or len(copied.text) < MIN_TEXT:
        said = (
            "We don't see a job ad in this picture."
            if copied.text is None
            else "There's too little of the ad in this picture. Add pictures of the rest too."
        )
        return Found(why="other" if copied.text is None else "too_short", said=said)
    return replace(await look_at_text(session, user_id, copied.text), copied_by=copied.by)


def _to_keep(url: str) -> str | None:
    """Some addresses are so long because they say where the click came from."""
    shorter = (each for each in (url, canonical_url(url)) if len(each.encode()) <= LONGEST_ADDRESS)
    return next(shorter, None)


def _today() -> date:
    return datetime.now(UTC).date()


def _by_hand(url: str) -> str | None:
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    return next((name for site, name in _BY_HAND.items() if f".{host}".endswith(f".{site}")), None)


async def _from_its_board(session: AsyncSession, client: httpx.AsyncClient, link: JobLink) -> int:
    job_id = await import_job_link(session, client, link)
    await read_ads(session, job_ids=[job_id])
    return job_id


async def _here_already(session: AsyncSession, user_id: uuid.UUID, url: str) -> int | None:
    """One of Landswell's own pages, or a job that has this very address."""
    parts = urlsplit(url)
    if parts.netloc == urlsplit(SITE).netloc:
        page = re.match(r"/jobs/(\d{1,18})(?:/|$)", parts.path)
        which = Job.id == int(page[1]) if page else false()
        return await session.scalar(select(Job.id).where(which, visible_to(user_id)))
    return await session.scalar(
        select(Job.id)
        .where(
            Job.canonical_url == canonical_url(url), Job.closed_at.is_(None), listed_for(user_id)
        )
        .order_by(Job.added_by.is_(None).desc(), Job.id.desc())
        .limit(1)
    )


async def _same_job(session: AsyncSession, user_id: uuid.UUID, ad: FoundAd) -> int | None:
    """An open job with this title at this employer. Most likely it's the same one."""
    if not ad.title or not ad.company:
        return None
    rows = await session.execute(
        select(Job.id, Job.company_name)
        .where(
            func.lower(Job.title) == ad.title.lower(), Job.closed_at.is_(None), listed_for(user_id)
        )
        .order_by(Job.listed_at.desc())
        .limit(20)
    )
    employer = key_of(ad.company)
    return next((job_id for job_id, name in rows if key_of(name) == employer), None)
