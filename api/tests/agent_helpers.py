"""Made-up openings, a desk to work at and a model that follows a script, for the agent's tests."""

import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx2
from agents.items import TResponseOutputItem
from agents.testing import assistant_message, function_call
from agents.tool_context import ToolContext
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.agent.desk import Desk, open_desk
from landswell.agent.steps import Step, Steps
from landswell.agent.tools import TOOLS
from landswell.db.models import AgentRun, Job, JobRequirements
from landswell.jobs.ingest import ingest_board
from landswell.jobs.reading import read_ads
from tests.jobs_helpers import add_company, posting
from tests.matching_helpers import add_person
from tests.openrouter_helpers import SONNET


@dataclass(frozen=True)
class Opening:
    title: str
    asks: tuple[str, ...]
    place: str = "Tampere, Finland"
    company: str = "acme"
    work_mode: str = "onsite"
    days_old: int = 5
    duty: str = "Keep the booking service of a ferry line running"


# For someone who builds data pipelines in Python and lives in Helsinki.
PIPELINES = Opening("Data Engineer", ("Python", "SQL", "Spark", "Airflow"), "Helsinki, Finland")
FERRIES = Opening("Backend Developer", ("Python", "SQL", "Docker"))
SAUNAS = Opening(
    "Backend Engineer", ("Python", "Docker", "Kubernetes"), "Finland", "borealis", "remote", 3
)
FINNISH = Opening("Backend Developer, Tampere", ("Java", "Fluent Finnish"), company="cargo")
OLD = Opening("Senior Backend Engineer", ("Go", "Kubernetes"), company="cargo", days_old=200)
SALES = Opening("Account Executive", ("Salesforce", "Fluent Finnish"), "Helsinki, Finland")
BERLIN = Opening("Senior Data Engineer", ("Python", "SQL", "Spark", "dbt"), "Berlin, Germany")
OPENINGS = (PIPELINES, FERRIES, SAUNAS, FINNISH, OLD, SALES, BERLIN)


async def add_openings(session: AsyncSession, *openings: Opening) -> dict[Opening, int]:
    """Save these and read them by the rules. Returns their IDs."""
    now = datetime.now(UTC)
    for name in dict.fromkeys(opening.company for opening in openings):
        company = await add_company(session, name)
        ours = [opening for opening in openings if opening.company == name]
        jobs = [
            posting(
                f"{name}-{number}",
                title=opening.title,
                locations=[opening.place],
                work_mode=opening.work_mode,
                published_at=now - timedelta(days=opening.days_old),
                url=f"https://job-boards.greenhouse.io/{name}/jobs/{number}",
                description_html=f"<p>{opening.title} at {name.title()}, {opening.place}.</p>"
                f"<h3>What you will do</h3><ul><li>{opening.duty}</li></ul>"
                "<h3>Requirements</h3><ul>"
                + "".join(f"<li>{line}</li>" for line in opening.asks)
                + "</ul>",
            )
            for number, opening in enumerate(ours, start=1)
        ]
        await ingest_board(session, company, jobs)
    await read_ads(session)
    await session.commit()
    rows = await session.execute(select(Job.id, Job.title, Job.company_name))
    ids = {(title, company.lower()): job_id for job_id, title, company in rows}
    return {opening: ids[opening.title, opening.company] for opening in openings}


async def set_up(
    app: FastAPI, user_id: uuid.UUID, *openings: Opening, **wants: Any
) -> dict[Opening, int]:
    """The person from the matching tests, and openings for them to find."""
    async with app.state.sessionmaker() as session:
        ids = await add_openings(session, *(openings or OPENINGS))
        await add_person(session, user_id, **wants)
    return ids


async def add_round(app: FastAPI, user_id: uuid.UUID) -> None:
    """A daily round from long ago, as if they'd been here for a while."""
    run_id, long_ago = uuid.uuid4(), datetime(2026, 11, 2, 5, tzinfo=UTC)
    run = AgentRun(
        id=run_id, chat_id=run_id, user_id=user_id, scheduled=True, goal="", created_at=long_ago
    )
    async with app.state.sessionmaker() as session:
        session.add(run)
        await session.commit()


