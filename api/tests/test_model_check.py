"""POST /internal/check-models: every model gets a question about a made-up person."""

import json
from typing import Any

import httpx
import pytest
import respx

from careerpilot.core.config import Settings
from careerpilot.documents.check import SAMPLE, check_models
from careerpilot.llm.router import EMBEDDERS, ROUTES
from tests.cv_helpers import CLOUDFLARE, GROQ, entry, model_reply
from tests.matching_helpers import EMBEDDINGS, vectors_reply

RIGHT: dict[str, Any] = {
    "full_name": "Aino Esimerkki",
    "headline": "Data Engineer",
    "city": "Tampere",
    "country": "Finland",
    "summary": "5",
    "experience": [
        entry(
            "Data Engineer",
            "Example Oy",
            location="Tampere",
            start="2022-03",
            ongoing=True,
            lines="7-9",
            points=["8", "9"],
        ),
        entry(
            "Junior Developer",
            "Sample Ltd",
            location="Helsinki",
            start="2019-06",
            end="2022-02",
            lines="10-11",
            points=["11"],
        ),
    ],
    "education": [
        entry("MSc Computer Science", "University of Oulu", start="2014", end="2019", lines="13")
    ],
    "projects": [],
    "certificates": [],
    "publications": [],
    "volunteering": [],
    "skills": ["Python", "SQL", "Apache Spark", "Airflow", "Docker"],
    "languages": [
        {"code": "fi", "level": "native"},
        {"code": "en", "level": "c1"},
        {"code": "sv", "level": "a2"},
    ],
}


@respx.mock
async def test_each_model_is_asked_once_and_graded(settings: Settings) -> None:
    groq = respx.post(GROQ).mock(return_value=model_reply(RIGHT))
    wrong = RIGHT | {"full_name": "Aino", "experience": RIGHT["experience"][:1]}
    cloudflare = respx.post(CLOUDFLARE).mock(return_value=model_reply(wrong))
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)

    checks = {check.model: check for check in await check_models(settings)}

    chat = {model.label for models in ROUTES.values() for model in models}
    assert set(checks) == chat | {model.label for model in EMBEDDERS}
    vectors = checks["embeddinggemma-2 on Cloudflare"]
    assert (vectors.status, vectors.mistakes, vectors.used_for) == ("ok", [], ["scores"])
    assert (groq.call_count, cloudflare.call_count) == (3, 2)
    best = checks["gpt-oss-120b on Groq"]
    assert (best.status, best.mistakes) == ("ok", [])
    assert best.used_for == ["read_cv", "explain_match"]
    assert best.input_tokens > 0
    gemma = checks["gemma-4-26b-a4b-it on Cloudflare"]
    assert gemma.mistakes == ["name", "jobs", "job dates", "bullets"]
    sent = json.loads(groq.calls.last.request.content)["messages"][1]["content"]
    assert sent.startswith(f"1| {SAMPLE[0]}")
    assert "aino@example.com" not in sent


@respx.mock
async def test_failures_say_why(settings: Settings) -> None:
    respx.post(GROQ).respond(404, json={"error": {"code": "model_not_found", "message": "Gone."}})
    respx.post(CLOUDFLARE).mock(return_value=model_reply("I can't do that."))
    same = {"result": {"data": [[1, 0]] * 4}}
    embeddings = respx.post(url__startswith=EMBEDDINGS)
    embeddings.side_effect = [httpx.Response(200, json=same), httpx.Response(403, json={})] * 2

    checks = {check.model: check for check in await check_models(settings)}

    gone = checks["gpt-oss-20b on Groq"]
    assert (gone.status, gone.error) == ("refused", "404: model_not_found Gone.")
    assert checks["gpt-oss-120b on Cloudflare"].status == "bad_answer"
    # One can't tell a cook from a data engineer, and the other one doesn't take our key.
    vectors = [checks[model.label] for model in EMBEDDERS]
    assert sorted(check.status for check in vectors) == ["ok", "refused"]
    assert ["closest job"] in [check.mistakes for check in vectors]
    without_keys = settings.model_copy(update={"groq_api_key": None})
    checks = {check.model: check for check in await check_models(without_keys)}
    assert checks["gpt-oss-20b on Groq"].status == "not set up"


@pytest.mark.db
async def test_the_check_needs_the_secret(client: httpx.AsyncClient, db: None) -> None:
    refused = await client.post("/internal/check-models", headers={"X-Tick-Secret": "nope"})

    assert refused.status_code == 403
