"""Mira's certificates in the demo: made up, read once, and everyone's own to try things on."""

import hashlib
import io
import json
import re
import uuid
import zipfile
from collections.abc import Awaitable, Callable, Iterator
from datetime import datetime
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI

from landswell.api import demo as route
from landswell.attachments.reader import is_clear
from landswell.attachments.recognise import recognise
from landswell.attachments.service import DEMO_FOLDER, take_in, what_we_note
from landswell.core.limits import Limiter
from landswell.db.models import ProfileItem
from landswell.demo.stage import ZONE, set_the_stage
from landswell.demo.story import HARBOURS, PAPERS, VANS
from landswell.documents.identity import private_in
from landswell.profile.sample import SAMPLE_ITEMS, SAMPLE_NAME
from landswell.scripts.demo_papers import TODAY
from tests.conftest import auth
from tests.letter_helpers import BUSY, code
from tests.letter_helpers import Letters as Browser

READ: dict[str, dict[str, Any]] = json.loads((DEMO_FOLDER / "read.json").read_text())
NAMES = [paper.name for paper in PAPERS]
IN_DOUBT = "I've led a team of five developers."


def test_there_is_a_file_for_each() -> None:
    files = {file.name for file in DEMO_FOLDER.glob("*.pdf")}
    assert files == set(NAMES) == READ.keys()


@pytest.mark.parametrize("name", NAMES)
def test_what_we_wrote_down_is_what_the_app_reads(name: str) -> None:
    """If this fails, make them again: python -m landswell.scripts.demo_papers"""
    data, noted = (DEMO_FOLDER / name).read_bytes(), READ[name]
    items = [
        ProfileItem(id=number, kind=kind, position=number, **item.model_dump(exclude={"kind"}))
        for number, (kind, item) in enumerate(
            (kind, item) for kind, some in SAMPLE_ITEMS.items() for item in some
        )
    ]

    taken = take_in([data])
    found = recognise(taken.text, noted["file_name"], items, TODAY, SAMPLE_NAME)

    assert taken.data == data
    assert {
        **what_we_note(taken, found, noted["file_name"]),
        "sha256": hashlib.sha256(data).hexdigest(),
    } == noted
    # So no model has a part in it.
    assert is_clear(found)
    assert "made up for the Landswell demo" in taken.text


def test_the_identity_code_is_nobodys() -> None:
    look = take_in([(DEMO_FOLDER / "work.pdf").read_bytes()]).look
    [found] = private_in(look.text)
    said = look.text[found.start : found.end]
    # Three digits from 900 on are for made-up people.
    assert found.kind == "identity_code" and re.fullmatch(r"\d{6}A9\d\d\w", said)
    assert "[identity code]" in READ["work.pdf"]["plain_text"]
    assert said not in READ["work.pdf"]["plain_text"]


# In the demo

type Visit = Callable[[], Awaitable[Browser]]


