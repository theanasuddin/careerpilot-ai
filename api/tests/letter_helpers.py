"""A made-up person and ad for the tests about letters, and a browser that asks for them."""

import json
from collections.abc import Callable, Sequence
from typing import Any

import httpx

from landswell.letters import reader
from landswell.letters.claims import Entry, Gap, Grounds
from landswell.llm.grounding import Line, skills_in
from tests.cv_helpers import model_reply

KUURA = "Data engineer, Kuura Retail"
LOIMU = "Backend developer, Loimu"
MAP = "Bus times on a map"
SKILLS = "Python, SQL, Kotlin, Airflow, dbt, PostgreSQL, Docker, Power BI, React, TypeScript"
PROFILE = (
    Line("Tampere, Finland", "Lives in"),
    Line(f"{KUURA} (since 2024-03)"),
    Line("Run 40 nightly Airflow pipelines that fill the sales reports.", KUURA),
    Line("Moved the reports from Excel to Power BI.", KUURA),
    Line("Built a check in Python that stops a pipeline when the numbers look wrong.", KUURA),
    Line(f"{LOIMU} (2021-06 to 2024-02)"),
    Line("Built REST APIs in Kotlin and Spring Boot for the courier app.", LOIMU),
    Line("Cut the order search from 900 ms to 200 ms with a PostgreSQL index.", LOIMU),
    Line("Helped two new developers get started.", LOIMU),
    Line(f"{MAP} (2023)"),
    Line("Shows where the buses of Tampere are, with React, TypeScript and Leaflet.", MAP),
    Line("MSc Computer Science, Tampere University (2019 to 2021)"),
    Line(SKILLS, "Skills"),
    Line("Finnish B1, English C1", "Languages"),
    Line("5 years of related work in all", "Experience"),
)  # fmt: skip
AD = (
    Line("Senior Data Engineer at Tulva Payments Oy in Espoo, Finland"),
    Line("Tulva runs card payments for banks and fintechs in 16 countries.", "The employer"),
    Line("Own our data platform on AWS, with Snowflake, dbt and Airflow", "The work"),
    Line("Build streaming pipelines with Kafka for payment events", "The work"),
    Line("Work with finance and compliance to agree what each number means", "The work"),
    Line("Mentor junior engineers", "The work"),
    Line("3+ years of experience with data pipelines in production", "Must have"),
    Line("Strong Python and SQL", "Must have"),
    Line("Experience with Terraform", "A plus"),
)


def _entry(name: str, known_as: tuple[str, ...], when: str, **more: Any) -> Entry:
    lines = tuple(line for line in PROFILE if line.where == name)
    title, _, place = name.partition(", ")
    return Entry(name, known_as, lines, title=title, place=place, when=when, **more)


def grounds(*own_words: str, company: str = "Tulva Payments Oy") -> Grounds:
    return Grounds(
        ad=AD,
        whole_ad=AD,
        profile=PROFILE,
        whole_profile=PROFILE,
        own=tuple(Line(text, "Said about this job") for text in own_words),
        gap=Gap(("Apache Kafka",), "I haven't worked with Apache Kafka yet."),
        skills=skills_in(SKILLS),
        languages={"fi": "b1", "en": "c1"},
        entries=(
            _entry(KUURA, ("Kuura Retail", "Kuura"), "since March 2024", began=2.8, years=2.8),
            _entry(
                LOIMU, ("Loimu",), "June 2021 to February 2024", began=5.5, ended=2.8, years=2.7
            ),
            _entry(MAP, (MAP,), "2023", began=3.9, ended=3.0, kind="project"),
        ),
        years=5.0,
        company=company,
    )


# The API

BUSY = httpx.Response(429, headers={"retry-after": "60"}, json={"error": {"message": "slow"}})


class Letters:
    """The texts of one application, as a signed-in person's browser sees them."""

    def __init__(self, client: httpx.AsyncClient, headers: dict[str, str]) -> None:
        self._client, self._headers = client, headers
        self.application = ""

    async def ask(self, method: str, path: str, **body: Any) -> httpx.Response:
        return await self._client.request(method, path, headers=self._headers, json=body or None)

    async def done(self, method: str, path: str, **body: Any) -> Any:
        response = await self.ask(method, path, **body)
        assert response.status_code == 200, response.text
        return response.json()

    async def texts(self) -> Any:
        return await self.done("GET", f"/applications/{self.application}/texts")

    async def now(self) -> Any:
        return (await self.texts())["letter"]

    async def standing(self) -> str | None:
        """What a list of applications says about it."""
        [application] = (await self.done("GET", "/applications"))["items"]
        return application["letter"] and application["letter"]["state"]

    async def states(self, path: str = "", **body: Any) -> list[Any]:
        """Every state that comes while a letter is written, or an answer."""
        path = path or f"/applications/{self.application}/letter"
        response = await self.ask("POST", path, **body)
        assert response.status_code == 200, response.text
        return [
            json.loads(line.removeprefix("data: "))
            for line in response.text.splitlines()
            if line.startswith("data: ")
        ]

    async def write(self, **body: Any) -> Any:
        return (await self.states(short=True, **body))[-1]

    async def own(self, body: str) -> Any:
        return await self.done("PUT", f"/applications/{self.application}/letter", body=body)

    async def decide(self, letter: Any, sentence: str, decision: str) -> Any:
        path = f"/texts/{letter['id']}/sentences"
        return await self.done("POST", path, sentence=sentence, decision=decision)

    async def correct(self, text: Any, sentence: str, word: str, meant: str) -> httpx.Response:
        path = f"/texts/{text['id']}/sentences/correct"
        return await self.ask("POST", path, sentence=sentence, word=word, meant=meant)


def draft(*paragraphs: Sequence[str]) -> httpx.Response:
    """A model's letter with these paragraphs, or its answer to a question in a form."""
    return model_reply("\n\n".join(map(" ".join, paragraphs)))


def reading(*remarks: tuple[int, reader.What, str], remembers: int = 1) -> httpx.Response:
    """What another model makes of a letter: the sentences that lose it, and the best one."""
    rows = [{"number": number, "what": what, "say": say} for number, what, say in remarks]
    return model_reply({"remarks": rows, "remembers": remembers})


def only_reads(answer: httpx.Response | None = None) -> Callable[[httpx.Request], httpx.Response]:
    """A provider with time to read a letter, and for nothing else."""

    def answers(request: httpx.Request) -> httpx.Response:
        told = json.loads(request.content)["messages"][0]["content"]
        return (answer or reading()) if told.startswith(reader.SYSTEM[:60]) else BUSY

    return answers


def fix(number: int, text: str) -> httpx.Response:
    return model_reply({"sentences": [{"number": number, "ad": [], "profile": [], "text": text}]})


def code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def sentence(letter: Any, text: str) -> Any:
    return next(
        each for line in letter["lines"] for each in line["sentences"] if each["text"] == text
    )
