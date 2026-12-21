import time
import uuid

import httpx
import pytest

from careerpilot.core.auth import AuthError, JwksCache, TokenVerifier
from careerpilot.core.config import Settings
from tests.conftest import SigningKey, TokenFactory, auth, static_jwks


async def test_valid_token_gives_the_user(
    verifier: TokenVerifier, make_token: TokenFactory
) -> None:
    user_id = uuid.uuid4()

    user = await verifier.verify(make_token(user_id=user_id, email="anas@example.com"))

    assert user.id == user_id
    assert user.email == "anas@example.com"


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": int(time.time()) - 3600},
        {"aud": "someone-else"},
        {"iss": "https://other-project.supabase.co/auth/v1"},
        {"role": "anon"},
        {"sub": "not-a-uuid"},
    ],
    ids=["expired", "wrong-audience", "wrong-issuer", "anon-role", "bad-subject"],
)
async def test_bad_tokens_are_rejected(
    verifier: TokenVerifier, make_token: TokenFactory, overrides: dict[str, object]
) -> None:
    with pytest.raises(AuthError):
        await verifier.verify(make_token(**overrides))


async def test_token_signed_by_another_key_is_rejected(
    verifier: TokenVerifier, make_token: TokenFactory
) -> None:
    stranger = SigningKey("test-key-1")  # Same key ID, different key.

    with pytest.raises(AuthError):
        await verifier.verify(make_token(key=stranger))


async def test_new_signing_key_is_fetched_once_it_appears(
    settings: Settings, make_token: TokenFactory, signing_key: SigningKey
) -> None:
    rotated = SigningKey("test-key-2")
    calls = 0

    async def fetch() -> dict[str, object]:
        nonlocal calls
        calls += 1
        keys = (
            [signing_key.public_jwk] if calls == 1 else [signing_key.public_jwk, rotated.public_jwk]
        )
        return {"keys": keys}

    verifier = TokenVerifier(settings, JwksCache(fetch, min_refetch_seconds=0))
    await verifier.verify(make_token())

    user = await verifier.verify(make_token(key=rotated))

    assert calls == 2
    assert user.email == "anas@example.com"


class FakeClock:
    """Stands in for time.monotonic. Starts near zero, like a machine that has just booted."""

    def __init__(self, now: float = 1.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


async def test_first_request_after_boot_fetches_the_keys(
    settings: Settings, make_token: TokenFactory, signing_key: SigningKey
) -> None:
    jwks = JwksCache(static_jwks(signing_key), min_refetch_seconds=60, clock=FakeClock())
    verifier = TokenVerifier(settings, jwks)

    user = await verifier.verify(make_token())

    assert user.email == "anas@example.com"


async def test_unknown_key_doesnt_refetch_on_every_request(
    settings: Settings, make_token: TokenFactory
) -> None:
    calls = 0
    inner = static_jwks(SigningKey("other"))

    async def fetch() -> dict[str, object]:
        nonlocal calls
        calls += 1
        return await inner()

    clock = FakeClock()
    verifier = TokenVerifier(settings, JwksCache(fetch, min_refetch_seconds=60, clock=clock))
    for _ in range(3):
        with pytest.raises(AuthError):
            await verifier.verify(make_token())
    assert calls == 1

    clock.now += 61
    with pytest.raises(AuthError):
        await verifier.verify(make_token())
    assert calls == 2


async def test_request_without_token_is_told_to_sign_in(client: httpx.AsyncClient) -> None:
    response = await client.get("/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_signed_in"


async def test_request_with_garbage_token_is_told_to_sign_in_again(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/me", headers=auth("not-a-token"))

    assert response.status_code == 401
    assert response.json()["error"] == {
        "code": "session_expired",
        "message": "Your session has ended. Sign in again.",
    }
