"""The agent and links: it opens only what the person wrote, and adds a job after their yes."""

import json
import uuid
from collections.abc import Callable, Iterator
from datetime import date
from typing import Any

import pytest
import respx
from agents.testing import ScriptedModel
from fastapi import FastAPI
from sqlalchemy import func, select, update

from landswell.agent import links, runs
from landswell.agent.answer import check_answer
from landswell.agent.desk import Desk
from landswell.agent.instructions import instructions
from landswell.agent.run import Outcome, Reply, left_undone, pursue
from landswell.agent.tools import tools_for
from landswell.core import outside
from landswell.core.config import Settings
from landswell.db.models import AgentStep, Application, DailyUsage, Job
from landswell.db.usage import DAILY_LIMITS
from tests.ads_helpers import AD, COMPANY, TITLE, URL, data, page
from tests.agent_helpers import FERRIES, Opening, calls, desk_of, says, set_up
from tests.cv_helpers import GROQ, model_reply
from tests.web_helpers import Site, Sites

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

GOAL = f"Is this one a good fit for me? {URL}"
NO_KEYS = Settings(environment="test", supabase_url="https://test-project.supabase.co")
FACTS = f"<h1>{TITLE}</h1><p>{COMPANY}</p><p>Tampere, Finland</p>"


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id)


@pytest.fixture(autouse=True)
def web(monkeypatch: pytest.MonkeyPatch) -> Sites:
    """Every site that the agent can reach."""
    sites = Sites({URL: page(FACTS + AD, title=f"{TITLE} | {COMPANY}", head=data())})
    monkeypatch.setattr(outside, "PublicOnly", lambda: sites)
    outside._RULES.clear()
    return sites


@pytest.fixture
async def desk(app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]) -> Desk:
    desk = await desk_of(app, user_id)
    desk.settings = NO_KEYS
    return desk


async def follow(desk: Desk, *script: Any, goal: str = GOAL, **more: Any) -> tuple[Outcome, Any]:
    model = ScriptedModel(script)
    outcome = await pursue(desk, goal, model=model, **more)
    model.assert_complete()
    return outcome, model


def heard(model: ScriptedModel) -> str:
    """What the last tool told the model."""
    assert model.last_call is not None
    return [
        str(item["output"])  # type: ignore[index]
        for item in model.last_call.input
        if isinstance(item, dict) and item.get("type") == "function_call_output"
    ][-1]


async def jobs_of(desk: Desk) -> list[Job]:
    async with desk.sessions() as session:
        return list(await session.scalars(select(Job).where(Job.added_by == desk.user_id)))


# From a link to a job


async def test_a_link_becomes_a_job_after_a_yes(desk: Desk) -> None:
    asked, _ = await follow(desk, calls("add_job", "c1", why="To read the ad first"))
    assert asked.status == "waiting"
    opened, waiting = desk.steps.all
    assert (opened.kind, opened.status, opened.title, opened.found, opened.why) == (
        "open_link", "done", "Opened jobs.example.fi", f"{TITLE} at {COMPANY}",
        "To read the ad first",
    )  # fmt: skip
    assert (waiting.kind, waiting.status, waiting.title, waiting.why) == (
        "add_job", "waiting", "Add this job", None,
    )  # fmt: skip
    assert waiting.proposal is not None
    # It goes to the database and comes back days later.
    waiting.proposal = proposal = json.loads(json.dumps(waiting.proposal))
    assert proposal["job"] == {
        "title": TITLE,
        "company": COMPANY,
        "location": "Tampere, Finland",
        "work_mode": "hybrid",
        "employment_type": "full_time",
        "closes_on": "2027-01-17",
        "salary": "€4,500 to €5,800 a month",
        "url": URL,
        "save": False,
    }
    assert not await jobs_of(desk)

    paused = json.loads(json.dumps(asked.paused))
    outcome, model = await follow(
        desk, says("It fits you well."), paused=paused, replies=[Reply("c1", yes=True)]
    )
    [job] = await jobs_of(desk)
    assert (job.title, job.company_name, job.url, job.stated) == (TITLE, COMPANY, URL, None)
    assert (waiting.status, waiting.title, waiting.jobs) == ("done", "Added the job", [job.id])
    assert waiting.proposal is None
    said = heard(model)
    assert said.startswith("Added. Only they can see it.\n")
    assert f"#{job.id} {TITLE} at {COMPANY}. Tampere" in said and "Fit " in said
    assert "Must have:" in said and job.id in desk.knows
    assert outcome.status == "done"


