"""Do all the models still answer? POST /internal/check-models asks each one to read a CV,
and the embedding models which of three jobs is closest to it.

A model that only steps in when others are busy can be renamed or retired without anyone
noticing. This finds out before someone's CV does. The person in the sample is made up.
"""

import asyncio
import math
import time
from dataclasses import dataclass, field

import httpx

from careerpilot.core.config import Settings
from careerpilot.documents.draft import Draft
from careerpilot.documents.reader import MIN_OUTPUT, SYSTEM, CvAnswer, build_draft, number_lines
from careerpilot.llm.providers import (
    TIMEOUT,
    Embedder,
    Model,
    ModelError,
    complete,
    embed,
    is_configured,
)
from careerpilot.llm.router import EMBEDDERS, ROUTES
from careerpilot.llm.schema import read_answer, strict_schema

SAMPLE = [
    "Aino Esimerkki",
    "Data Engineer",
    "Tampere, Finland | aino@example.com",
    "Profile",
    "Data engineer with seven years of experience in retail and energy.",
    "Experience",
    "Data Engineer, Example Oy, Tampere, 03/2022 - present",
    "- Built pipelines in Python and Apache Spark that load 40 sources every night.",
    "- Moved monthly reporting from Excel to Power BI for 60 people.",
    "Junior Developer, Sample Ltd, Helsinki, 06/2019 - 02/2022",
    "- Wrote REST APIs in Java and Spring Boot.",
    "Education",
    "MSc Computer Science, University of Oulu, 2014 - 2019",
    "Skills",
    "Python, SQL, Apache Spark, Airflow, Docker",
    "Languages",
    "Finnish (native), English (C1), Swedish (basic)",
]
# The first one is the job for her.
SAMPLE_ADS = (
    ("Data Engineer", "Build and run data pipelines with Python, SQL and Spark in the cloud."),
    ("Head Chef", "Lead the kitchen of our restaurant, plan the menus and train new cooks."),
    ("Account Executive", "Win new customers in the Nordics and look after their contracts."),
)


@dataclass
class ModelCheck:
    model: str
    used_for: list[str]
    status: str
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None
    # What the model got wrong in the sample.
    mistakes: list[str] = field(default_factory=list)


async def check_models(settings: Settings) -> list[ModelCheck]:
    """Ask every model on our lists at once. Each has its own limits, so they don't clash."""
    uses: dict[Model, list[str]] = {}
    for purpose, models in ROUTES.items():
        for model in models:
            uses.setdefault(model, []).append(purpose)
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        checks = [_check(client, settings, model, used_for) for model, used_for in uses.items()]
        checks += [_check_vectors(client, settings, model) for model in EMBEDDERS]
        return list(await asyncio.gather(*checks))


async def _check(
    client: httpx.AsyncClient, settings: Settings, model: Model, used_for: list[str]
) -> ModelCheck:
    result = ModelCheck(model=model.label, used_for=used_for, status="ok")
    if not is_configured(settings, model.provider):
        result.status = "not set up"
        return result
    started = time.monotonic()
    try:
        reply = await complete(
            client,
            settings,
            model,
            system=SYSTEM,
            user=number_lines(SAMPLE),
            schema=strict_schema(CvAnswer),
            max_output=MIN_OUTPUT,
        )
        result.input_tokens, result.output_tokens = reply.input_tokens, reply.output_tokens
        result.mistakes = _mistakes(
            build_draft(read_answer(reply.text, CvAnswer), SAMPLE, [], "en", wrapped=False)
        )
    except ModelError as exc:
        result.status, result.error = exc.status, str(exc)
    except ValueError as exc:
        result.status, result.error = "bad_answer", str(exc)
    result.seconds = round(time.monotonic() - started, 1)
    return result


async def _check_vectors(
    client: httpx.AsyncClient, settings: Settings, model: Embedder
) -> ModelCheck:
    used_for = "scores" if model == EMBEDDERS[0] else "comparing models"
    result = ModelCheck(model=model.label, used_for=[used_for], status="ok")
    if not is_configured(settings, "cloudflare"):
        result.status = "not set up"
        return result
    started = time.monotonic()
    texts = [model.search.format(text=" ".join([SAMPLE[1], *SAMPLE[4:]]))]
    texts += [model.document.format(title=title, text=text) for title, text in SAMPLE_ADS]
    try:
        found = await embed(client, settings, model, texts)
    except ModelError as exc:
        result.status, result.error = exc.status, str(exc)
    else:
        result.input_tokens = found.input_tokens
        person, *ads = found.vectors
        close = [_similarity(person, ad) for ad in ads]
        if close[0] <= max(close[1:]):
            result.mistakes = ["closest job"]
    result.seconds = round(time.monotonic() - started, 1)
    return result


def _similarity(one: list[float], other: list[float]) -> float:
    product = sum(a * b for a, b in zip(one, other, strict=True))
    return product / (math.hypot(*one) * math.hypot(*other))


def _mistakes(draft: Draft) -> list[str]:
    jobs = [item for item in draft.items if item.kind == "experience"]
    studies = [item for item in draft.items if item.kind == "education"]
    found = {
        "name": draft.full_name == "Aino Esimerkki",
        "headline": draft.headline == "Data Engineer",
        "place": (draft.city, draft.country) == ("Tampere", "Finland"),
        "summary": draft.summary == SAMPLE[4],
        "jobs": [(job.title, job.organization) for job in jobs]
        == [("Data Engineer", "Example Oy"), ("Junior Developer", "Sample Ltd")],
        "job dates": [(job.start_date, job.end_date, job.is_current) for job in jobs]
        == [("2022-03", None, True), ("2019-06", "2022-02", False)],
        "bullets": [len(job.highlights) for job in jobs] == [2, 1],
        "studies": [(study.organization, study.end_date) for study in studies]
        == [("University of Oulu", "2019")],
        "skills": {"Python", "SQL", "Apache Spark", "Docker"} <= set(draft.skills),
        "languages": {language.code: language.level for language in draft.languages}
        == {"fi": "native", "en": "c1", "sv": "a2"},
    }
    return [part for part, right in found.items() if not right]
