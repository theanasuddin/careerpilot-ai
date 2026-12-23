"""Shared fixtures.

Tests that touch the database need TEST_DATABASE_URL, for example
postgresql+asyncpg://postgres:postgres@localhost:5432/careerpilot_test. Without it they skip.
"""

import os
import time
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI
from jwt.algorithms import ECAlgorithm
from pydantic import SecretStr
from sqlalchemy import text

TEST_SUPABASE_URL = "https://test-project.supabase.co"
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

os.environ.setdefault("ENVIRONMENT", "test")
os.environ["SUPABASE_URL"] = TEST_SUPABASE_URL
if TEST_DATABASE_URL:
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from careerpilot.core.auth import JwksCache, TokenVerifier, get_token_verifier  # noqa: E402
from careerpilot.core.config import Settings  # noqa: E402
from careerpilot.main import create_app  # noqa: E402

API_DIR = Path(__file__).resolve().parents[1]


class SigningKey:
    def __init__(self, kid: str) -> None:
        self.kid = kid
        self.private_key = ec.generate_private_key(ec.SECP256R1())
        public_jwk = ECAlgorithm.to_jwk(self.private_key.public_key(), as_dict=True)
        self.public_jwk = {**public_jwk, "kid": kid, "alg": "ES256", "use": "sig"}


@pytest.fixture(scope="session")
def signing_key() -> SigningKey:
    return SigningKey("test-key-1")


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(
        environment="test",
        supabase_url=TEST_SUPABASE_URL,
        database_url=TEST_DATABASE_URL or Settings().database_url,
        groq_api_key=SecretStr("test-groq-key"),
        cloudflare_api_token=SecretStr("test-cloudflare-token"),
        cloudflare_account_id="test-account",
        # It would add its own ads to every test with a scheduler in it.
        has_demo=False,
        # All tests come from one address.
        requests_per_address=1_000_000,
        requests_per_person=1_000_000,
    )


TokenFactory = Callable[..., str]


@pytest.fixture(scope="session")
def make_token(signing_key: SigningKey, settings: Settings) -> TokenFactory:
    def factory(
        user_id: uuid.UUID | None = None,
        email: str | None = "anas@example.com",
        key: SigningKey | None = None,
        **overrides: Any,
    ) -> str:
        key = key or signing_key
        now = int(time.time())
        claims: dict[str, Any] = {
            "sub": str(user_id or uuid.uuid4()),
            "email": email,
            "role": "authenticated",
            "aud": "authenticated",
            "iss": settings.supabase_issuer,
            "iat": now,
            "exp": now + 3600,
        }
        claims.update(overrides)
        return jwt.encode(claims, key.private_key, algorithm="ES256", headers={"kid": key.kid})

    return factory


def static_jwks(*keys: SigningKey) -> Callable[[], Any]:
    async def fetch() -> dict[str, Any]:
        return {"keys": [key.public_jwk for key in keys]}

    return fetch


@pytest.fixture(scope="session")
def verifier(settings: Settings, signing_key: SigningKey) -> TokenVerifier:
    return TokenVerifier(settings, JwksCache(static_jwks(signing_key)))


@pytest.fixture(scope="session")
def app(settings: Settings, verifier: TokenVerifier) -> FastAPI:
    application = create_app(settings)
    application.dependency_overrides[get_token_verifier] = lambda: verifier
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture(scope="session")
def migrated_database() -> Iterator[str]:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    from alembic import command
    from alembic.config import Config

    config = Config(str(API_DIR / "alembic.ini"))
    config.attributes["database_url"] = TEST_DATABASE_URL
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    yield TEST_DATABASE_URL


@pytest.fixture
async def db(migrated_database: str, app: FastAPI) -> AsyncIterator[None]:
    async with app.state.engine.begin() as connection:
        await connection.execute(
            text(
                "truncate app.preferences, app.profiles, app.job_postings, app.jobs, "
                "app.model_calls, app.daily_usage, app.demo_runs, "
                "app.companies, app.tasks cascade"
            )
        )
        await connection.execute(
            text("delete from app.internal_settings where key not in ('tick_secret', 'tick_url')")
        )
    yield


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
