"""How someone writes, in the API: their own texts, what's found in them, and what they choose."""

import io
import uuid
from typing import Any

import docx
import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from landswell.db.models import Preferences
from landswell.voice.tones import TONES
from landswell.voice.writing import MOST_SAMPLES
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import cv
from tests.letter_helpers import code
from tests.voice_helpers import CHATTY, FORMAL, TERSE

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

type Writing = dict[str, Any]


class Page:
    def __init__(self, client: httpx.AsyncClient, headers: dict[str, str]) -> None:
        self._client, self._headers = client, headers

    async def ask(self, method: str, path: str = "", **more: Any) -> httpx.Response:
        return await self._client.request(method, f"/writing{path}", headers=self._headers, **more)

    async def done(self, method: str, path: str = "", **more: Any) -> Writing:
        response = await self.ask(method, path, **more)
        assert response.status_code == 200, response.text
        return response.json()

    async def add(self, text: str, title: str | None = None) -> Writing:
        return await self.done("POST", "/samples", json={"text": text, "title": title})

    async def choose(self, **choices: Any) -> Writing:
        return await self.done("PUT", json=choices)

    async def upload(self, name: str, data: bytes) -> httpx.Response:
        return await self.ask("POST", "/samples/file", files={"file": (name, data)})


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def page(client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID) -> Page:
    return Page(client, auth(make_token(user_id=user_id)))


async def test_before_there_is_anything(page: Page) -> None:
    now = await page.done("GET")
    assert [tone["name"] for tone in now["tones"]] == list(TONES)
    assert all(tone["example"] and tone["says"] and tone["suits"] for tone in now["tones"])
    # Whatever suits the ad.
    assert (now["usual"], now["choices"]["tone"], now["choices"]["spelling"]) == ("ad", None, "ad")
    assert (now["samples"], now["found"], now["closest"], now["passages"]) == ([], None, None, [])
    assert (now["words_missing"], now["samples_at_most"]) == (120, 5)


async def test_a_text_of_ones_own(page: Page) -> None:
    now = await page.add(f"{CHATTY}\n+358 40 123 4567\nmira@example.com")
    [sample] = now["samples"]
    # Its first words say what it is, and nobody needs the number.
    assert sample["title"] == "Thanks for asking about the map. It's quite a small thing\u2026"
    assert sample["words"] > 150 and sample["text"].startswith("Hi Sanna,")
    assert "4567" not in sample["text"] and "@" not in sample["text"]

    found = now["found"]
    assert (found["length"], found["contracts"], found["dashes"]) == ("short", "always", False)
    assert found["links"] and found["exclaims"] is False and "quite" not in found["favourites"]
    assert (found["greeting"], found["goodbye"]) == ("Hi", "Best wishes")
    assert (now["words_missing"], now["usual"], now["closest"]) == (0, "own", "plain")
    used = [each["text"] for each in now["passages"] if each["used"]]
    assert 1 <= len(used) <= 2 and all(text in sample["text"] for text in used)
    assert await page.done("GET") == now


async def test_what_they_choose(page: Page, app: FastAPI, user_id: uuid.UUID) -> None:
    now = await page.add(CHATTY, "For Sanna")
    assert now["samples"][0]["title"] == "For Sanna"
    async with app.state.sessionmaker() as session:
        before = (await session.get_one(Preferences, user_id)).updated_at

    passage = now["passages"][-1]["text"]
    now = await page.choose(
        tone="own",
        spelling="american",
        avoided=[" synergy "],
        greeting="Dear",
        says={"length": "long", "contracts": "never"},
        passages=[passage],
    )
    chosen = now["choices"]
    assert (chosen["spelling"], chosen["avoided"], chosen["greeting"], chosen["goodbye"]) == (
        "american", ["synergy"], "Dear", None,
    )  # fmt: skip
    assert (chosen["says"]["length"], chosen["says"]["asks"]) == ("long", None)
    # We still say what we found, and go by what they say.
    assert (now["found"]["length"], now["closest"]) == ("short", "formal")
    assert [each["text"] for each in now["passages"] if each["used"]] == [passage]

    async with app.state.sessionmaker() as session:
        kept = await session.get_one(Preferences, user_id)
        # Only what they chose is kept, and no job has to be scored again for it.
        assert set(kept.writing) == {
            "tone", "spelling", "avoided", "greeting", "says", "passages",
        }  # fmt: skip
        assert kept.updated_at == before
    now = await page.choose()
    assert (now["usual"], now["closest"]) == ("own", "plain")


@pytest.mark.parametrize(
    "wrong",
    [
        {"tone": "loud"},
        {"greeting": "Yo"},
        {"avoided": ["word"] * 21},
        {"avoided": ["x"]},
        {"says": {"favourites": ["really"] * 6}},
        {"passages": ["a", "b", "c"]},
    ],
)
async def test_what_nobody_can_choose(page: Page, wrong: dict[str, Any]) -> None:
    assert (await page.ask("PUT", json=wrong)).status_code == 422


