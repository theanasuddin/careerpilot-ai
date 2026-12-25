"""How long a run may still work."""

import time

# Most runs take four to six questions to a model. This is for the ones that wander.
RUN_SECONDS = 150.0
# Our server stops whatever it's at after 300 seconds, letters included.
MOST_SECONDS = 260.0
# What it takes to write an answer after a letter is done.
ROOM_TO_ANSWER = 40.0


class Deadline:
    """When a run has to be over. Waiting for the person doesn't count. Writing a letter takes
    as long as a whole search, so that doesn't count either, up to when the server stops."""

    def __init__(self, seconds: float = RUN_SECONDS, most: float = MOST_SECONDS) -> None:
        now = time.monotonic()
        self._end, self._last = now + seconds, now + max(most, seconds)

    @property
    def left(self) -> float:
        """For questions and quick tools."""
        return max(min(self._end, self._last) - time.monotonic(), 0.0)

    @property
    def at_most(self) -> float:
        """For everything, until the server stops."""
        return max(self._last - time.monotonic(), 0.0)

    def leave_out(self, seconds: float) -> None:
        """Don't count these, and see that there's enough for an answer after them."""
        self._end = max(self._end + seconds, time.monotonic() + ROOM_TO_ANSWER)
