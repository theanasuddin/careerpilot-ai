"""What every connector returns, and the HTTP client they share.

Each connector reads one employer's public job board and turns its postings into
`NormalizedJob`s. Connectors don't touch the database; `careerpilot.jobs.ingest` does that.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Literal, Protocol

import httpx

from careerpilot import __version__

Ats = Literal["greenhouse", "lever", "ashby", "recruitee", "teamtailor"]
Region = Literal["us", "eu"]
WorkMode = Literal["onsite", "hybrid", "remote"]
EmploymentType = Literal["full_time", "part_time", "contract", "internship", "thesis"]

# Honest identification: who we are and where to read about it.
USER_AGENT = f"CareerPilot/{__version__} (+https://careerpilot-web-chi.vercel.app)"
TIMEOUT = httpx.Timeout(20.0, connect=10.0)


@dataclass(frozen=True)
class Board:
    """One employer's job board on one ATS."""

    ats: Ats
    token: str
    region: Region = "us"


@dataclass
class NormalizedJob:
    source: Ats
    external_id: str
    title: str
    url: str
    description_html: str = ""
    apply_url: str | None = None
    company_name: str | None = None
    department: str | None = None
    # Each place the job is offered, as the board wrote it.
    locations: list[str] = field(default_factory=list)
    # ISO country codes the board gave as structured data, if any.
    country_codes: list[str] = field(default_factory=list)
    work_mode: WorkMode | None = None
    employment_type: EmploymentType | None = None
    language: str | None = None
    published_at: datetime | None = None
    # The posting as the board sent it, minus the long text fields.
    raw: dict[str, Any] = field(default_factory=dict)


class SourceError(Exception):
    """The board couldn't be read. The message is shown to people, so keep it plain."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


class BoardNotFound(SourceError):
    def __init__(self, board: Board) -> None:
        super().__init__(
            f"{board.ats.title()} has no job board called '{board.token}'.", retryable=False
        )


class JobSource(Protocol):
    def board_url(self, board: Board) -> str: ...

    async def fetch(self, client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]: ...


ClientFactory = Callable[[], httpx.AsyncClient]


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=TIMEOUT,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json, application/xml;q=0.9"},
        follow_redirects=True,
    )


async def get(client: httpx.AsyncClient, url: str, board: Board) -> httpx.Response:
    """GET with the error handling every connector wants."""
    name = board.ats.title()
    try:
        response = await client.get(url)
    except httpx.TimeoutException as exc:
        raise SourceError(f"{name} didn't answer in time.") from exc
    except httpx.HTTPError as exc:
        raise SourceError(f"We couldn't reach {name}.") from exc
    if response.status_code == 404:
        raise BoardNotFound(board)
    if response.status_code == 429:
        raise SourceError(f"{name} asked us to slow down.")
    if response.status_code >= 500:
        raise SourceError(f"{name} had a problem on its side (status {response.status_code}).")
    if response.status_code >= 400:
        raise SourceError(
            f"{name} refused the request (status {response.status_code}).", retryable=False
        )
    return response


def without(payload: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if key not in keys}


def join_place(*parts: object) -> str:
    """Join a place's name, city and country, skipping parts the text already says
    ("Minneapolis, USA" plus "Minneapolis" plus "USA" is just "Minneapolis, USA")."""
    text = ""
    for part in parts:
        if not isinstance(part, str) or not part.strip():
            continue
        part = part.strip()
        if part.casefold() in text.casefold():
            continue
        text = f"{text}, {part}" if text else part
    return text


def first_text(*values: object) -> str | None:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def parse_time(value: object) -> datetime | None:
    """Read the timestamps boards send: ISO 8601, RFC 822, epoch milliseconds or
    Recruitee's "2026-05-29 12:07:10 UTC"."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, int | float):
            return datetime.fromtimestamp(value / 1000, UTC)
        if not isinstance(value, str):
            return None
        text = value.strip()
        if text.endswith(" UTC"):
            return datetime.strptime(text, "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=UTC)
        if text[:1].isdigit():
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        else:
            parsed = parsedate_to_datetime(text)
    except (ValueError, TypeError, OverflowError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
