"""What the free language models have done, and what's left in them."""

from fastapi import APIRouter

from careerpilot.api.schemas import ERROR_RESPONSES, ModelsOut, ModelUseOut
from careerpilot.core.auth import CurrentUserDep, not_in_the_demo
from careerpilot.core.db import SessionDep
from careerpilot.llm.providers import PROVIDER_NAMES
from careerpilot.llm.use import use_of_models

router = APIRouter(prefix="/models", tags=["models"], responses=ERROR_RESPONSES)


@router.get("", dependencies=[not_in_the_demo("The demo doesn't ask any models.")])
async def list_models(user: CurrentUserDep, session: SessionDep) -> ModelsOut:
    """How much each model did in the last 24 hours, for everyone together."""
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