@pytest.fixture(autouse=True)
def _nothing_goes_out(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """No storage and no model has a part in any of this."""
    monkeypatch.setattr(route, "_copies", Limiter(100, 60))
    with respx.mock:
        yield


@pytest.fixture
def visit(client: httpx.AsyncClient, app: FastAPI, db: None) -> Visit:
    async def come_in() -> Browser:
        response = await client.post("/demo")
        if response.status_code != 200:
            async with app.state.sessionmaker() as session:
                await set_the_stage(session, datetime.now(ZONE).date())
                await session.commit()
            response = await client.post("/demo")
        assert response.status_code == 200, response.text
        return Browser(client, auth(response.json()["token"]))

    return come_in


async def _papers(mira: Browser) -> dict[str, Any]:
    items = (await mira.done("GET", "/attachments"))["items"]
    return {item["kind"]: item for item in items}


async def _pack(mira: Browser, company: str) -> tuple[str, Any]:
    board = (await mira.done("GET", "/applications"))["items"]
    application = next(each for each in board if each["job"]["company"]["name"] == company)
    path = f"/applications/{application['id']}/pack"
    return path, await mira.done("GET", path)


@pytest.mark.db
async def test_her_documents(visit: Visit) -> None:
    mira = await visit()

    papers = await _papers(mira)

    assert {kind: (item["name"], item["offers"]) for kind, item in papers.items()} == {
        "work_certificate": ("Mira-Lind-Work-Certificate-Saunavuoro.pdf", 1),
        "certificate": ("Mira-Lind-Certificate-Kubernetes-in-Practice.pdf", 3),
        "work_sample": ("Mira-Lind-Work-Sample-Bus-Times-on-a-Map.pdf", 0),
        "reference": ("Mira-Lind-Reference-Letter-Aksel-Rannik.pdf", 1),
    }
    assert papers["work_certificate"]["shows"] == ["identity_code"]
    assert papers["reference"]["is_scan"]
    for item in papers.values():
        page = await mira.ask("GET", f"/attachments/{item['id']}/pages/1")
        assert page.content.startswith(b"\xff\xd8\xff")
        file = await mira.ask("GET", f"/attachments/{item['id']}/file")
        assert file.content.startswith(b"%PDF-")
    # Nothing can be added to them.
    added = await mira.ask("POST", "/attachments/arrived", name=f"in-{uuid.uuid4()}.pdf")
    assert code(added) == (403, "demo")


@pytest.mark.db
async def test_what_they_offer(visit: Visit) -> None:
    mira = await visit()
    papers = await _papers(mira)

    async def take_all(kind: str) -> None:
        path = f"/attachments/{papers[kind]['id']}"
        offered = (await mira.done("GET", path))["facts"]
        left = await mira.done("POST", f"{path}/facts", take=[fact["key"] for fact in offered])
        assert left["facts"] == []

    for kind in ("work_certificate", "certificate", "reference"):
        await take_all(kind)

    profile = await mira.done("GET", "/profile")
    assert {"Redis", "Kubernetes", "Helm"} <= {skill["name"] for skill in profile["skills"]}
    assert "Kubernetes in Practice" in [item["title"] for item in profile["items"]]
    said = '"She stays calm when five boats arrive at once, and the guests trusted her."'
    assert profile["stories"][-1] == {
        "topic": "feedback",
        "text": f"Reference letter, Aksel Rannik: {said}",
    }


@pytest.mark.db
async def test_what_they_do_with_them_is_theirs_alone(visit: Visit) -> None:
    mira, another = await visit(), await visit()
    papers = await _papers(mira)
    path = f"/attachments/{papers['work_certificate']['id']}"
    whole = await mira.done("GET", path)
    bare = (await mira.ask("GET", f"{path}/file")).content

    bars = [{name: spot[name] for name in spot if name != "kind"} for spot in whole["found"]]
    covered = await mira.done("PUT", f"{path}/bars", bars=bars)

    assert covered["covered"] and not covered["shows"]
    assert (await mira.ask("GET", f"{path}/file")).content != bare
    assert (await mira.ask("DELETE", path)).status_code == 204
    assert "work_certificate" not in await _papers(mira)
    theirs = (await _papers(another))["work_certificate"]
    assert theirs["shows"] == ["identity_code"]
    assert (await another.ask("GET", path)).status_code == 404


@pytest.mark.db
async def test_what_to_send_to_the_harbours(visit: Visit) -> None:
    mira = await visit()

    path, pack = await _pack(mira, HARBOURS.company)

    assert [ask["what"] for ask in pack["asked"]] == ["cv", "letter", "work_sample"]
    parts = {part["label"]: part for part in pack["parts"]}
    assert not pack["missing"]
    chosen = [label for label, part in parts.items() if part["chosen"]]
    assert chosen[-1] == "Work sample, Bus times on a map"
    assert parts[chosen[-1]]["why"] == "The ad asks for it."
    # Her letter still has something in it that only she can settle.
    assert [part["ready"] for part in pack["parts"] if part["key"] == "letter"] == [False]

    mira.application = path.split("/")[2]
    letter = await mira.now()
    await mira.decide(letter, IN_DOUBT, "remove")
    await mira.done("POST", f"/texts/{letter['id']}/approve")
    file = await mira.ask("GET", f"{path}/zip")

    with zipfile.ZipFile(io.BytesIO(file.content)) as pack_file:
        assert pack_file.namelist() == [
            "Mira-Lind-Cover-Letter-Kaarnavene-Labs.pdf",
            "Mira-Lind-CV-Kaarnavene-Labs.pdf",
            "Mira-Lind-Work-Sample-Bus-Times-on-a-Map.pdf",
        ]


@pytest.mark.db
async def test_the_course_is_for_the_vans(visit: Visit) -> None:
    """Pikkulokki's ad names Kubernetes, and her profile doesn't. Her certificate does."""
    mira = await visit()
    respx.route().mock(return_value=BUSY)
    papers = await _papers(mira)
    board = (await mira.done("GET", "/applications"))["items"]
    job = next(each["job"] for each in board if each["job"]["company"]["name"] == VANS.company)

    async def is_met() -> bool:
        wanted = (await mira.done("GET", f"/jobs/{job['id']}"))["requirements"]
        [fact] = [
            fact for line in wanted["nice"] for fact in line["facts"]
            if fact["label"] == "Kubernetes"
        ]  # fmt: skip
        return fact["met"] == "yes"

    assert not await is_met()
    await mira.done(
        "POST", f"/attachments/{papers['certificate']['id']}/facts", take=["skill:kubernetes"]
    )
    assert await is_met()
