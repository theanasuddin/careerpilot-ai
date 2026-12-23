"""How often one address may ask for something.

The counts are in memory, so a server that has just started knows nothing and two servers count
on their own. That's enough to stop a script that runs wild. What each person may use of the
models is counted in the database (db/usage.py).
"""

import time
from collections import OrderedDict, deque
from collections.abc import Callable

from fastapi import Request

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


def address_of(request: Request) -> str:
    """Vercel writes this header itself, so nobody can pretend to be somewhere else."""
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "")