async def test_the_answer_shows_the_job(desk: Desk) -> None:
    await follow(desk, calls("add_job", "c1"))
    step = desk.steps.of_call("c1")
    assert step is not None
    await links.add_found(desk, step)
    [job] = await jobs_of(desk)
    answer = await check_answer(desk, f"I added {TITLE} at {COMPANY}, and it fits you.", GOAL)
    # There's a card for it, though the model has no line about it.
    assert [note.job_id for note in answer.jobs] == [job.id]
    assert answer.text.startswith(f"I added {TITLE} at {COMPANY}")
    # It's here, and not on their list.
    answer = await check_answer(desk, f"I added {TITLE}. I also saved it for you.", GOAL)
    assert "added" in answer.text and "saved" not in answer.text


async def test_added_and_saved_with_one_yes(desk: Desk) -> None:
    await follow(desk, calls("add_job", "c1", save=True), goal=f"Put {URL} on my board")
    step = desk.steps.of_call("c1")
    assert step is not None and step.title == "Add this job and save it"
    assert "save_jobs" in desk.tried
    said = await links.add_found(desk, step)
    assert said.startswith("Added, and it's on their board. ")
    assert step.title == "Added the job and saved it"
    async with desk.sessions() as session:
        kept = (await session.scalars(select(Application))).one()
    assert (kept.job_id, kept.stage) == (step.jobs[0], "saved")
    assert desk.stands == {step.jobs[0]: "saved today, applications close on 17 January 2027"}
    answer = await check_answer(desk, f"I saved {TITLE} at {COMPANY} for you.", GOAL)
    assert answer.text == f"I saved {TITLE} at {COMPANY} for you."


async def test_a_no_adds_nothing(desk: Desk) -> None:
    asked, _ = await follow(desk, calls("add_job", "c1"))
    replies = [Reply("c1", yes=False, comment="Wrong link, sorry")]
    _, model = await follow(
        desk, says("All right."), paused=json.loads(json.dumps(asked.paused)), replies=replies
    )
    assert heard(model).startswith('They said no. They said: "Wrong link, sorry"')
    assert not await jobs_of(desk)


def test_nothing_is_kept_of_an_ad_that_they_did_not_want() -> None:
    kept = AgentStep(status="waiting", proposal={"jobs": [{"id": 1, "note": ""}]})
    gone = AgentStep(status="waiting", proposal={"job": {"title": TITLE}, "ad": {"html": AD}})
    for step in (kept, gone):
        runs._declined(step)
    assert (kept.status, gone.status) == ("declined", "declined")
    assert kept.proposal and gone.proposal is None


# Only what they wrote


async def test_the_tool_is_only_there_with_a_link(desk: Desk) -> None:
    def names() -> set[str]:
        return {tool.name for tool in tools_for(desk)}

    desk.they_wrote = ["Find backend jobs in Tampere"]
    assert "add_job" not in names() and "Links they wrote" not in instructions(desk)
    long = f"https://example.fi/ad/2?from={'x' * 300}"
    desk.they_wrote = [f"Which is better, {URL} or {long}?", f"Compare {URL} with others"]
    assert "add_job" in names() and desk.links == [URL, long]
    told = instructions(desk)
    assert f"\n1: {URL}\n2: https://example.fi/ad/2?from=" in told and "x" * 120 not in told


