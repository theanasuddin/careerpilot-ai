"""Endpoints for the scheduler and for whoever looks after the app.

They need the secret in internal_settings, and they're left out of the public API docs.
"""

import hmac
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Header, Request
from sqlalchemy import select

from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.cv.check import check_cv
from landswell.db.models import InternalSetting
from landswell.letters.check import check_letter
from landswell.llm.check import check_models
from landswell.scout.check import check_picks
from landswell.tasks.tick import run_tick
from landswell.voice.tones import Opening
from landswell.voice.voice import VoiceName
from landswell.voice.writing import MOST_SAMPLES


async def _require_secret(
    session: SessionDep, x_tick_secret: Annotated[str | None, Header()] = None
) -> None:
    expected = await session.scalar(
        select(InternalSetting.value).where(InternalSetting.key == "tick_secret")
    )
    # What follows can take a while and doesn't need this connection.
    await session.close()
    if not expected or not x_tick_secret:
        raise ApiError(403, "forbidden", "Not allowed.")
    if not hmac.compare_digest(x_tick_secret.encode(), expected.encode()):
        raise ApiError(403, "forbidden", "Not allowed.")


router = APIRouter(
    prefix="/internal", include_in_schema=False, dependencies=[Depends(_require_secret)]
)


@router.post("/tick")
async def tick(request: Request) -> dict[str, Any]:
    """Run the scheduler once. Supabase Cron calls this every minute."""
    summary = await run_tick(request.app.state.sessionmaker, settings=request.app.state.settings)
    return asdict(summary)


@router.post("/check-errors")
async def check_errors() -> None:
    """Fail on purpose, to see whether Sentry hears about it."""
    raise RuntimeError("Only a test. Nothing is wrong.")


@router.post("/check-models")
async def check(request: Request) -> list[dict[str, Any]]:
    """Ask every model about a made-up person, and say how each did."""
    return [asdict(result) for result in await check_models(request.app.state.settings)]


@router.post("/check-agent")
async def check_the_agent(
    request: Request,
    goal: Annotated[str | None, Body()] = None,
    board: Annotated[bool, Body()] = False,
    model: Annotated[str | None, Body()] = None,
    effort: Annotated[str | None, Body()] = None,
) -> dict[str, Any]:
    """Give the agent a goal for a made-up person, with a few applications on their `board` if
    it's about those, and tell every step of the way."""
    # The agent's library takes a second or two to load, and nothing else here needs it.
    from landswell.agent.check import SAMPLE_GOAL, check_agent

    state = request.app.state
    return asdict(
        await check_agent(
            state.sessionmaker,
            state.settings,
            goal or SAMPLE_GOAL,
            with_board=board,
            model=model,
            effort=effort,
        )
    )


@router.post("/check-picks")
async def check_the_picks(
    request: Request,
    model: Annotated[str | None, Body()] = None,
    effort: Annotated[str | None, Body()] = None,
) -> dict[str, Any]:
    """Pick jobs for a made-up person the way it's done every day."""
    state = request.app.state
    return asdict(await check_picks(state.sessionmaker, state.settings, model=model, effort=effort))


@router.post("/check-letter")
async def check_a_letter(
    request: Request,
    job_id: Annotated[int | None, Body()] = None,
    short: Annotated[bool, Body()] = False,
    own_words: Annotated[str | None, Body()] = None,
    question: Annotated[str | None, Body()] = None,
    max_chars: Annotated[int | None, Body()] = None,
    model: Annotated[str | None, Body()] = None,
    effort: Annotated[str | None, Body()] = None,
    system: Annotated[str | None, Body()] = None,
    tone: Annotated[VoiceName, Body()] = "plain",
    opens: Annotated[Opening, Body()] = "them",
    samples: Annotated[list[str], Body(max_length=MOST_SAMPLES)] = [],  # noqa: B006
) -> dict[str, Any]:
    """Have a letter written for a made-up person, or an answer to a question in a form, and
    show what the checks make of it. `system` tries other instructions, and `samples` are texts
    for the tone "own"."""
    state = request.app.state
    found = await check_letter(
        state.sessionmaker, state.settings, job_id=job_id, short=short, own_words=own_words,
        question=question, max_chars=max_chars, model=model, effort=effort, system=system,
        tone=tone, opens=opens, samples=samples,
    )  # fmt: skip
    if found is None:
        raise ApiError(404, "not_found", "There's no ad like that.")
    return asdict(found)


@router.post("/check-cv")
async def check_a_cv(
    request: Request,
    job_id: Annotated[int | None, Body()] = None,
    model: Annotated[str | None, Body()] = None,
    effort: Annotated[str | None, Body()] = None,
) -> dict[str, Any]:
    """Get a made-up person's CV ready for a job, and show every change."""
    state = request.app.state
    found = await check_cv(
        state.sessionmaker, state.settings, job_id=job_id, model=model, effort=effort
    )
    if found is None:
        raise ApiError(404, "not_found", "There's no ad like that.")
    return asdict(found)
