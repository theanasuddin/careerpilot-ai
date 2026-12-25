"""Jobs from links: the agent opens one that the person wrote, and adds its job after their yes.

It never has an address to open. It only says which of the person's own links it means, so no page
can send it to another one, and nothing about the person can leave with an address.
"""

import logging
import time
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlsplit

from pydantic import TypeAdapter

from landswell.ads.found import FoundAd
from landswell.agent.changes import Proposal
from landswell.agent.desk import Desk
from landswell.agent.jobs import describe, read_jobs
from landswell.agent.steps import Step
from landswell.applications import board
from landswell.core.outside import CannotOpen, Outside, web_address
from landswell.db.usage import DAILY_LIMITS, use_one
from landswell.jobs.added import NotAnAd, add_job, as_a_job
from landswell.jobs.finding import Found, look_at_link
from landswell.jobs.search import read_viewer
from landswell.letters.text import sentences_of
from landswell.llm.plain import tidy_line
from landswell.sources.base import make_client

log = logging.getLogger(__name__)

_ADS = TypeAdapter(FoundAd)
# Longer ones say where a click came from. The agent only has to recognise them.
_SHOWN = 120
_MOST_LINKS = 5
# What's on the page of a link is known, but no job comes of it.
_LOOKED = {"empty", "wall", "closed", "list", "other", "too_short", "too_long", "unreadable"}
_BY_HAND = (
    "Tell them that. If they want the job all the same, there's a link under this step: it leads "
    "to a page where they can paste the ad's text."
)
_ON_THE_LIST = (
    "Ask which one they mean, and for its own link. Under this step there's also a link to a page "
    "where they can pick it."
)
_OVER = "Tell them. You can look for others like it."


def in_words(links: Sequence[str]) -> str:
    """What the agent is told when the person has written links."""
    lines = [f"{number}: {link[:_SHOWN]}" for number, link in enumerate(links[:_MOST_LINKS], 1)]
    return "\n".join(
        [
            "Links they wrote",
            *lines,
            "When the goal is about the job behind one of these, call add_job with its number "
            "before anything else. It opens the link and shows them the job, and they say yes or "
            "no. After a yes it's a job like the others, and you have read its ad.",
        ]
    )


async def open_link(desk: Desk, number: int, why: str | None, *, save: bool) -> Proposal | str:
    """The job behind one of their links, for them to say yes to. The agent hears it when there's
    none, or when it's here already, which takes no yes."""
    if not 0 < number <= len(desk.links):
        return f"There's no link {number}. The first one is 1, and they wrote {len(desk.links)}."
    link = desk.links[number - 1]
    site = _site_of(link)
    async with desk.steps.working("open_link", f"Opening {site}", f"Opened {site}", why) as step:
        began = time.monotonic()
        try:
            found = await _look(desk, link)
        except Exception:
            # Anything can be on a page, and the rest of the goal doesn't depend on it.
            log.exception("A link that the agent opened broke something")
            return _no_job(step, link, "Something went wrong on our side.", _BY_HAND)
        desk.deadline.leave_out(time.monotonic() - began)
        if found is None:
            most = DAILY_LIMITS["open_link"]
            return _no_job(step, link, f"You've had {most} links opened today.", _BY_HAND)
        if found.job_id is not None:
            return await _here_already(desk, step, found, link)
        return _to_add(desk, step, found, link, save=save or "save_jobs" in desk.wants)


async def _look(desk: Desk, link: str) -> Found | None:
    """None when they've had their share of links for today."""
    async with desk.sessions() as session:
        if not await use_one(session, desk.user_id, "open_link"):
            return None
        await session.commit()
        async with Outside() as outside, make_client() as client:
            found = await look_at_link(session, client, outside, desk.user_id, link)
        await session.commit()
        return found


async def _here_already(desk: Desk, step: Step, found: Found, link: str) -> str:
    assert found.job_id is not None
    ad = await _read(desk, step, found.job_id)
    if ad is None:
        return _no_job(step, link, "This job isn't open any more.", _OVER)
    step.found, said = "It's here already", "That job is here already"
    if found.ad:
        # Another address, but the same title at the same employer.
        step.found, said = "Most likely one that's here already", "That's most likely this job"
    return desk.tells(f"{said}, so there's nothing to add.\n{ad}")


