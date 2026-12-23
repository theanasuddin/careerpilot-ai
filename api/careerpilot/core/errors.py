"""One error shape for every response: {"error": {"code": ..., "message": ...}}.

Messages are written for the person using the app, so they say what happened and what to
do next.
"""

import logging
import math
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """`field` names the input the message belongs to, so the form can show it there.
    `retry_after` tells other programs how many seconds to wait."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        field: str = "",
        retry_after: float = 0,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.field = field
        self.retry_after = retry_after


def _body(code: str, message: str, **extra: object) -> dict[str, object]:
    return {"error": {"code": code, "message": message, **extra}}


def as_response(exc: ApiError) -> JSONResponse:
    extra = {"fields": [{"path": exc.field, "message": exc.message}]} if exc.field else {}
    return JSONResponse(
        status_code=exc.status_code,
        content=_body(exc.code, exc.message, **extra),
        headers={"Retry-After": str(math.ceil(exc.retry_after))} if exc.retry_after else None,
    )


async def _api_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return as_response(exc)


def _field_message(raw: str) -> str:
    # Pydantic prefixes messages from our own validators with "Value error, ".
    return raw.removeprefix("Value error, ")


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    fields = [
        {
            "path": ".".join(str(part) for part in err.get("loc", ()) if part != "body"),
            "message": _field_message(err.get("msg", "Invalid value")),
        }
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=_body("invalid_input", "Some fields need fixing.", fields=fields),
    )


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    messages = {
        404: ("not_found", "We couldn't find that."),
        405: ("method_not_allowed", "That action isn't supported here."),
    }
    code, message = messages.get(exc.status_code, ("http_error", str(exc.detail)))
    return JSONResponse(status_code=exc.status_code, content=_body(code, message))


SERVER_ERROR = _body("server_error", "Something went wrong on our side. Try again in a minute.")


class CatchUnexpectedErrors:
    """Turn an unhandled exception into our JSON error.

    Starlette's own catch-all sits outside every other middleware, so its responses miss
    the CORS headers and the browser reports a network error instead of our message.
    This middleware goes inside CORSMiddleware to avoid that.

    `explain` may know a harmless reason for it. Then the person hears that one, and the log
    stays quiet.
    """

    def __init__(
        self, app: ASGIApp, explain: Callable[[Request], Awaitable[ApiError | None]]
    ) -> None:
        self.app, self.explain = app, explain

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            reason = None if started else await self._harmless_reason(Request(scope))
            if reason is None:
                logger.error(
                    "Unhandled error on %s %s", scope.get("method"), scope.get("path"), exc_info=exc
                )
            if started:
                raise
            answer = as_response(reason) if reason else JSONResponse(SERVER_ERROR, status_code=500)
            await answer(scope, receive, send)

    async def _harmless_reason(self, request: Request) -> ApiError | None:
        try:
            return await self.explain(request)
        except Exception:
            # The database may be what's broken.
            return None


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