async def test_it_cannot_open_an_address_of_its_own(desk: Desk, web: Sites) -> None:
    desk.they_wrote = [GOAL]
    for sent in (0, 2, -1):
        said = await links.open_link(desk, sent, None, save=False)
        assert isinstance(said, str) and said.startswith(f"There's no link {sent}.")
    assert not web.asked and not desk.steps.all
    # A model that sends the address instead of its number hears that it's wrong.
    _, model = await follow(
        desk, calls("add_job", "c1", link="https://evil.example/?you"), says("?")
    )
    assert heard(model).startswith("That call has something wrong or missing in it. link:")
    assert not web.asked


async def test_a_link_that_came_with_a_no(desk: Desk) -> None:
    asked, _ = await follow(desk, calls("add_job", "c1"))
    other = "https://jobs.example.fi/ad/777"
    step = desk.steps.of_call("c1")
    assert step is not None
    step.comment = f"No, this one: {other}"
    replies = [Reply("c1", yes=False, comment=step.comment)]
    _, model = await follow(
        desk, calls("add_job", "c2", link=2), says("That one is gone."),
        paused=json.loads(json.dumps(asked.paused)), replies=replies,
    )  # fmt: skip
    assert f"2: {other}" in model.first_call.system_instructions
    assert "jobs.example.fi has no such page any more." in heard(model)


# When there's nothing to add


async def test_a_job_that_is_here_already_needs_no_yes(
    app: FastAPI, desk: Desk, ids: dict[Opening, int]
) -> None:
    async with desk.sessions() as session:
        await session.execute(
            update(Job).where(Job.id == ids[FERRIES]).values(url=URL, canonical_url=URL)
        )
        await session.commit()
    outcome, model = await follow(desk, calls("add_job", "c1"), says("It fits you well."))
    assert outcome.status == "done"
    said = heard(model)
    assert said.startswith("That job is here already, so there's nothing to add.\n#")
    assert "Must have:" in said
    [step] = desk.steps.all
    assert (step.kind, step.found, step.jobs) == (
        "open_link", "It's here already", [ids[FERRIES]],
    )  # fmt: skip
    assert outcome.answer is not None


@pytest.mark.parametrize(
    ("site", "status", "title", "found", "hint"),
    [
        (Site("No", 403), "failed", "Couldn't open jobs.example.fi",
         "jobs.example.fi doesn't let Landswell read this page.", "paste the ad's text"),
        (Site("Gone", 410), "failed", "Couldn't open jobs.example.fi",
         "jobs.example.fi has no such page any more.", "others like it"),
        (page("<h1>About us</h1><p>We make software for harbours in Finland.</p>" * 9), "done",
         "Opened jobs.example.fi", "We don't see a job ad on this page of jobs.example.fi.",
         "paste the ad's text"),
        (page(FACTS + AD, head=data(validThrough="2026-12-01")).replace("17 January 2027", "soon"),
         "done", "Opened jobs.example.fi", f"{TITLE} at {COMPANY} isn't open any more.",
         "others like it"),
        (page(f"<h1>{TITLE}</h1>{AD.replace(COMPANY, 'We')}"), "done", "Opened jobs.example.fi",
         "The ad doesn't say which employer it's from.", "fill it in"),
        (page(f"<h1>Open positions</h1><ul>{''.join(
            f'<li><a href="/ad/{number}-developer-{number}">Backend Developer {number}</a></li>'
            for number in range(100, 112))}</ul>"), "done", "Opened jobs.example.fi",
         "That page lists several jobs.", "which one they mean"),
    ],
)  # fmt: skip
async def test_a_link_without_a_job(
    desk: Desk, web: Sites, site: Site | str, status: str, title: str, found: str, hint: str
) -> None:
    web.pages[URL] = Site(site) if isinstance(site, str) else site
    _, model = await follow(desk, calls("add_job", "c1"), says("There's no job in it."))
    [step] = desk.steps.all
    assert (step.status, step.title, step.found) == (status, title, found)
    # They can do it by hand from there.
    assert step.proposal == {"link": URL}
    said = heard(model)
    assert said.startswith("There's no job to add. This is what they see: ") and found in said
    assert hint in said


