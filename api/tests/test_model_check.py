"""POST /internal/check-models: every model gets a question about a made-up person."""

import json
from typing import Any

import httpx
import pytest
import respx

from landswell.core.config import Settings
from landswell.llm.check import SAMPLE, SAMPLE_AD, ModelCheck, check_models
from landswell.llm.router import EMBEDDERS, ROUTES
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


def reason(**fields: Any) -> dict[str, Any]:
    return {
        "ad": [3],
        "they": "They want strong Python and SQL.",
        "profile": [4],
        "you": "You built pipelines in Python that load 40 sources every night.",
    } | fields


FITS = [
    reason(),
    reason(they="They replace Excel reports.", ad=[10], profile=[5], you="You moved to Power BI."),
]
# The ad's words in a sentence about the person.
BORROWED = reason(you="You run Python pipelines in production.")


SHORT_LETTER = "\n\n".join(["I built pipelines in Python that load forty sources. " * 5] * 2)


def answers(cv: dict[str, Any], explained: list[dict[str, Any]], seen: str = "") -> Any:
    """A model that reads the CV one way, explains matches another, copies pictures and writes
    a letter."""

    def reply(request: httpx.Request) -> httpx.Response:
        told, question = (each["content"] for each in json.loads(request.content)["messages"])
        if isinstance(question, list):
            return model_reply(seen or "\n".join(SAMPLE_AD))
        if told.startswith("You write cover letters"):
            return model_reply(SHORT_LETTER)
        words = {"fits": explained, "gaps": [], "lead_with": []}
        return model_reply(words if question.startswith("AD") else cv)

    return reply


async def checks_of(settings: Settings) -> dict[tuple[str, str], ModelCheck]:
    return {(check.model, check.used_for[0]): check for check in await check_models(settings)}


@respx.mock
async def test_each_model_is_asked_and_graded(settings: Settings) -> None:
    groq = respx.post(GROQ).mock(side_effect=answers(RIGHT, [*FITS, BORROWED]))
    wrong = RIGHT | {"full_name": "Aino", "experience": RIGHT["experience"][:1]}
    blurred = "\n".join(SAMPLE_AD).replace("1,200", "1,280").replace("Go or ", "")
    cloudflare = respx.post(CLOUDFLARE).mock(side_effect=answers(wrong, [], blurred))
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)

    checks = await checks_of(settings)

    chat = {model.label for models in ROUTES.values() for model in models}
    assert {model for model, _ in checks} == chat | EMBEDDER_NAMES
    # One CV for each model that reads CVs or ads, two matches for those that explain them, an ad
    # in pictures for the two that can see, and a letter for the one that only writes.
    assert (groq.call_count, cloudflare.call_count) == (2 + 2 * 2 + 1, 2 + 2 + 1 + 1)
    writer = checks["qwen3.8-27b on Cloudflare", "write_text"]
    assert (writer.status, writer.mistakes, len(writer.said)) == ("ok", [], 2)
    vectors = checks["bge-m3 on Cloudflare", "scores"]
    assert (vectors.status, vectors.mistakes) == ("ok", [])
    best = checks["gpt-oss-120b on Groq", "read_cv"]
    assert (best.status, best.mistakes) == ("ok", [])
    assert best.input_tokens > 0
    gemma = checks["gemma-4-26b-a4b-it on Cloudflare", "english_ad"]
    assert gemma.mistakes == ["name", "jobs", "job dates", "bullets"]
    assert checks["qwen3.8-27b on Groq", "read_picture"].mistakes == []
    assert checks["gemma-4-26b-a4b-it on Cloudflare", "read_picture"].mistakes == [
        "200", "go", "or",
    ]  # fmt: skip
    sent = [json.loads(call.request.content)["messages"][1]["content"] for call in groq.calls]
    [shown] = [question for question in sent if isinstance(question, list)]
    assert [part["type"] for part in shown] == ["image_url", "image_url", "text"]
    assert shown[0]["image_url"]["url"].startswith("data:image/png;base64,iVBOR")
    sent = [question for question in sent if isinstance(question, str)]
    cvs = [question for question in sent if not question.startswith("AD")]
    assert cvs[0].startswith(f"1| {SAMPLE[0]}")
    assert not any("aino@example.com" in question for question in sent)


@respx.mock
async def test_words_that_do_not_hold_up_are_counted(settings: Settings) -> None:
    respx.post(GROQ).mock(side_effect=answers(RIGHT, [*FITS, BORROWED]))
    respx.post(CLOUDFLARE).mock(side_effect=answers(RIGHT, []))
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)

    checks = await checks_of(settings)

    found = checks["gpt-oss-120b on Groq", "explain_match"]
    # The first match is the data engineer's, so both reasons hold up there and none do in the
    # second one.
    assert found.status == "ok"
    assert found.mistakes[0] == "fit, not on the profile: production"
    assert found.mistakes[-1] == "too few reasons"
    assert found.said[0] == (
        "fit: They want strong Python and SQL. "
        "You built pipelines in Python that load 40 sources every night."
    )
    assert any(line.startswith("dropped fit: They want") for line in found.said)
    silent = checks["gpt-oss-120b on Cloudflare", "explain_match"]
    assert (silent.said, silent.mistakes) == ([], ["too few reasons"] * 2)


@respx.mock
async def test_failures_say_why(settings: Settings) -> None:
    respx.post(GROQ).respond(404, json={"error": {"code": "model_not_found", "message": "Gone."}})
    respx.post(CLOUDFLARE).mock(return_value=model_reply("I can't do that."))
    same = {"result": {"data": [[1, 0]] * 4}}
    embeddings = respx.post(url__startswith=EMBEDDINGS)
    embeddings.side_effect = [httpx.Response(200, json=same), httpx.Response(403, json={})] * 2

    checks = await checks_of(settings)

    gone = checks["gpt-oss-20b on Groq", "english_ad"]
    assert (gone.status, gone.error) == ("refused", "404: model_not_found Gone.")
    assert checks["gpt-oss-120b on Groq", "explain_match"].status == "refused"
    for use in ("read_cv", "explain_match"):
        assert checks["gpt-oss-120b on Cloudflare", use].status == "bad_answer"
    # One can't tell a cook from a data engineer, and the other one doesn't take our key.
    vectors = [check for (model, _), check in checks.items() if model in EMBEDDER_NAMES]
    assert sorted(check.status for check in vectors) == ["ok", "refused"]
    assert ["closest job"] in [check.mistakes for check in vectors]
    checks = await checks_of(settings.model_copy(update={"groq_api_key": None}))
    assert checks["gpt-oss-20b on Groq", "english_ad"].status == "not set up"
    assert checks["gpt-oss-120b on Groq", "explain_match"].status == "not set up"


EMBEDDER_NAMES = {model.label for model in EMBEDDERS}


@pytest.mark.db
async def test_the_check_needs_the_secret(client: httpx.AsyncClient, db: None) -> None:
    refused = await client.post("/internal/check-models", headers={"X-Tick-Secret": "nope"})

    assert refused.status_code == 403
