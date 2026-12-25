"""Giving the agent a goal, watching it work, and answering when it asks."""

import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse
from sqlalchemy import func, not_, or_, select

from landswell.agent import runs
from landswell.api.agent_views import (
    chat_refs,
    next_employer,
    picks_out,
    runs_out,
    suggestions,
)
from landswell.api.schemas import (
    ERROR_RESPONSES,
    AgentOut,
    ChatOut,
    ErrorOut,
    GoalIn,
    NextRoundOut,
    PicksOut,
    ReplyIn,
    RunOut,
)
from landswell.applications.board import count_stages
from landswell.core.auth import CurrentUser, CurrentUserDep
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.core.live import Live
from landswell.db import repositories
from landswell.db.models import AgentRun
from landswell.db.usage import DAILY_LIMITS, left_today
from landswell.demo import reel
from landswell.jobs.search import read_viewer
from landswell.scout.round import last_round, next_round

router = APIRouter(prefix="/agent", tags=["agent"], responses=ERROR_RESPONSES)

CHATS = 50
RUNS_A_DAY = DAILY_LIMITS["run_agent"]

_PROBLEMS: dict[type[Exception], tuple[int, str, str]] = {
    runs.NoSuchRun: (404, "not_found", "We couldn't find that chat."),
    runs.StillWorking: (
        409,
        "still_working",
        "The agent is still busy with your last goal. Let it finish, or stop it first.",
    ),
    runs.WaitsForAnswer: (
        409,
        "waits_for_answer",
        "The agent is waiting for your yes or no in this chat.",
    ),
    runs.NothingToAnswer: (409, "nothing_to_answer", "You've answered this already."),
    runs.LimitReached: (
        429,
        "daily_limit",
        f"You've used today's {RUNS_A_DAY} questions to the agent. Try again tomorrow.",
    ),
}
_ONLY_RECORDED = (
    "The agent in the demo plays back real runs, so it only knows the goals on this page. With an "
    "account you can ask it anything about your search."
)
_NO_CHAT: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorOut, "description": "No such chat"}
}
_NOT_NOW: dict[int | str, dict[str, Any]] = {
    409: {"model": ErrorOut, "description": "The agent is busy, or waits for something else"}
}


@contextmanager
def _in_plain_words() -> Iterator[None]:
    try:
        yield
    except tuple(_PROBLEMS) as exc:
        raise ApiError(*_PROBLEMS[type(exc)]) from exc


@router.get("")
async def read_agent(user: CurrentUserDep, session: SessionDep) -> AgentOut:
    """Earlier chats, goals to begin with, and how many are left today."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await runs.end_quiet_runs(session, user.id)
    await session.commit()
    # A round that picked nothing is no chat to come back to.
    picked = func.jsonb_array_length(AgentRun.answer["jobs"]) > 0
    latest = (
        select(AgentRun)
        .where(AgentRun.user_id == user.id, or_(not_(AgentRun.scheduled), picked))
        .order_by(AgentRun.created_at.desc())
        .limit(200)
    )
    chats = chat_refs(reversed((await session.scalars(latest)).all()))
    return AgentOut(
        chats=chats[:CHATS],
        suggestions=await reel.goals_on_show(session)
        if user.in_demo
        else suggestions(
            await read_viewer(session, user.id),
            await repositories.get_preferences(session, user.id),
            await count_stages(session, user.id),
            await next_employer(session, user.id),
        ),
        runs_left=await left_today(session, user.id, "run_agent"),
        runs_a_day=RUNS_A_DAY,
    )


@router.get("/picks")
async def read_picks(user: CurrentUserDep, session: SessionDep) -> PicksOut | None:
    """What the last round picked. Null when there hasn't been one for a day."""
    run = await last_round(session, user.id)
    return await picks_out(session, user.id, run) if run else None


