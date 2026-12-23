"""What the app logs as an error goes to Sentry, if SENTRY_DSN says where.

By itself Sentry's SDK listens in on every request, query and call to a model, and passes on what
was in them. Here that could be someone's CV. So it only gets to hear the log, and of that only
what's picked out below leaves the server.
"""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from types import TracebackType
from typing import TYPE_CHECKING, Any, cast

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from careerpilot.core.config import Settings
from careerpilot.core.limits import Limiter

if TYPE_CHECKING:
    from sentry_sdk.transport import Transport
    from sentry_sdk.types import Event, Hint

# How long an answer waits for its report.
MOST_SECONDS = 2.0

_KEPT = ("event_id", "timestamp", "platform", "level", "logger", "environment", "release", "sdk")
_QUOTED = re.compile(r"""(?<!\w)(["'`])(.*?)\1(?!\w)""")
_NAME = re.compile(r"[\w.-]{1,60}")
_ID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")


class Reporter:
    def __init__(self, settings: Settings, transport: "type[Transport] | None" = None) -> None:
        # Loading it takes a tenth of a second, so only those who use it pay for it.
        import sentry_sdk
        from sentry_sdk.integrations.dedupe import DedupeIntegration
        from sentry_sdk.integrations.logging import LoggingIntegration

        # Without this, a task that fails every minute would use up a month of reports in four days.
        self._again = Limiter(1, 600)
        self._waiting = False
        self._flush: Callable[[float], None] = sentry_sdk.flush
        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.environment,
            release=settings.vercel_git_commit_sha,
            default_integrations=False,
            auto_enabling_integrations=False,
            integrations=[
                LoggingIntegration(level=None, breadcrumb_level=None, event_level=logging.ERROR),
                DedupeIntegration(),
            ],
            data_collection={"user_info": False, "stack_frame_variables": False},
            before_send=self._pick,
            send_client_reports=False,
            transport=transport,
        )

    def _pick(self, event: "Event", hint: "Hint") -> "Event | None":
        record: logging.LogRecord = hint["log_record"]
        if self._again.wait_for(_place(record)):
            return None
        picked = only_what_helps(event, record)
        self._waiting = self._waiting or picked is not None
        return picked

    async def deliver(self) -> None:
        """Wait until everything is out. A thread of Sentry's own does the sending."""
        if self._waiting:
            self._waiting = False
            await asyncio.to_thread(self._flush, MOST_SECONDS)


class ReportFirst:
    """On Vercel everything stands still once an answer is complete, so reports go out before."""

    def __init__(self, app: ASGIApp, deliver: Callable[[], Awaitable[None]]) -> None:
        self.app, self.deliver = app, deliver

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_after(message: Message) -> None:
            if message["type"] == "http.response.body" and not message.get("more_body"):
                await self.deliver()
            await send(message)

        await self.app(scope, receive, send_after)


def only_what_helps(event: "Event", record: logging.LogRecord) -> "Event | None":
    """The error, the way through our code that led there, and the line we logged about it."""
    picked: dict[str, Any] = {name: value for name, value in event.items() if name in _KEPT}
    if record.name.startswith("careerpilot."):
        # Sentry puts reports with the same message together, so it gets the pattern too.
        picked["logentry"] = {"message": record.msg, "formatted": tidy(record.getMessage())}
    if caught := event.get("exception"):
        picked["exception"] = {
            "values": [{**each, "value": tidy(each.get("value"))} for each in caught["values"]]
        }
    return cast("Event", picked) if picked.keys() & {"logentry", "exception"} else None


def tidy(message: object) -> str:
    """Errors quote what they stumbled over. That stays when it looks like a name in our code, as in
    'title', and goes when it doesn't, as in 'Anna Virtanen'. The web app does the same (sentry.ts).
    """
    line = str(message or "").split("\n", 1)[0]
    line = _QUOTED.sub(
        lambda quoted: quoted[0] if _NAME.fullmatch(quoted[2]) else f"{quoted[1]}\u2026{quoted[1]}",
        line,
    )
    return _ID.sub(":id", line)[:300]


def _place(record: logging.LogRecord) -> str:
    """The same whenever the same thing goes wrong on the same way through the code."""
    kind, _, trace = record.exc_info or (None, None, None)
    way = [f"{record.name}:{record.lineno}", getattr(kind, "__name__", "")]
    step: TracebackType | None = trace
    while step:
        way.append(f"{step.tb_frame.f_code.co_filename}:{step.tb_lineno}")
        step = step.tb_next
    return " ".join(way)