def word_file(text: str) -> bytes:
    document, out = docx.Document(), io.BytesIO()
    for paragraph in text.split("\n\n"):
        document.add_paragraph(paragraph)
    document.save(out)
    return out.getvalue()


def as_a_page(text: str) -> bytes:
    """A page of a blog, saved from the browser."""
    written = "".join(f"<p>{part}</p>".replace("\n", "<br>") for part in text.split("\n\n"))
    head = '<link rel="canonical" href="https://blog.example/letter">'
    return f"<html><head>{head}</head><body>{written}</body></html>".encode()


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("Letter_to-Koskela.docx", word_file(FORMAL)),
        ("Letter to Koskela.txt", FORMAL.encode()),
        ("Letter to Koskela.txt", FORMAL.encode("utf-16")),
        ("Letter to Koskela.html", as_a_page(FORMAL)),
    ],
)
async def test_a_file(page: Page, name: str, data: bytes) -> None:
    response = await page.upload(name, data)
    assert response.status_code == 200, response.text
    now = response.json()
    assert now["samples"][0]["title"] == "Letter to Koskela"
    assert (now["found"]["contracts"], now["found"]["goodbye"]) == ("never", "Yours sincerely")
    assert (now["found"]["length"], now["closest"]) == ("medium", "formal")


@pytest.mark.parametrize(
    ("name", "data", "said"),
    [
        ("me.jpg", b"\xff\xd8\xff\xe0 a picture", "We can read PDF, Word (.docx) and text files"),
        ("old.doc", b"\xd0\xcf\x11\xe0 an old file", "You can also paste the text."),
        ("saved.html", as_a_page("Hello there"), "hardly any whole sentences"),
        ("empty.txt", b"", "This file is empty."),
        ("locked.pdf", cv("locked.pdf"), "password"),
        ("list.txt", b"Python\nJava\nGo\nRust", "hardly any whole sentences"),
        ("big.txt", b"a" * 4_000_001, "over 4 MB"),
    ],
)
async def test_what_we_cannot_read(page: Page, name: str, data: bytes, said: str) -> None:
    refused = await page.upload(name, data)
    assert refused.status_code == 422 and said in refused.json()["error"]["message"]
    assert (await page.done("GET"))["samples"] == []


async def test_too_little(page: Page) -> None:
    refused = await page.ask("POST", "/samples", json={"text": "Thanks! See you on Friday then."})
    assert code(refused) == (422, "too_little_text")
    # Enough to keep, and not enough to tell how they write.
    half = CHATTY.split("\n\n")[1]
    now = await page.add(half)
    assert now["found"] is None and 40 < now["words_missing"] < 90
    assert now["usual"] == "ad" and now["passages"] == []


async def test_not_in_english(page: Page) -> None:
    said = (
        "Moi kaikki! Sain eilen uuden pyörän, ja se on aika hieno. Ajoin sillä kolme tuntia enkä "
        "edes huomannut, että alkoi sataa. Kahvila oli jo kiinni, mutta sen voi antaa anteeksi, "
        "kun rannalla ei ollut ketään muuta. Voisin lainata sitä teille viikonloppuna. Olen itse "
        "vapaalla torstaina ja perjantaina, joten sopisiko teille jompikumpi niistä?"
    )
    refused = await page.ask("POST", "/samples", json={"text": said})
    assert code(refused) == (422, "not_in_english")


async def test_room_for_a_few(
    page: Page, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    for number in range(MOST_SAMPLES):
        await page.add(TERSE, f"Number {number}")
    now = await page.done("GET")
    assert [each["title"] for each in now["samples"]] == [f"Number {n}" for n in range(5)]
    refused = await page.ask("POST", "/samples", json={"text": CHATTY})
    assert code(refused) == (409, "too_many_texts")

    first = now["samples"][0]["id"]
    # Somebody else can't take it away.
    other = Page(client, auth(make_token(user_id=uuid.uuid4())))
    assert code(await other.ask("DELETE", f"/samples/{first}")) == (404, "not_found")
    now = await page.done("DELETE", f"/samples/{first}")
    assert len(now["samples"]) == 4
    assert code(await page.ask("DELETE", f"/samples/{first}")) == (404, "not_found")


async def test_they_take_it_all_back(page: Page, app: FastAPI, user_id: uuid.UUID) -> None:
    now = await page.add(CHATTY)
    await page.choose(tone="own", avoided=["synergy"])
    now = await page.done("DELETE", f"/samples/{now['samples'][0]['id']}")
    # Their own way is gone with it. What holds in every tone stays.
    assert (now["usual"], now["found"], now["choices"]["avoided"]) == ("ad", None, ["synergy"])
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(Preferences.writing)) == {
            "tone": "own", "avoided": ["synergy"],
        }  # fmt: skip
