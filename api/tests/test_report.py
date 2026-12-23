"""What Sentry gets to hear, and what it doesn't."""

import json
import logging
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from typing import Any, ClassVar

import httpx
import pytest
import sentry_sdk
from fastapi import Request
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport

from careerpilot import main
from careerpilot.core.config import Settings
from careerpilot.core.report import Reporter, ReportFirst, tidy

log = logging.getLogger("careerpilot.tests")

# Reports come with a few lines of code around each step, so these stand far from any that fails.
NAME, PHONE = "Virtanen", "040 123 4567"
ID = "5f0c1c2e-8a43-4c55-9d3e-1b2a3c4d5e6f"


class Kept(Transport):
    """Keeps what would go to Sentry."""

    events: ClassVar[list[dict[str, Any]]] = []
    # What happened, in order.
    diary: ClassVar[list[str]] = []

    def capture_envelope(self, envelope: Envelope) -> None:
        event = envelope.get_event()
        assert event is not None and len(envelope.items) == 1
        self.events.append(json.loads(json.dumps(event, default=str)))
        self.diary.append("told")

    def flush(self, timeout: float, callback: Any = None) -> None:
        self.diary.append("sent")


@pytest.fixture
def reporter(settings: Settings) -> Iterator[Reporter]:
    Kept.events.clear()
    Kept.diary.clear()
    there = {
        "sentry_dsn": "https://key@o1.ingest.de.sentry.io/2",
        "vercel_git_commit_sha": "40af2a7",
    }
    yield Reporter(settings.model_copy(update=there), transport=Kept)
    sentry_sdk.get_global_scope().set_client(None)


@pytest.fixture
async def client(
    settings: Settings, reporter: Reporter, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    """The app, with something that fails over a CV."""
    monkeypatch.setattr(main, "Reporter", lambda _: reporter)
    app = main.create_app(settings.model_copy(update={"sentry_dsn": "https://key@example.com/2"}))

    @app.post("/cvs/{cv_id}/points")
    async def points(cv_id: str, request: Request) -> None:
        cv = (await request.body()).decode()
        try:
            int(cv)
        except ValueError as exc:
            raise LookupError(f"No line {cv!r} in 'points'") from exc

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


def fail(kind: type[Exception], message: str = "", logger: logging.Logger = log) -> None:
    try:
        raise kind(message)
    except kind:
        logger.exception("Reading %s broke off", message)


async def test_an_error_without_the_person(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"/cvs/{ID}/points?of={NAME}",
        content=f"{NAME}, {PHONE}",
        headers={"Authorization": f"Bearer {NAME}", "Cookie": f"who={NAME}"},
    )
    assert response.status_code == 500
    [event] = Kept.events
    assert event["logentry"] == {
        "message": "Unhandled error on %s %s",
        "formatted": "Unhandled error on POST /cvs/:id/points",
    }
    first, last = event["exception"]["values"]
    assert first["value"] == "invalid literal for int() with base 10: '\u2026'"
    assert (last["type"], last["value"]) == ("LookupError", "No line '\u2026' in 'points'")
    step = last["stacktrace"]["frames"][-1]
    assert step["function"] == "points"
    assert "raise LookupError" in step["context_line"]

    assert (event["environment"], event["release"]) == ("test", "40af2a7")

    everything = json.dumps(event)
    for private in (NAME, PHONE, ID, "Bearer", "vars"):
        assert private not in everything
    assert event.keys() == {
        "event_id", "timestamp", "platform", "level", "logger", "environment", "release", "sdk",
        "logentry", "exception",
    }  # fmt: skip
    # The server stands still once it has answered, so the report was out by then.
    assert Kept.diary == ["told", "sent"]


async def test_a_page_that_comes_in_pieces(reporter: Reporter) -> None:
    async def app(scope: Any, receive: Any, send: Any) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"Dear", "more_body": True})
        fail(TimeoutError)
        await send({"type": "http.response.body", "body": b"sorry"})

    async def receive() -> Any:
        raise AssertionError("Nobody asked")

    async def send(message: Any) -> None:
        Kept.diary.append(message.get("body", b"started").decode())

    await ReportFirst(app, reporter.deliver)({"type": "http"}, receive, send)
    assert Kept.diary == ["started", "Dear", "told", "sent", "sorry"]
    # Next time there's nothing to wait for.
    await reporter.deliver()
    assert Kept.diary[-1] == "sorry"


@pytest.mark.usefixtures("reporter")
def test_the_same_mistake_counts_once() -> None:
    for kind in (ValueError, ValueError, KeyError, ValueError):
        fail(kind)
    kinds = [event["exception"]["values"][0]["type"] for event in Kept.events]
    assert kinds == ["ValueError", "KeyError"]


@pytest.mark.usefixtures("reporter")
def test_other_peoples_code_only_gets_its_errors_through() -> None:
    log.warning("The model is busy")
    library = logging.getLogger("somebody.elses")
    library.error("Bad answer: %s", NAME)
    assert Kept.events == []
    fail(ValueError, f"Bad answer: '{NAME}, {PHONE}'", library)
    [event] = Kept.events
    assert "logentry" not in event
    assert event["exception"]["values"][0]["value"] == "Bad answer: '\u2026'"
    assert NAME not in json.dumps(event)


@pytest.mark.parametrize(
    ("message", "left"),
    [
        ("'NoneType' object has no attribute 'title'", None),
        ("Can't read the model's answer", None),
        ('No value in "body"\nDETAIL:  Failing row: (7, Anna)', 'No value in "body"'),
        ("No file at 'https://x.co/cvs/Anna.pdf'", "No file at '\u2026'"),
        (f"Run {ID} broke off", "Run :id broke off"),
        ("x" * 5000, "x" * 300),
    ],
)
def test_tidy(message: str, left: str | None) -> None:
    assert tidy(message) == (left or message)


def test_without_an_address_it_isnt_even_loaded() -> None:
    code = "import sys, careerpilot.main; sys.exit('sentry_sdk' in sys.modules)"
    subprocess.run([sys.executable, "-c", code], check=True)  # noqa: S603