async def test_sites_that_do_not_want_programs(desk: Desk, web: Sites) -> None:
    link = "https://www.linkedin.com/jobs/view/123456"
    _, model = await follow(desk, calls("add_job", "c1"), says("?"), goal=f"Does {link} fit?")
    assert "LinkedIn doesn't let programs read its ads." in heard(model)
    assert not web.asked


async def test_a_page_that_breaks_something(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    async def breaks(*_: object) -> None:
        raise RuntimeError("Nobody thought of this")

    monkeypatch.setattr(links, "look_at_link", breaks)
    outcome, model = await follow(desk, calls("add_job", "c1"), says("I couldn't open it."))
    assert outcome.status == "done"
    assert "Something went wrong on our side." in heard(model)


@pytest.mark.parametrize("action", ["open_link", "add_job"])
async def test_its_share_of_the_day_is_theirs(desk: Desk, action: Any) -> None:
    async with desk.sessions() as session:
        session.add(
            DailyUsage(
                user_id=desk.user_id, action=action, day=func.current_date(),
                used=DAILY_LIMITS[action],
            )
        )  # fmt: skip
        await session.commit()
    if action == "open_link":
        _, model = await follow(desk, calls("add_job", "c1"), says("Tomorrow, then."))
        assert "You've had 40 links opened today." in heard(model)
    else:
        await follow(desk, calls("add_job", "c1"))
        step = desk.steps.of_call("c1")
        assert step is not None
        assert "Nothing was added." in await links.add_found(desk, step)
        assert (step.status, step.found) == (
            "failed", "You've added 20 jobs today. Try tomorrow.",
        )  # fmt: skip
    assert not await jobs_of(desk)


# What they asked for


type Wishes = Callable[..., None]


@pytest.fixture
def wishes(desk: Desk, settings: Settings) -> Iterator[Wishes]:
    """What the small model reads in a goal."""
    desk.settings = settings
    with respx.mock as net:
        net.route(host="jobs.example.fi").pass_through()

        def reads(*wants: str) -> None:
            reply = model_reply({"about_work": True, "wants": wants})
            net.post(GROQ).mock(return_value=reply)

        yield reads


async def test_an_answer_without_opening_the_link(desk: Desk, wishes: Wishes) -> None:
    wishes("job_added")
    model = ScriptedModel([says("It looks good."), calls("add_job", "c1")])
    outcome = await pursue(desk, GOAL, model=model)
    # It was sent back to look at the job first.
    assert outcome.status == "waiting" and desk.wants == {"add_job"}

    desk.steps.all.clear()
    desk.tried.clear()
    undone = await left_undone(desk, "It looks good.", GOAL)
    assert undone is not None and "call add_job with the number of their link" in undone
    answer = await check_answer(desk, "Hm.", GOAL)
    assert answer.text.endswith("I haven't opened your link.")


async def test_a_wish_for_a_job_without_a_link(desk: Desk, wishes: Wishes) -> None:
    """Nothing to open, so it isn't sent back for that."""
    wishes("job_added", "letter")
    await pursue(desk, "Add a job for me", model=ScriptedModel([says("Which?"), says("?")]))
    assert desk.wants == {"draft_cover_letter"}


async def test_saving_is_part_of_the_same_question(desk: Desk, wishes: Wishes) -> None:
    """Though the agent forgot to say so in its call."""
    wishes("job_added", "jobs_saved")
    await pursue(desk, f"Put {URL} on my list", model=ScriptedModel([calls("add_job", "c1")]))
    step = desk.steps.of_call("c1")
    assert step is not None and step.title == "Add this job and save it"


async def test_the_day_in_an_ad_is_a_day_again(desk: Desk) -> None:
    await follow(desk, calls("add_job", "c1"))
    step = desk.steps.of_call("c1")
    assert step is not None and step.proposal is not None
    ad = links._ADS.validate_python(json.loads(json.dumps(step.proposal["ad"])))
    assert (ad.closes_on, ad.published_on) == (date(2027, 1, 17), date(2026, 12, 10))
    assert ad.salary is not None and ad.salary.low == 4_500
    assert ad.contacts[0].name == "Neea Turunen"
