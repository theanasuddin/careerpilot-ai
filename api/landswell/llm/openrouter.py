"""OpenRouter: one account for the models of some sixty companies.

People connect theirs with a button. They say yes on OpenRouter's own page, and we get a key that
only Landswell has: they can give it a limit or delete it there at any time. What it costs is
between them and OpenRouter. Our side of that is OAuth with PKCE, so the code that comes back
through their browser is worth nothing without what their page kept to itself.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import SecretStr

from landswell.core.config import Settings

TIMEOUT = httpx.Timeout(15.0, connect=5.0)
# Only companies that keep nothing of a question and learn nothing from it may answer. It's said
# with every question, whatever someone has set in their account. Those that hold on to one for a
# while to look for misuse may answer as well, unless the account rules it out, so the others are
# asked by name: see `who_keeps_nothing`.
KEEP_NOTHING: Mapping[str, Any] = {"zdr": True, "data_collection": "deny"}
# What a model has to be able to do: keep to a form in its answer, and use tools for the agent.
_NEEDED = {"structured_outputs", "tools"}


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
        "supported_parameters": ",".join(sorted(_NEEDED)),
        "sort": "intelligence-high-to-low",
        "limit": "1000",
    }
    return await _list(settings, "/models", params=wanted)


async def who_keeps_nothing(settings: Settings) -> dict[str, tuple[str, ...]] | None:
    """For each model whom to ask, so that nobody holds on to a question, not even to look for
    misuse. None when OpenRouter doesn't say who does. Raises OutOfReach."""
    found: dict[str, dict[str, dict[str, bool]]] = {}
    for row in await _list(settings, "/endpoints/zdr"):
        # "mistralai/mistral-5-flash", "mistral/eu", False
        match row.get("model_id"), row.get("tag"), row.get("safety_retention"):
            case str(model), str(place), bool(holds_on):
                company = place.partition("/")[0]
                places = found.setdefault(model, {}).setdefault(company, {})
                # The same model can do less at one company than at another.
                can = set(row.get("supported_parameters") or _NEEDED) >= _NEEDED
                places[place] = can and not holds_on and places.get(place, True)
    if not found:
        return None
    return {model: tuple(_to_ask(companies)) for model, companies in found.items()}


def _to_ask(companies: Mapping[str, Mapping[str, bool]]) -> Iterator[str]:
    """ "mistral" when all of its places will do, or else those that do: "mistral/eu"."""
    for company, places in companies.items():
        if all(places.values()):
            yield company
        else:
            yield from (place for place, will_do in places.items() if will_do)


async def _list(settings: Settings, path: str, **what: Any) -> list[dict[str, Any]]:
    try:
        payload = await _ask(settings, "GET", path, **what)
    except NotAccepted as exc:
        raise OutOfReach(str(exc)) from exc
    if not isinstance(rows := payload.get("data"), list):
        raise OutOfReach(f"No list in the answer from {path}")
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