@router.get("/next-round")
async def read_next_round(
    user: CurrentUserDep, session: SessionDep, request: Request
) -> NextRoundOut:
    """When the scheduler picks jobs for them next."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    emails = request.app.state.settings.can_email
    wants = await repositories.get_preferences(session, user.id)
    return NextRoundOut(
        at=await next_round(session, user.id, emails=emails),
        by_email=emails and wants.digest_enabled,
    )


@router.get("/chats/{chat_id}", responses=_NO_CHAT)
async def read_chat(chat_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> ChatOut:
    await runs.end_quiet_runs(session, user.id)
    await session.commit()
    found = await session.scalars(
        select(AgentRun)
        .where(AgentRun.user_id == user.id, AgentRun.chat_id == chat_id)
        .order_by(AgentRun.created_at)
    )
    chat = found.all()
    if not chat:
        raise ApiError(*_PROBLEMS[runs.NoSuchRun])
    return ChatOut(id=chat_id, runs=await runs_out(session, user.id, chat))


@router.delete("/chats/{chat_id}", status_code=204, responses=_NOT_NOW)
async def delete_chat(chat_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> None:
    """Delete a chat with everything in it. Jobs that the agent saved stay on the list."""
    with _in_plain_words():
        await runs.delete_chat(session, user.id, chat_id)


async def _started(
    body: GoalIn, user: CurrentUserDep, session: SessionDep, request: Request
) -> AsyncIterator[Live]:
    await repositories.get_or_create_profile(session, user.id, user.email)
    if user.in_demo and (body.chat_id or body.goal not in await reel.goals_on_show(session)):
        raise ApiError(403, "demo", _ONLY_RECORDED)
    with _in_plain_words():
        run_id = await runs.begin(session, user.id, body.goal, body.chat_id)
    async with _live(run_id, user, request) as live:
        yield live


def _live(run_id: uuid.UUID, user: CurrentUser, request: Request) -> Live:
    state = request.app.state
    if user.in_demo:
        return reel.replay(state.sessionmaker, run_id)
    return runs.live_run(state.sessionmaker, state.settings, run_id)


@router.post(
    "/runs",
    response_class=EventSourceResponse,
    responses={
        **_NO_CHAT,
        **_NOT_NOW,
        429: {"model": ErrorOut, "description": "Today's questions are used up"},
    },
)
async def start_run(
    live: Annotated[Live, Depends(_started)], user: CurrentUserDep, request: Request
) -> AsyncIterator[RunOut]:
    """Give the agent a goal. The answer is a stream: the whole run again after every change.

    Closing the stream doesn't stop the run. GET the chat to see how it went.
    """
    async for state in _states(request, user.id, live):
        yield state


async def _resumed(
    run_id: uuid.UUID, body: ReplyIn, user: CurrentUserDep, session: SessionDep, request: Request
) -> AsyncIterator[Live | None]:
    with _in_plain_words():
        ready = await runs.reply(
            session, user.id, run_id, body.step,
            approved=body.approved, jobs=body.jobs, comment=body.comment,
        )  # fmt: skip
    if not ready:
        yield None
        return
    async with _live(run_id, user, request) as live:
        yield live


@router.post(
    "/runs/{run_id}/reply",
    response_class=EventSourceResponse,
    responses={**_NO_CHAT, **_NOT_NOW},
)
async def reply_to_run(
    run_id: uuid.UUID,
    live: Annotated[Live | None, Depends(_resumed)],
    user: CurrentUserDep,
    request: Request,
) -> AsyncIterator[RunOut]:
    """Say yes or no to what the agent wants to change. It goes on, and so does the stream."""
    if live is None:
        # Another step waits for an answer too.
        if state := await _state_of(request, user.id, run_id):
            yield state
        return
    async for state in _states(request, user.id, live):
        yield state


@router.post("/runs/{run_id}/stop", responses=_NO_CHAT)
async def stop_run(run_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> RunOut:
    """Stop after the step it's on."""
    with _in_plain_words():
        await runs.ask_to_stop(session, user.id, run_id)
    run = await session.get_one(AgentRun, run_id)
    await session.refresh(run)
    [state] = await runs_out(session, user.id, [run])
    return state


async def _states(request: Request, user_id: uuid.UUID, live: Live) -> AsyncIterator[RunOut]:
    async for _ in live.changes():
        if state := await _state_of(request, user_id, live.id):
            yield state


async def _state_of(request: Request, user_id: uuid.UUID, run_id: uuid.UUID) -> RunOut | None:
    """The run as it's stored, so a stream and a later look at the chat say the same."""
    async with request.app.state.sessionmaker() as session:
        run = await session.get(AgentRun, run_id)
        return (await runs_out(session, user_id, [run]))[0] if run else None
