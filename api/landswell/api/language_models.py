"""The language models: what the shared ones have done, which one someone wants for what, and an
account of their own to pay for a stronger one."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from landswell.api.problems import NONE, NOT_NOW, Responses, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    ConnectIn,
    CreditOut,
    ErrorOut,
    ModelAccountOut,
    ModelChoicesOut,
    ModelPickIn,
    ModelsOut,
    ModelUseOut,
    OfferedModelOut,
    OfferOut,
    PickedModelOut,
    SharedModelOut,
    WorkOut,
)
from landswell.core.auth import CurrentUser, CurrentUserDep, not_in_the_demo
from landswell.core.config import Settings
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.core.sealing import can_seal
from landswell.db import repositories
from landswell.db.models import ModelAccount
from landswell.llm import openrouter, own
from landswell.llm.catalog import (
    KINDS,
    Catalog,
    Kind,
    best_for_its_price,
    best_free,
    strongest,
)
from landswell.llm.own import Chosen
from landswell.llm.providers import PROVIDER_NAMES
from landswell.llm.trouble import in_words, trouble_with
from landswell.llm.use import use_of_models

router = APIRouter(
    prefix="/models",
    tags=["models"],
    responses=ERROR_RESPONSES,
    dependencies=[not_in_the_demo("The demo doesn't ask any models.")],
)
_DOWN: Responses = {503: {"model": ErrorOut, "description": "OpenRouter doesn't answer"}}


@router.get("")
async def list_models(user: CurrentUserDep, session: SessionDep) -> ModelsOut:
    """How much each shared model did in the last 24 hours, for everyone together."""
    return ModelsOut(
        models=[
            ModelUseOut(
                name=use.model.short_name,
                provider=PROVIDER_NAMES[use.model.provider],
                questions=use.questions,
                questions_a_day=use.model.questions_a_day,
                tokens=use.tokens,
                tokens_a_day=use.model.tokens_a_day,
                seconds=use.seconds,
                back_at=use.back_at,
            )
            for use in await use_of_models(session)
        ]
    )


# Which one for what


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _catalog(request: Request) -> Catalog:
    return request.app.state.catalog


SettingsDep = Annotated[Settings, Depends(_settings)]
CatalogDep = Annotated[Catalog, Depends(_catalog)]


async def _now(session: SessionDep, settings: Settings, user: CurrentUser) -> ModelChoicesOut:
    chosen = await own.read_chosen(session, user.id)
    account = await own.account_of(session, user.id)
    return ModelChoicesOut(
        work=[
            WorkOut(
                kind=kind,
                picked=_picked(chosen.get(kind)),
                usual=[
                    SharedModelOut(name=model.short_name, title=model.title)
                    for model in own.usual(kind)
                ],
            )
            for kind in KINDS
        ],
        account=await _account(session, settings, account, chosen) if account else None,
        connect_at=f"{settings.openrouter_site}/auth" if can_seal(settings) else None,
    )


def _picked(chosen: Chosen | None) -> PickedModelOut | None:
    if chosen is None:
        return None
    return PickedModelOut(name=chosen.name, title=chosen.title, own=chosen.own)


async def _account(
    session: SessionDep, settings: Settings, account: ModelAccount, chosen: dict[Kind, Chosen]
) -> ModelAccountOut:
    out = ModelAccountOut(
        connected_at=account.connected_at,
        page=f"{settings.openrouter_site}/keys/{account.key_name}",
        trouble=None,
        said=None,
    )
    last = await own.last_call(session, account.user_id)
    if own.key_of(settings, account) is None:
        out.trouble = "disconnected"
        out.said = "We've lost the key to your account. Connect it again."
    elif gone := next((each for each in chosen.values() if each.gone), None):
        out.trouble = "nobody"
        out.said = in_words(gone.title, out.trouble)
    elif last and last.status != "ok" and last.created_at > account.connected_at:
        titles = {each.name: each.title for each in chosen.values()}
        out.trouble = trouble_with(last.status, last.error)
        out.said = in_words(titles.get(last.model, "Your model"), out.trouble)
    return out


@router.get("/choices")
async def read_choices(
    user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> ModelChoicesOut:
    return await _now(session, settings, user)


@router.put("/choices/{kind}", responses={**NONE, **NOT_NOW, **_DOWN})
async def pick_model(
    kind: Kind,
    body: ModelPickIn,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
    catalog: CatalogDep,
) -> ModelChoicesOut:
    """It's asked first from now on. The shared ones still answer when it can't."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    with in_plain_words():
        await own.choose(session, user.id, kind, await _found(kind, body, catalog))
    return await _now(session, settings, user)


async def _found(kind: Kind, wanted: ModelPickIn, catalog: Catalog) -> Chosen | None:
    if wanted.name is None:
        return None
    if wanted.own:
        listed = await catalog.find(wanted.name)
        if listed is None:
            raise own.NoSuchModel
        return Chosen.from_list(listed)
    for model in own.usual(kind):
        if model.short_name == wanted.name:
            return Chosen(name=model.short_name, title=model.title)
    raise own.NoSuchModel


@router.get("/offered", responses=_DOWN)
async def list_offered(user: CurrentUserDep, catalog: CatalogDep) -> OfferOut:
    """What an own account can be used for: models that somebody runs without keeping what they
    read."""
    with in_plain_words():
        models = await catalog.models()
    first, cheap, free = strongest(models), best_for_its_price(models), best_free(models)
    return OfferOut(
        models=[
            OfferedModelOut(
                name=each.name,
                title=each.title,
                maker=each.maker,
                strength=each.strength,
                free=each.free,
                to_read=each.to_read,
                to_write=each.to_write,
                costs={kind: round(each.costs(kind), 5) for kind in KINDS},
            )
            for each in models
        ],
        strongest=first.name if first else None,
        best_for_its_price=cheap.name if cheap else None,
        best_free=free.name if free else None,
        strict=all(each.only for each in models),
    )


# Their account


@router.post("/account", responses={**NOT_NOW, **_DOWN})
async def connect_account(
    body: ConnectIn, user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> ModelChoicesOut:
    """Trade what OpenRouter sent back with them for a key of ours to their account."""
    if not can_seal(settings):
        raise ApiError(503, "not_set_up", "This server can't keep a key safe yet.")
    await repositories.get_or_create_profile(session, user.id, user.email)
    await session.commit()
    with in_plain_words():
        key = await openrouter.key_for_code(settings, body.code, body.verifier)
    await own.connect(session, settings, user.id, key)
    return await _now(session, settings, user)


@router.get("/account", responses={**NONE, **NOT_NOW, **_DOWN})
async def read_account(
    user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> CreditOut:
    """What it was used for, as OpenRouter says."""
    account = await own.account_of(session, user.id)
    key = own.key_of(settings, account) if account else None
    if key is None:
        raise ApiError(404, "not_found", "There's no account connected.")
    await session.commit()
    with in_plain_words():
        return CreditOut.model_validate(await openrouter.read_credit(settings, key))


@router.delete("/account")
async def disconnect_account(
    user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> ModelChoicesOut:
    """Forget the key. It stays in their account at OpenRouter until they delete it there."""
    await own.disconnect(session, user.id)
    return await _now(session, settings, user)
