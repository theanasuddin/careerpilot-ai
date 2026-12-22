"""Sample CVs of made-up people, and what a careful model would answer about one of them."""

import json
from pathlib import Path
from typing import Any

import httpx

FOLDER = Path(__file__).parent / "fixtures" / "cv"
GROQ = "https://api.groq.com/openai/v1/chat/completions"
CLOUDFLARE = "https://api.cloudflare.com/client/v4/accounts/test-account/ai/v1/chat/completions"


def cv(name: str) -> bytes:
    return (FOLDER / name).read_bytes()


def entry(title: str, organization: str | None = None, **fields: Any) -> dict[str, Any]:
    return {
        "title": title,
        "organization": organization,
        "location": None,
        "start": None,
        "end": None,
        "ongoing": False,
        "lines": None,
        "points": [],
        "detail": None,
        **fields,
    }


# For two_columns.pdf. The line numbers are the ones in its extracted text.
JUDE: dict[str, Any] = {
    "full_name": "Jude Okafor",
    "headline": "Data Engineer",
    "city": "Berlin",
    "country": "Germany",
    "summary": "21-22",
    "experience": [
        entry(
            "Data Engineer",
            "Stromwerk GmbH",
            location="Berlin",
            start="2022-01",
            ongoing=True,
            lines="24-29",
            points=["26-28", "29"],
        ),
        entry(
            "Junior Data Engineer",
            "Kaufladen AG",
            location="Hamburg",
            start="2018-09",
            end="2021-12",
            lines="30-33",
            points=["32", "33"],
        ),
    ],
    "education": [
        entry("BSc Computer Science", "University of Lagos", start="2013", end="2017", lines="35")
    ],
    "projects": [entry("Pollenwatch", lines="37-38", points=["37-38"])],
    "certificates": [entry("Google Cloud Professional Data Engineer", end="2023", lines="17-18")],
    "publications": [],
    "volunteering": [],
    "skills": ["Python", "SQL", "dbt", "Airflow", "Spark", "Snowflake", "BigQuery", "Kubernetes"],
    "languages": [
        {"code": "en", "level": "c1"},
        {"code": "de", "level": "b2"},
        {"code": "ig", "level": None},
    ],
}


def model_reply(answer: object, **fields: Any) -> httpx.Response:
    """What Groq or Cloudflare sends back for a chat request."""
    content = answer if isinstance(answer, str) else json.dumps(answer)
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"role": "assistant", "content": content}} | fields],
            "usage": {"prompt_tokens": 1500, "completion_tokens": 700},
        },
    )