def _to_add(desk: Desk, step: Step, found: Found, link: str, *, save: bool) -> Proposal | str:
    ad = found.ad
    if ad is None:
        [said, *_] = sentences_of(found.said or "") or ["There's no job ad in it."]
        if found.why not in _LOOKED:
            step.status, step.title = "failed", f"Couldn't open {_site_of(link)}"
        hint = {"list": _ON_THE_LIST, "gone": _OVER, "closed": _OVER}.get(found.why or "", _BY_HAND)
        return _no_job(step, link, said, hint)
    if not ad.title or not ad.company:
        what = "which employer it's from" if ad.title else "what the job is called"
        hint = "Tell them. Under this step there's a link to a page where they can fill it in."
        return _no_job(step, link, f"The ad doesn't say {what}.", hint)
    name = f"{tidy_line(ad.title, 120)} at {tidy_line(ad.company, 80)}"
    if found.closed:
        return _no_job(step, link, f"{name} isn't open any more.", _OVER)
    try:
        as_a_job(ad, found.url)
    except NotAnAd as exc:
        return _no_job(step, link, str(exc), _BY_HAND)
    step.found = name
    if save:
        desk.tried.add("save_jobs")
    job = {
        "title": ad.title,
        "company": ad.company,
        "location": ad.location,
        "work_mode": ad.work_mode,
        "employment_type": ad.employment_type,
        "closes_on": ad.closes_on.isoformat() if ad.closes_on else None,
        "salary": str(ad.salary) if ad.salary else None,
        "url": found.url,
        "save": save,
    }
    title = "Add this job and save it" if save else "Add this job"
    return Proposal(title, {"job": job, "ad": _ADS.dump_python(ad, mode="json")})


def _no_job(step: Step, link: str, said: str, hint: str) -> str:
    """Nothing to add. They see why, with a way to do it by hand. The agent hears the same."""
    step.found, step.proposal = said, {"link": link}
    return f"There's no job to add. This is what they see: {said} {hint}"


async def add_found(desk: Desk, step: Step) -> str:
    """Add the job that they said yes to. Returns what the agent hears, with all of its ad."""
    assert step.proposal is not None
    job: dict[str, Any] = step.proposal["job"]
    ad = _ADS.validate_python(step.proposal["ad"])
    done = "Added the job and saved it" if job["save"] else "Added the job"
    async with desk.steps.working("add_job", "Adding the job", done, approved=step):
        async with desk.sessions() as session:
            if not await use_one(session, desk.user_id, "add_job"):
                step.status = "failed"
                step.found = f"You've added {DAILY_LIMITS['add_job']} jobs today. Try tomorrow."
                return f"Nothing was added. This is what they see: {step.found}"
            job_id = await add_job(session, desk.user_id, ad, job["url"])
            if job["save"]:
                await board.keep(session, desk.user_id, job_id, by_agent=True, run_id=desk.run_id)
            await session.commit()
        # From here on the job has it.
        step.proposal = None
        where = ", and it's on their board" if job["save"] else ""
        return desk.tells(f"Added{where}. Only they can see it.\n{await _read(desk, step, job_id)}")


async def _read(desk: Desk, step: Step, job_id: int) -> str | None:
    """What read_jobs says about a job that has just come in, with its score. None when it isn't
    open any more."""
    async with desk.sessions() as session:
        desk.viewer = await read_viewer(session, desk.user_id)
        rows = await read_jobs(session, desk.viewer, [job_id])
    if not rows:
        return None
    step.jobs = desk.last_found = desk.saw(rows)
    desk.read += [each for each in step.jobs if each not in desk.read]
    return describe(rows[0], desk.viewer, desk.parts)


def _site_of(link: str) -> str:
    try:
        return web_address(link).host.removeprefix("www.")
    except CannotOpen:
        return urlsplit(link).netloc or "the link"
