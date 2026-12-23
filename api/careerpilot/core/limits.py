"""How often one address and one person may ask for something.

The counts are in memory, so a server that has just started knows nothing and two servers count
on their own. That's enough to stop a script that runs wild. What each person may use of the
models is counted in the database (db/usage.py).
"""

import ipaddress
import time
from collections import OrderedDict, deque
from collections.abc import Callable

from fastapi import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from careerpilot.core.errors import ApiError, as_response

# With more addresses than this we forget those that have been quiet the longest.
MOST_KNOWN = 10_000


class Limiter:
    """So many times in so many seconds, for everyone on their own."""

    def __init__(
        self, most: int, seconds: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.most, self.seconds = most, seconds
        self._clock = clock
        self._times: OrderedDict[str, deque[float]] = OrderedDict()

    def wait_for(self, who: str) -> float:
        """Count one more. Returns 0 when it's fine, or the seconds until it is again."""
        now = self._clock()
        times = self._times.setdefault(who, deque())
        self._times.move_to_end(who)
        while len(self._times) > MOST_KNOWN:
            self._times.popitem(last=False)
        while times and times[0] <= now - self.seconds:
            times.popleft()
        if len(times) >= self.most:
            return times[0] + self.seconds - now
        times.append(now)
        return 0


class LimitAddresses:
    """Turns an address away that asks for too much, before anything looks at what it wants."""

    def __init__(self, app: ASGIApp, limiter: Limiter) -> None:
        self.app, self.limiter = app, limiter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        wait = 0.0
        if scope["type"] == "http":
            wait = self.limiter.wait_for(address_of(Request(scope)))
        answer = as_response(too_much(wait)) if wait else self.app
        await answer(scope, receive, send)


def too_much(wait: float) -> ApiError:
    return ApiError(
        429,
        "too_many",
        "That was a lot at once. Wait a minute, then try again.",
        retry_after=wait,
    )


def address_of(request: Request) -> str:
    """Vercel writes this header itself, so nobody can pretend to be somewhere else."""
    said = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
    try:
        address = ipaddress.ip_address(said)
    except ValueError:
        return said
    if address.version == 4:
        return said
    # With IPv6 every home has more addresses than anyone could count, all in one network.
    return str(ipaddress.ip_network((address, 64), strict=False))
