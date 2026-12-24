"""What people see of the language models: how much they did, and which one rests."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from careerpilot.db.models import ModelCall
from careerpilot.llm.providers import CLOUDFLARE_GEMMA, GROQ_GPT_OSS_120B, GROQ_QWEN, Model
from careerpilot.llm.router import ROUTES
from careerpilot.llm.use import MODELS
from tests.conftest import TokenFactory, auth
from tests.matching_helpers import add_person

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]


def test_every_model_we_ask_is_in_the_list() -> None:
    asked = {(model.provider, model.name) for route in ROUTES.values() for model in route}
    assert asked == {(model.provider, model.name) for model in MODELS}


async def test_what_they_did(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    now = datetime.now(UTC)
    back_at = now + timedelta(minutes=40)

    def call(model: Model, hours_ago: float, status: str = "ok", **more: Any) -> ModelCall:
        return ModelCall(
            purpose="run_agent", provider=model.provider, model=model.name, status=status,
            created_at=now - timedelta(hours=hours_ago), **more,
        )  # fmt: skip

    async with app.state.sessionmaker() as session:
        someone = uuid.uuid4()
        await add_person(session, someone)
        session.add_all(
            [
                call(GROQ_GPT_OSS_120B, 1, input_tokens=900, output_tokens=100, milliseconds=1200),
                call(GROQ_GPT_OSS_120B, 2, input_tokens=50, milliseconds=2000, user_id=someone),
                call(GROQ_GPT_OSS_120B, 3, "bad_answer", output_tokens=50, milliseconds=9000),
                # Too long ago, and one that never got to the model.
                call(GROQ_GPT_OSS_120B, 25, input_tokens=5000, milliseconds=100),
                call(GROQ_GPT_OSS_120B, 0.1, "rate_limited", milliseconds=80),
                call(GROQ_QWEN, 0.1, "rate_limited", milliseconds=80, retry_at=back_at),
            ]
        )
        await session.commit()

    response = await client.get("/models", headers=auth(make_token()))

    assert response.status_code == 200, response.text
    models = {(each.pop("name"), each.pop("provider")): each for each in response.json()["models"]}
    assert len(models) == len(MODELS)
    assert models["gpt-oss-120b", "Groq"] == {
        "questions": 3,
        "questions_a_day": 100,
        "tokens": 1100,
        "tokens_a_day": 200_000,
        "seconds": 2.0,
        "back_at": None,
    }
    qwen = models["qwen3.8-27b", "Groq"]
    assert (qwen["questions"], qwen["seconds"]) == (0, None)
    assert datetime.fromisoformat(qwen["back_at"]) == back_at
    gemma = models[CLOUDFLARE_GEMMA.short_name, "Cloudflare"]
    assert (gemma["questions"], gemma["questions_a_day"], gemma["tokens_a_day"]) == (0, None, None)
