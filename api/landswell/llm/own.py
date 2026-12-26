"""What people chose for themselves: a model for a kind of work, and an account to pay for it.

Everyone here shares a few free models, and the router picks one for each question. Someone who
would rather have another says so for letters, for their CV, for interviews or for the agent.
Theirs is then asked first, and the usual ones wait behind it for when it has no answer.
"""

import hashlib
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, SecretStr, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.core.sealing import CannotOpen, seal, unseal
from landswell.db import repositories
from landswell.db.models import ModelAccount, ModelCall, Preferences
from landswell.llm.catalog import KINDS, Kind, Listed
from landswell.llm.openrouter import KEEP_NOTHING
from landswell.llm.providers import Model
from landswell.llm.router import ROUTES, Purpose, Routes
from landswell.tasks.queue import enqueue

# The question that each kind of work begins with, which says who usually does it.
_FIRST: dict[Kind, Purpose] = {
    "writing": "write_text",
    "cv": "suggest_cv",
    "interview": "coach_answer",
    "agent": "run_agent",
}
# Even a little thought can take a thousand tokens, and none of them may be missing in the answer.
ROOM_TO_THINK = 4_000
LATELY = timedelta(hours=24)
KEEP_UP = "keep_up_models"


class NoSuchModel(Exception):
    """It isn't among those they can choose."""


class NotConnected(Exception):
    """That one takes an account of their own."""


class Chosen(BaseModel):
    """A model that someone picked, with what it takes to ask it."""

    # "anthropic/claude-sonnet-5.6", or the short name of a shared one: "qwen3.8-27b".
    name: str
    title: str
    # Whether it goes through their own account.
    own: bool = False
    # See `landswell.llm.catalog.Listed`.
    effort: str | None = None
    warm: bool = True
    only: tuple[str, ...] = ()
    # Nobody offers it any more without keeping what it reads, so it isn't asked.
    gone: bool = False

    @classmethod
    def from_list(cls, listed: Listed) -> "Chosen":
        return cls(
            name=listed.name, title=listed.title, own=True, effort=listed.effort,
            warm=listed.warm, only=listed.only,
        )  # fmt: skip

    def as_of(self, models: Mapping[str, Listed]) -> "Chosen":
        """The same model as it's in the list now."""
        if not self.own:
            return self
        if self.name not in models:
            return self.model_copy(update={"gone": True})
        now = self.from_list(models[self.name])
        # What they said last is better than nothing.
        return now if now.only else now.model_copy(update={"only": self.only})

    def as_model(self, key: SecretStr) -> Model:
        whom: dict[str, Any] = {**KEEP_NOTHING, **({"only": list(self.only)} if self.only else {})}
        options: dict[str, Any] = {"provider": whom}
        if self.effort:
            options["reasoning"] = (
                {"enabled": False} if self.effort == "none" else {"effort": self.effort}
            )
        return Model(
            "openrouter",
            self.name,
            options=options,
            title=self.title,
            thinks=ROOM_TO_THINK if self.effort not in (None, "none") else 0,
            warm=self.warm,
            key=key,
        )


def usual(kind: Kind) -> list[Model]:
    """The shared models for a kind of work, each once, in the order they're asked."""
    once: dict[str, Model] = {}
    for model in ROUTES[_FIRST[kind]]:
        once.setdefault(model.short_name, model)
    return list(once.values())


async def read_chosen(session: AsyncSession, user_id: uuid.UUID) -> dict[Kind, Chosen]:
    """What they picked. A kind of work that isn't in it is left to us."""
    kept = await session.scalar(select(Preferences.models).where(Preferences.user_id == user_id))
    found: dict[Kind, Chosen] = {}
    for kind in KINDS:
        try:
            if kept and kind in kept:
                found[kind] = Chosen.model_validate(kept[kind])
        except ValidationError:
            continue
    return found


async def choose(
    session: AsyncSession, user_id: uuid.UUID, kind: Kind, chosen: Chosen | None
) -> None:
    """None leaves it to us again. Commits. Raises NoSuchModel or NotConnected."""
    if chosen and not chosen.own and chosen.name not in [each.short_name for each in usual(kind)]:
        raise NoSuchModel
    if chosen and chosen.own and await account_of(session, user_id) is None:
        raise NotConnected
    now = await _to_change(session, user_id)
    now.pop(kind, None)
    if chosen:
        now[kind] = chosen
    await _keep(session, user_id, now)