async def last_day(app: FastAPI, job_id: int, in_days: int) -> date:
    """As if the ad said until when someone can apply."""
    day = datetime.now(UTC).date() + timedelta(days=in_days)
    async with app.state.sessionmaker() as session:
        found = await session.get_one(JobRequirements, job_id)
        found.closes_on = day
        found.closing_text = f"Send your application by {day:%-d %B %Y}."
        await session.commit()
    return day


async def desk_of(
    app: FastAPI, user_id: uuid.UUID, listener: Callable[[Step], Awaitable[None]] | None = None
) -> Desk:
    steps = Steps(listener) if listener else Steps()
    return await open_desk(app.state.sessionmaker, app.state.settings, user_id, steps)


async def call(desk: Desk, name: str, **sent: Any) -> str:
    """What the model hears when it calls a tool."""
    [tool] = [tool for tool in TOOLS if tool.name == name]
    sent = {"why": "To see what's there"} | sent
    context = ToolContext(
        desk, tool_name=name, tool_call_id="call_1", tool_arguments=json.dumps(sent)
    )
    return await tool.on_invoke_tool(context, json.dumps(sent))


# Stand-ins for the providers

GPT, QWEN, CLOUDFLARE = "openai/gpt-oss-120b", "qwen/qwen3.8-27b", "@cf/openai/gpt-oss-120b"


def chat(
    text: str | None = "None of them fit.",
    *,
    tool: str | None = None,
    sent: str = '{"why": "Look"}',
    tokens: tuple[int, int, int] = (900, 0, 40),
) -> httpx2.Response:
    """An answer in OpenAI's chat format. `tokens` are read, read before and written."""
    message: dict[str, Any] = {"role": "assistant", "content": text}
    if tool:
        function = {"name": tool, "arguments": sent}
        call = {"id": "c9", "type": "function", "function": function}
        message = {"role": "assistant", "content": None, "tool_calls": [call]}
    read, cached, written = tokens
    return httpx2.Response(
        200,
        json={
            "id": "chat-1",
            "object": "chat.completion",
            "created": 1_790_000_000,
            "model": "any",
            "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": read,
                "completion_tokens": written,
                "total_tokens": read + written,
                "prompt_tokens_details": {"cached_tokens": cached},
            },
        },
    )


def refused(status: int, message: str, **headers: str) -> httpx2.Response:
    return httpx2.Response(
        status,
        json={"error": {"message": message}},
        headers={name.replace("_", "-"): value for name, value in headers.items()},
    )


type Reply = httpx2.Response | Exception


class World:
    """All providers. Each model gives its replies in turn, and the last one from then on."""

    def __init__(self, **replies: list[Reply]) -> None:
        names = {"gpt": GPT, "qwen": QWEN, "cloudflare": CLOUDFLARE, "own": SONNET.name}
        self._replies = {names[name]: list(given) for name, given in replies.items()}
        self.asked: list[dict[str, Any]] = []
        self.keys: list[str] = []

    @property
    def models(self) -> list[str]:
        return [body["model"] for body in self.asked]

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.asked.append(body)
        self.keys.append(request.headers["authorization"].removeprefix("Bearer "))
        replies = self._replies.get(body["model"], [refused(500, "Down")])
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        if isinstance(reply, Exception):
            raise reply
        return httpx2.Response(reply.status_code, content=reply.content, headers=reply.headers)


# The words of a scripted model


def calls(name: str, call_id: str = "call_1", **sent: Any) -> list[TResponseOutputItem]:
    return [function_call(name, {"why": "To see what's there"} | sent, call_id=call_id)]


def says(text: str) -> list[TResponseOutputItem]:
    return [assistant_message(text)]
