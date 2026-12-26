"""OpenRouter: one account for the models of some sixty companies.

People connect theirs with a button. They say yes on OpenRouter's own page, and we get a key that
only Landswell has: they can give it a limit or delete it there at any time. What it costs is
between them and OpenRouter. Our side of that is OAuth with PKCE, so the code that comes back
through their browser is worth nothing without what their page kept to itself.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import SecretStr

from landswell.core.config import Settings

TIMEOUT = httpx.Timeout(15.0, connect=5.0)
# Only companies that keep nothing of a question and learn nothing from it may answer. It's said
# with every question, whatever someone has set in their account.
KEEP_NOTHING: Mapping[str, Any] = {"zdr": True, "data_collection": "deny"}


class NotAccepted(Exception):
    """The code was used before or is too old, or they've deleted the key."""


class OutOfReach(Exception):
    """OpenRouter gave no answer that we understand."""


@dataclass(frozen=True)
class Credit:
    """What someone's key says about itself. How much is in the account isn't among it."""

    # In dollars.
    used_this_month: float
    # What's left of the limit they've set for Landswell. None without one.
    left: float | None
    # Questions to free models.
    free_left: int | None
    free_a_day: int | None


async def key_for_code(settings: Settings, code: str, verifier: str) -> SecretStr:
    """The key for what OpenRouter sent back with them. Raises NotAccepted or OutOfReach."""
    body = {"code": code, "code_verifier": verifier, "code_challenge_method": "S256"}
    payload = await _ask(settings, "POST", "/auth/keys", json=body)
    key = payload.get("key")
    if not isinstance(key, str) or not key:
        raise OutOfReach("No key in the answer")
    return SecretStr(key)


async def read_credit(settings: Settings, key: SecretStr) -> Credit:
    """Raises NotAccepted or OutOfReach."""
    payload = await _ask(settings, "GET", "/key", key=key)
    data = payload.get("data")
    try:
        assert isinstance(data, dict)
        left = data.get("limit_remaining")
        free = data.get("free_model_daily_requests") or {}
        return Credit(
            used_this_month=float(data.get("usage_monthly") or 0),
            left=None if left is None else float(left),
            free_left=free.get("remaining"),
            free_a_day=free.get("limit"),
        )
    except (AssertionError, AttributeError, TypeError, ValueError) as exc:
        raise OutOfReach("Nothing about the key") from exc


async def list_models(settings: Settings) -> list[dict[str, Any]]:
    """Every model that someone offers without keeping anything, and that can call tools and keep
    to a schema. Raises OutOfReach."""
    wanted = {
        # "strict" leaves out those that may keep a text for a while to look for misuse.
        "zdr": "strict",
        "supported_parameters": "structured_outputs,tools",
        "sort": "intelligence-high-to-low",
        "limit": "1000",
    }
    try:
        payload = await _ask(settings, "GET", "/models", params=wanted)
    except NotAccepted as exc:
        raise OutOfReach(str(exc)) from exc
    if not isinstance(rows := payload.get("data"), list):
        raise OutOfReach("No list in the answer")
    return [row for row in rows if isinstance(row, dict)]


async def _ask(
    settings: Settings, method: str, path: str, *, key: SecretStr | None = None, **what: Any
) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {key.get_secret_value()}"} if key else {}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.request(
                method, f"{settings.openrouter_url}{path}", headers=headers, **what
            )
        payload = response.json() if response.content else {}
    except (httpx.HTTPError, ValueError) as exc:
        raise OutOfReach(type(exc).__name__) from exc
    if response.status_code in (400, 401, 403):
        raise NotAccepted(f"{response.status_code} from {path}")
    if response.status_code != 200 or not isinstance(payload, dict):
        raise OutOfReach(f"{response.status_code} from {path}")
    return payload
