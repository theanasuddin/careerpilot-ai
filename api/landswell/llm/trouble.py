"""Why someone's own model didn't answer, in words for the person whose account it is.

Everyone else's models are our concern: when one is busy, the next one takes over and nobody has
to know. An own model that stays silent may need something from the person, so they hear about it.
"""

import re
from typing import Literal

Trouble = Literal[
    "no_credit", "limit", "disconnected", "nobody", "busy", "flagged", "slow", "failed"
]

_WHY: dict[Trouble, str] = {
    "no_credit": "there's no credit left in your OpenRouter account",
    "limit": "the limit you've set for Landswell at OpenRouter is used up",
    "disconnected": "OpenRouter no longer accepts the key, so connect your account again",
    "nobody": "at the moment nobody offers it at OpenRouter without keeping what it reads",
    "busy": "it's getting too many questions right now",
    "flagged": "a safety check at OpenRouter stopped the question",
    "slow": "it took too long",
    "failed": "something went wrong at OpenRouter",
}
_CODES: dict[int, Trouble] = {401: "disconnected", 402: "no_credit", 404: "nobody", 429: "busy"}


def trouble_with(status: str, error: str | None) -> Trouble:
    """From what the log of model calls says about it."""
    said = error or ""
    code = int(match[0]) if (match := re.match(r"\d{3}(?=:)", said)) else 0
    if code in (402, 403) and re.search(r"\b(?:limit|budget)\b", said, re.IGNORECASE):
        return "limit"
    if code == 403:
        return "flagged"
    return _CODES.get(code, "slow" if status == "timeout" else "failed")


def in_words(title: str, trouble: Trouble) -> str:
    return f"{title} didn't answer: {_WHY[trouble]}."
