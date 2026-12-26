"""Settings read from environment variables (and a local .env file)."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from landswell import SITE


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["local", "test", "preview", "production"] = "local"

    # Postgres. On Supabase, use the transaction pooler URL (port 6543) for the app.
    # Example: postgresql+asyncpg://postgres.<ref>:<password>@<host>:6543/postgres
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/landswell"

    # Supabase project URL, e.g. https://abcd1234.supabase.co. Tokens are checked against
    # the project's public signing keys at <url>/auth/v1/.well-known/jwks.json.
    supabase_url: str = "http://localhost:54321"
    supabase_jwt_audience: str = "authenticated"
    # Only for projects that still sign tokens with the legacy shared secret (HS256).
    supabase_jwt_secret: str | None = None

    # Models that read CVs and put ads into English. Both have free plans that need no card.
    # Without either, CVs are read by rules only.
    groq_api_key: SecretStr | None = None
    groq_url: str = "https://api.groq.com/openai/v1"
    cloudflare_api_token: SecretStr | None = None
    cloudflare_account_id: str | None = None
    cloudflare_url: str = "https://api.cloudflare.com/client/v4"
    # Where people can bring an account of their own, for stronger models. There's no key for
    # everyone: each person connects theirs in the app.
    openrouter_url: str = "https://openrouter.ai/api/v1"
    # What the keys to people's own accounts are locked with, see `landswell.core.sealing`. Any
    # long random text will do. Without one, the key to Groq or Cloudflare takes its place.
    sealing_secret: SecretStr | None = None

    # The account our emails go out from. A free Gmail account with an app password will do.
    # Without a name and a password nobody gets an email, and the rest works as before.
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    # Who hears about it when something keeps failing.
    owner_email: str | None = None

    # Where to report errors. Vercel says which version of the code is running.
    sentry_dsn: str | None = None
    vercel_git_commit_sha: str | None = None

    # Whether people without an account can look around in a made-up person's search.
    has_demo: bool = True

    # How often one address and one person may ask for anything in a minute. A whole office can
    # share an address.
    requests_per_address: int = 600
    requests_per_person: int = 240

    # Browser origins that may call the API besides the site itself, comma separated. Outside
    # production, links in emails lead to the first one.
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    # Optional pattern for origins that change with each deploy, such as Vercel previews:
    # https://landswell-web-[a-z0-9-]+-anas-uddins-projects-424c2cce\.vercel\.app
    cors_allowed_origin_regex: str | None = None

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator(
        "groq_api_key",
        "cloudflare_api_token",
        "cloudflare_account_id",
        "sealing_secret",
        "smtp_username",
        "owner_email",
        "sentry_dsn",
        mode="before",
    )
    @classmethod
    def _blank_is_missing(cls, value: object) -> object:
        # Pasting a key often brings a space or a line break along.
        return (value.strip() or None) if isinstance(value, str) else value

    @field_validator("smtp_password", mode="before")
    @classmethod
    def _without_spaces(cls, value: object) -> object:
        # Google shows an app password as four groups of four letters.
        return ("".join(value.split()) or None) if isinstance(value, str) else value

    @field_validator("database_url")
    @classmethod
    def _use_asyncpg(cls, value: str) -> str:
        # Supabase hands out postgresql:// URLs. SQLAlchemy needs the driver named.
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+asyncpg://" + value.removeprefix(prefix)
        return value

    @property
    def shows_docs(self) -> bool:
        """The API's own documentation, for whoever works on it."""
        return self.environment != "production"

    @property
    def sealing_secrets(self) -> list[str]:
        """The first one locks. The others only open what was locked before there was a better
        one."""
        secrets = (self.sealing_secret, self.groq_api_key, self.cloudflare_api_token)
        return [secret.get_secret_value() for secret in secrets if secret]

    @property
    def openrouter_site(self) -> str:
        return self.openrouter_url.removesuffix("/api/v1")

    @property
    def can_email(self) -> bool:
        return bool(self.smtp_username and self.smtp_password)

    @property
    def web_url(self) -> str:
        if self.environment == "production":
            return SITE
        return self.cors_allowed_origins[0].rstrip("/")

    @property
    def origins(self) -> list[str]:
        return [SITE, *self.cors_allowed_origins]

    @property
    def supabase_issuer(self) -> str:
        return f"{self.supabase_url.rstrip('/')}/auth/v1"

    @property
    def supabase_jwks_url(self) -> str:
        return f"{self.supabase_issuer}/.well-known/jwks.json"

    @property
    def storage_url(self) -> str:
        return f"{self.supabase_url.rstrip('/')}/storage/v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