async def _to_change(session: AsyncSession, user_id: uuid.UUID) -> dict[Kind, Chosen]:
    """Two changes at the same moment would each forget the other, so the second one waits."""
    await session.execute(
        select(Preferences.user_id).where(Preferences.user_id == user_id).with_for_update()
    )
    return await read_chosen(session, user_id)


async def _keep(session: AsyncSession, user_id: uuid.UUID, chosen: dict[Kind, Chosen]) -> None:
    values = {kind: each.model_dump(exclude_defaults=True) for kind, each in chosen.items()}
    whose = Preferences.user_id == user_id
    await repositories.save_quietly(session, whose, {"models": values})


# Companies come and go at OpenRouter, and one that kept nothing may begin to


async def queue_keeping_up(session: AsyncSession, now: datetime | None = None) -> bool:
    """A look at the list once a day, while anyone has an account connected."""
    if await session.scalar(select(ModelAccount.user_id).limit(1)) is None:
        return False
    key = f"{KEEP_UP}:{now or datetime.now(UTC):%Y-%m-%d}"
    return await enqueue(session, KEEP_UP, {}, idempotency_key=key)


async def keep_up(session: AsyncSession, models: Sequence[Listed]) -> int:
    """Everyone's own models as they're in the list now. Commits, and returns for how many people
    something has changed."""
    by_name = {each.name: each for each in models}
    changed = 0
    for user_id in list(await session.scalars(select(ModelAccount.user_id))):
        before = await _to_change(session, user_id)
        now: dict[Kind, Chosen] = {kind: each.as_of(by_name) for kind, each in before.items()}
        if now != before:
            changed += 1
            await _keep(session, user_id, now)
        else:
            await session.commit()
    return changed


# The account


async def account_of(session: AsyncSession, user_id: uuid.UUID) -> ModelAccount | None:
    return await session.scalar(select(ModelAccount).where(ModelAccount.user_id == user_id))


def key_of(settings: Settings, account: ModelAccount) -> SecretStr | None:
    """None when it was locked with a secret that the server no longer has."""
    try:
        return SecretStr(unseal(settings, account.sealed_key, account.user_id))
    except CannotOpen:
        return None


async def connect(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID, key: SecretStr
) -> None:
    """Keeps the key, in place of an earlier one. Commits."""
    secret = key.get_secret_value()
    values = {
        "sealed_key": seal(settings, secret, user_id),
        "key_name": hashlib.sha256(secret.encode()).hexdigest(),
        "connected_at": datetime.now(UTC),
    }
    await session.execute(
        insert(ModelAccount)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=[ModelAccount.user_id], set_=values)
    )
    await session.commit()


async def disconnect(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Forgets the key, and leaves to us what went through it. Commits."""
    await session.execute(delete(ModelAccount).where(ModelAccount.user_id == user_id))
    chosen = await read_chosen(session, user_id)
    await _keep(session, user_id, {kind: each for kind, each in chosen.items() if not each.own})


async def last_call(session: AsyncSession, user_id: uuid.UUID) -> ModelCall | None:
    """The last question to one of their own models, within a day. It says whether the account
    works."""
    return await session.scalar(
        select(ModelCall)
        .where(
            ModelCall.user_id == user_id,
            ModelCall.provider == "openrouter",
            ModelCall.created_at > datetime.now(UTC) - LATELY,
        )
        .order_by(ModelCall.id.desc())
        .limit(1)
    )


# Asking


async def routes_for(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID | None, kind: Kind
) -> Routes:
    """Whom to ask when it's for this person: what they picked first, and then as usual."""
    chosen = (await read_chosen(session, user_id)).get(kind) if user_id else None
    if chosen is None or chosen.gone or user_id is None:
        return ROUTES
    if not chosen.own:
        name = chosen.name
        return {
            purpose: tuple(sorted(models, key=lambda each: each.short_name != name))
            for purpose, models in ROUTES.items()
        }
    account = await account_of(session, user_id)
    key = key_of(settings, account) if account else None
    if key is None:
        return ROUTES
    own = chosen.as_model(key)
    return {purpose: (own, *models) for purpose, models in ROUTES.items()}
