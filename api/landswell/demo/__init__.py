"""A made-up person's job search over the real jobs, for people without an account.

Mira's profile and board are stored like anyone's, and put back every night with their dates
counted from that day (stage.py). Whoever opens the demo gets a copy to try things on for a
day (visitors.py). The demo asks no models: what the agent does in it is a recording of a real
run (reel.py), and so are the letter (letter.py) and the questions for her interview
(interview.py).
"""

import uuid
from datetime import datetime

# She has a profile like everyone else, but nobody can sign in as her.
DEMO_PERSON = uuid.UUID("00000000-0000-4000-8000-0000000de300")


class NotKept(Exception):
    """A recording that isn't fit to be shown, and when it's worth trying again."""

    def __init__(self, reason: str, retry_at: datetime | None = None) -> None:
        super().__init__(reason)
        self.retry_at = retry_at
