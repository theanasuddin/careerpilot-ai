"""For people who were invited, but come after the link in their invitation has run out."""

from fastapi import APIRouter, Request

from careerpilot.account import sign_ins
from careerpilot.api.schemas import ErrorOut, InvitedIn
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.core.limits import Limiter, address_of

router = APIRouter(prefix="/invitations", tags=["invitations"])

# A whole university can share one address.
_renewals = Limiter(30, 60 * 60)


@router.post(
    "/renew",
    status_code=204,
    responses={429: {"model": ErrorOut, "description": "Too many from one address"}},
)
async def renew_invitation(body: InvitedIn, request: Request, session: SessionDep) -> None:
    """From here on Supabase sends them a sign-in link whenever they ask for one. The answer is
    the same for every address, so nobody can find out here who has an invitation."""
    if wait := _renewals.wait_for(address_of(request)):
        raise ApiError(
            429,
            "too_many",
            "That was a lot of tries from your network. Wait an hour, then try again.",
            retry_after=wait,
        )
    await sign_ins.renew_invitation(session, body.email)
    await session.commit()
