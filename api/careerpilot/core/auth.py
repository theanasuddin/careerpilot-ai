"""Checks the Supabase access token on each request.

Supabase signs access tokens with the project's signing keys and publishes the public halves
as a JWKS document. We fetch that document, cache it, and verify every token locally, so a
request never waits on Supabase unless a key is new to us.

Visitors of the demo have no account. They bring a token of ours, which the database knows.
"""

import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Annotated, Any

import httpx
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from careerpilot.account import sign_ins
from careerpilot.core.config import Settings, get_settings
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.core.limits import Limiter, too_much
from careerpilot.demo.visitors import PREFIX, find_visitor, is_here, may_change

ASYMMETRIC_ALGORITHMS = {"ES256", "RS256", "EdDSA"}


class AuthError(Exception):
    """The token is missing, malformed, expired or not ours."""


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    email: str | None
    # Supabase Storage checks it again, so files are only reachable by their owner.
    access_token: str = field(default="", repr=False)
    in_demo: bool = False


JwksFetcher = Callable[[], Awaitable[dict[str, Any]]]


def http_jwks_fetcher(url: str, timeout: float = 5.0) -> JwksFetcher:
    async def fetch() -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(url)
            response.raise_for_status()
            return response.json()

    return fetch


class JwksCache:
    """Keeps the signing keys for a while and refetches when an unknown key ID shows up."""

    def __init__(
        self,
        fetch: JwksFetcher,
        ttl_seconds: float = 600,
        min_refetch_seconds: float = 30,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._ttl = ttl_seconds
        self._min_refetch = min_refetch_seconds
        self._clock = clock
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched_at: float | None = None  # Stays None until a fetch succeeds.

    async def _refresh(self) -> None:
        document = await self._fetch()
        keys: dict[str, jwt.PyJWK] = {}
        for entry in document.get("keys", []):
            kid = entry.get("kid")
            if not kid:
                continue
            try:
                keys[kid] = jwt.PyJWK(entry)
            except jwt.PyJWKError:
                continue  # A key type we can't use. Skip it rather than fail every request.
        self._keys = keys
        self._fetched_at = self._clock()

    def _should_refresh(self, kid: str) -> bool:
        # The monotonic clock can start near zero on a machine that has just booted, so
        # "never fetched" has to be its own case rather than a very old timestamp.
        if self._fetched_at is None:
            return True
        age = self._clock() - self._fetched_at
        if age > self._ttl:
            return True
        return kid not in self._keys and age > self._min_refetch

    async def get(self, kid: str) -> jwt.PyJWK:
        if self._should_refresh(kid):
            try:
                await self._refresh()
            except httpx.HTTPError as exc:
                if kid not in self._keys:
                    raise AuthError("Could not load signing keys") from exc
        key = self._keys.get(kid)
        if key is None:
            raise AuthError("Unknown signing key")
        return key


class TokenVerifier:
    def __init__(self, settings: Settings, jwks: JwksCache) -> None:
        self._settings = settings
        self._jwks = jwks

    async def verify(self, token: str) -> CurrentUser:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise AuthError("Malformed token") from exc

        algorithm = header.get("alg")
        key: Any
        if algorithm in ASYMMETRIC_ALGORITHMS:
            kid = header.get("kid")
            if not kid:
                raise AuthError("Token has no key ID")
            key = (await self._jwks.get(kid)).key
        elif algorithm == "HS256" and self._settings.supabase_jwt_secret:
            key = self._settings.supabase_jwt_secret
        else:
            raise AuthError("Unsupported signing algorithm")

        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=[algorithm],
                audience=self._settings.supabase_jwt_audience,
                issuer=self._settings.supabase_issuer,
                leeway=30,
                options={"require": ["exp", "sub", "aud", "iss"]},
            )
        except jwt.PyJWTError as exc:
            raise AuthError(str(exc)) from exc

        if claims.get("role") != "authenticated":
            raise AuthError("Token is not for a signed-in user")
        try:
            user_id = uuid.UUID(str(claims["sub"]))
        except ValueError as exc:
            raise AuthError("Token subject is not a user ID") from exc

        email = claims.get("email")
        return CurrentUser(
            id=user_id, email=email if isinstance(email, str) else None, access_token=token
        )


@lru_cache
def get_token_verifier() -> TokenVerifier:
    settings = get_settings()
    return TokenVerifier(settings, JwksCache(http_jwks_fetcher(settings.supabase_jwks_url)))


_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
    session: SessionDep,
) -> CurrentUser:
    token = credentials.credentials if credentials else ""
    if not token:
        raise ApiError(401, "not_signed_in", "Sign in to continue.")
    if token.startswith(PREFIX):
        visitor = await find_visitor(session, token)
        if visitor is None:
            raise demo_over()
        user = CurrentUser(visitor, email=None, in_demo=True)
    else:
        try:
            user = await verifier.verify(token)
        except AuthError as exc:
            raise ApiError(
                401, "session_expired", "Your session has ended. Sign in again."
            ) from exc
    request.state.user = user
    per_person: Limiter = request.app.state.per_person
    if wait := per_person.wait_for(str(user.id)):
        raise too_much(wait)
    if user.in_demo and _changes_something(request) and not await may_change(session, user.id):
        raise ApiError(
            403,
            "demo",
            "That's as much as one copy of the demo takes. Leave it, and open a new one.",
        )
    return user


def _changes_something(request: Request) -> bool:
    # Leaving the demo always works.
    return request.method not in ("GET", "HEAD") and request.url.path != "/demo"


def demo_over() -> ApiError:
    return ApiError(401, "demo_over", "Your copy of the demo is gone. Open the demo again.")


async def left_meanwhile(request: Request) -> ApiError | None:
    """Whoever leaves the demo or deletes their account takes every row of theirs along, and
    another request of the same page may have been in the middle of reading them."""
    user: CurrentUser | None = getattr(request.state, "user", None)
    if user is None:
        return None
    async with request.app.state.sessionmaker() as session:
        if user.in_demo:
            return None if await is_here(session, user.id) else demo_over()
        return None if await sign_ins.is_known(session, user.id) else sign_ins.deleted()


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def not_in_the_demo(why: str) -> Any:
    """For a route that needs a model, a file or an address. `why` tells the visitor what to
    do instead."""

    async def check(user: CurrentUserDep) -> None:
        if user.in_demo:
            raise ApiError(403, "demo", why)

    return Depends(check)
