"""Do all the models still answer, and well? POST /internal/check-models has each one read a
CV, those that explain matches explain two, those that can see copy an ad out of a picture, one that
only writes writes a short letter, and the embedding models find the closest job.

A model that only steps in when others are busy can be renamed or retired without anyone
noticing. This finds out before someone's CV does. The people and jobs in it are made up.
"""

import asyncio
import math
import re
import time
from collections import Counter
from dataclasses import dataclass, field

import httpx

from landswell.ads.pictures import SYSTEM as COPY
from landswell.ads.pictures import as_text
from landswell.core.config import Settings
from landswell.documents.draft import Draft
from landswell.documents.reader import MIN_OUTPUT, SYSTEM, CvAnswer, build_draft, number_lines
from landswell.documents.scans import scanned
from landswell.letters.instructions import for_a_letter, letter_shape
from landswell.letters.text import words_in
from landswell.llm.grounding import Line, skills_in
from landswell.llm.providers import (
    TIMEOUT,
    Embedder,
    Model,
    ModelError,
    Picture,
    complete,
    embed,
    is_configured,
)
from landswell.llm.router import EMBEDDERS, ROUTES
from landswell.llm.schema import read_answer, read_text, strict_schema
from landswell.matching import explain
from landswell.typeset.design import STYLES
from landswell.typeset.engine import run
from landswell.typeset.tex import HEAD, preamble
from landswell.typeset.words import latex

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


type _Side = dict[str | None, list[str]]


def _match(ad: _Side, profile: _Side) -> explain.Sources:
    def lines(side: _Side) -> tuple[Line, ...]:
        return tuple(Line(text, where) for where, texts in side.items() for text in texts)

    return explain.Sources(ad=lines(ad), profile=lines(profile))


# Both ads are full of things that the people haven't done, and that a model might say they have.
SAMPLE_MATCHES = (
    _match(
        {
            None: ["Senior Data Engineer at Sample Energy in Tampere"],
            "Must have": [
                "5+ years of building data pipelines in production, on-call duty included",
                "Strong Python and SQL, with automated tests and code reviews",
                "Hands-on experience with Azure, ideally Databricks and Terraform",
                "Fluent Finnish and good English",
            ],
            "A plus": ["Real-time streaming with Kafka", "Experience in the energy sector"],
            "The work": [
                "Own the scalable platform that collects readings from 400,000 smart meters",
                "Mentor two junior engineers and work with stakeholders across the business",
                "Replace manual Excel reports with dashboards that people trust",
            ],
        },
        {
            None: [
                "Data Engineer, Example Oy (since 2022-03)",
                "Junior Developer, Sample Ltd (2019-06 to 2022-02)",
                "MSc Computer Science, University of Oulu (2014 to 2019)",
            ],
            "Data Engineer, Example Oy": [
                "Built pipelines in Python and Apache Spark that load 40 sources every night.",
                "Moved monthly reporting from Excel to Power BI for 60 people.",
            ],
            "Junior Developer, Sample Ltd": ["Wrote REST APIs in Java and Spring Boot."],
            "Skills": ["Python, SQL, Apache Spark, Airflow, Docker"],
            "Languages": ["Finnish native, English C1, Swedish A2"],
            "Experience": ["7.5 years of related work in all"],
        },
    ),
    _match(
        {
            None: ["Machine Learning Engineer at Sample Retail in Helsinki"],
            "Must have": [
                "2+ years of deploying machine learning models to production at scale",
                "Python and PyTorch or TensorFlow",
                "MLOps practices: MLflow, monitoring, automated retraining",
                "A proactive team player who communicates clearly with business stakeholders",
            ],
            "A plus": ["Demand forecasting or recommender systems", "Finnish"],
            "The work": [
                "Design and run the models that decide what 300 stores order every day",
                "Optimise inference performance on Google Cloud",
            ],
        },
        {
            None: [
                "Research Assistant, Example University (2025-09 to 2026-05)",
                "Course project: bird recogniser",
                "MSc Data Science, Example University (2024 to 2026)",
            ],
            "Research Assistant, Example University": [
                "Forecast the electricity use of 12 campus buildings with LightGBM.",
                "Taught Python to first-year students, two groups a week.",
            ],
            "Course project: bird recogniser": [
                "Trained a PyTorch model on 9,000 photos and put a demo online with Gradio.",
            ],
            "Skills": ["Python, PyTorch, LightGBM, pandas, SQL, Git"],
            "Languages": ["English C1, Finnish A2"],
            "Experience": ["less than a year of related work in all"],
        },
    ),
)


