"""The demo: a copy of a made-up person's search for whoever wants to look around."""

from fastapi import APIRouter, Request

from careerpilot.api.schemas import DemoOut, ErrorOut
from careerpilot.core.auth import CurrentUserDep
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.core.limits import Limiter, address_of
from careerpilot.demo.visitors import Full, NotReady, leave, welcome

router = APIRouter(prefix="/demo", tags=["demo"])

# A whole office can share one address, and everyone gets a copy.
_copies = Limiter(10, 60 * 60)


@router.post(
    "",
    responses={
        429: {"model": ErrorOut, "description": "Too many copies for one address"},
        503: {"model": ErrorOut, "description": "There's no room, or no demo"},
    },
)
async def open_demo(request: Request, session: SessionDep) -> DemoOut:
    """A copy to try things on, and the token for it. Both are gone after a day."""
    if wait := _copies.wait_for(address_of(request)):
        raise ApiError(
            429,
            "too_many",
            f"The demo was opened {_copies.most} times from your network within an hour. "
            "Try again a little later.",
            retry_after=wait,
        )
    try:
        return DemoOut.model_validate(await welcome(session))
    except NotReady as exc:
        raise ApiError(
            503, "demo_not_ready", "The demo is being set up. Try again in a minute."
        ) from exc
    except Full as exc:
        raise ApiError(
            503, "demo_full", "A lot of people are in the demo right now. Try again in an hour."
        ) from exc


@router.delete("", status_code=204, responses={401: {"model": ErrorOut}})
async def leave_demo(user: CurrentUserDep, session: SessionDep) -> None:
    """Throw the copy away before its day is over. Nothing happens to anyone's account."""
    if user.in_demo:
        await leave(session, user.id)