# An ad as a scanner sees it. Small words, numbers and other languages are easy to get wrong.
SAMPLE_AD = (
    "Backend Developer",
    "Saunavuoro Oy, Oulu",
    "Saunavuoro runs the bookings of 1,200 public saunas in Finland and Estonia. We're looking "
    "for a backend developer who likes simple things that keep working.",
    "What you'll do",
    "Build services in Python and PostgreSQL that take 40 bookings a second on a Saturday",
    "Look after them in production, one week in six",
    "What we're looking for",
    "At least three years of work with a language such as Python, Go or Java",
    "Good English. Finnish is a plus, not a must.",
    "The salary is 4,300 to 5,600 euros a month. Apply by 31 January 2027. Questions? Call Eero "
    "Löyly, tel. 040 555 0176.",
    "Työ on vakituinen, ja etätyö sopii meille kolmena päivänä viikossa.",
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
    # What it wrote about the made-up matches, to read through.
    said: list[str] = field(default_factory=list)


async def check_models(settings: Settings) -> list[ModelCheck]:
    """Ask every model on our lists at once. Each has its own limits, so they don't clash."""
    uses: dict[Model, list[str]] = {}
    for purpose in ("read_cv", "english_ad"):
        for model in ROUTES[purpose]:
            uses.setdefault(model, []).append(purpose)
    asked = {each.label for each in [*uses, *ROUTES["explain_match"], *ROUTES["read_picture"]]}
    only_write = [model for model in ROUTES["write_text"] if model.label not in asked]
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        checks = [_check(client, settings, model, used_for) for model, used_for in uses.items()]
        checks += [_check_words(client, settings, model) for model in ROUTES["explain_match"]]
        checks += [_check_letter(client, settings, model) for model in only_write]
        checks += [_check_eyes(client, settings, model) for model in ROUTES["read_picture"]]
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


async def _check_words(client: httpx.AsyncClient, settings: Settings, model: Model) -> ModelCheck:
    """Have a model explain the made-up matches, and see how much holds up."""
    result = ModelCheck(model=model.label, used_for=["explain_match"], status="ok")
    if not is_configured(settings, model.provider):
        result.status = "not set up"
        return result
    started = time.monotonic()
    # One after the other, because the free plans count tokens by the minute.
    for sources in SAMPLE_MATCHES:
        try:
            reply = await complete(
                client,
                settings,
                model,
                system=explain.SYSTEM,
                user=sources.question,
                schema=strict_schema(explain.Explained),
                max_output=explain.MAX_OUTPUT,
            )
            answer = read_answer(reply.text, explain.Explained)
        except ModelError as exc:
            result.status, result.error = exc.status, str(exc)
            break
        except ValueError as exc:
            result.status, result.error = "bad_answer", str(exc)
            break
        result.input_tokens += reply.input_tokens
        result.output_tokens += reply.output_tokens
        skills = frozenset().union(*(skills_in(str(line)) for line in sources.profile))
        found = explain.review(answer, sources, skills)
        for point in found.points:
            result.said.append(f"{point['kind']}: {point['they']} {point['you']}")
        for dropped in found.dropped:
            result.mistakes.append(f"{dropped.kind}, {dropped.why}")
            result.said.append(f"dropped {dropped.kind}: {dropped.point.they} {dropped.point.you}")
        if found.fits < explain.ENOUGH_FITS:
            result.mistakes.append("too few reasons")
    result.seconds = round(time.monotonic() - started, 1)
    return result


# It's asked for 70 to 110 words. Nobody counts that closely.
A_SHORT_LETTER = range(55, 150)
MOST_WORDS_OUT = 3_000


async def _check_letter(client: httpx.AsyncClient, settings: Settings, model: Model) -> ModelCheck:
    """Have a model write a short letter about the first made-up match."""
    result = ModelCheck(model=model.label, used_for=["write_text"], status="ok")
    if not is_configured(settings, model.provider):
        result.status = "not set up"
        return result
    started = time.monotonic()
    shape = letter_shape(opens="them", short=True, gap=True, may_confess=False)
    try:
        reply = await complete(
            client,
            settings,
            model,
            system=for_a_letter().replace("{shape}", shape),
            user=SAMPLE_MATCHES[0].question,
            schema=None,
            max_output=min(MOST_WORDS_OUT, model.answer_limit or MOST_WORDS_OUT),
            temperature=0.6,
        )
        written = read_text(reply.text)
        result.input_tokens, result.output_tokens = reply.input_tokens, reply.output_tokens
        result.said = written.split("\n\n")
        if (words := words_in(written)) not in A_SHORT_LETTER:
            result.mistakes = [f"{words} words"]
    except ModelError as exc:
        result.status, result.error = exc.status, str(exc)
    except ValueError as exc:
        result.status, result.error = "bad_answer", str(exc)
    result.seconds = round(time.monotonic() - started, 1)
    return result


async def _check_eyes(client: httpx.AsyncClient, settings: Settings, model: Model) -> ModelCheck:
    """Have a model copy the made-up ad from pictures, and see which words are missing."""
    result = ModelCheck(model=model.label, used_for=["read_picture"], status="ok")
    if not is_configured(settings, model.provider):
        result.status = "not set up"
        return result
    pictures = await sample_pictures()
    started = time.monotonic()
    try:
        reply = await complete(
            client,
            settings,
            model,
            system=COPY,
            user=f"Copy this ad. It's in {len(pictures)} pieces.",
            schema=None,
            max_output=MIN_OUTPUT,
            pictures=pictures,
        )
    except ModelError as exc:
        result.status, result.error = exc.status, str(exc)
    else:
        result.input_tokens, result.output_tokens = reply.input_tokens, reply.output_tokens
        copied = as_text(reply.text) or ""
        there, wanted = Counter(_words(copied)), Counter(_words(" ".join(SAMPLE_AD)))
        result.mistakes = sorted((wanted - there).elements())
        result.said = copied.split("\n")
    result.seconds = round(time.monotonic() - started, 1)
    return result


async def sample_pictures() -> list[Picture]:
    title, employer, *said = map(latex, SAMPLE_AD)
    body = "\n\n".join([rf"{{\LARGE {title}}}", rf"{{\large {employer}}}", *said])
    tex = [HEAD, preamble(STYLES["plain"]), r"\pagestyle{empty}", r"\begin{document}", body]
    printed = await run("\n".join([*tex, r"\end{document}"]))
    return await asyncio.to_thread(scanned, printed.pdf)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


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
