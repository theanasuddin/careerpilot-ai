"""A CV from upload to profile, through the API, with Storage and the models faked."""

import json
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any

import docx
import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update

from careerpilot.core.config import Settings
from careerpilot.db.models import DailyUsage, Document, ModelCall, Task
from careerpilot.documents import service
from careerpilot.jobs import refresh
from careerpilot.tasks.tick import run_tick
from tests.conftest import TEST_SUPABASE_URL, TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, JUDE, cv, model_reply

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

STORAGE = f"{TEST_SUPABASE_URL}/storage/v1"
BUSY = httpx.Response(429, headers={"retry-after": "600"}, json={"error": {"message": "slow"}})


@pytest.fixture
def web() -> Iterator[respx.MockRouter]:
    """Storage that works. Tests add the models."""
    with respx.mock(assert_all_called=False) as router:
        router.post(url__startswith=f"{STORAGE}/object/cvs/", name="upload").mock(
            return_value=httpx.Response(200, json={"Key": "cvs/x"})
        )
        router.request("DELETE", f"{STORAGE}/object/cvs", name="delete").mock(
            return_value=httpx.Response(200, json=[{}])
        )
        router.post(url__startswith=f"{STORAGE}/object/sign/cvs/", name="sign").mock(
            return_value=httpx.Response(200, json={"signedURL": "/object/sign/cvs/x?token=abc"})
        )
        yield router


Upload = Callable[..., Any]


@pytest.fixture
def upload(client: httpx.AsyncClient) -> Upload:
    async def send(token: str, data: bytes | None = None, name: str = "Jude CV.pdf") -> Any:
        files = {"file": (name, data if data is not None else cv("two_columns.pdf"))}
        return await client.post("/documents", files=files, headers=auth(token))

    return send


async def test_upload_stores_the_file_and_its_text(
    client: httpx.AsyncClient, make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    user = uuid.uuid4()
    token = make_token(user)

    response = await upload(token)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["file_name"] == "Jude CV.pdf"
    assert (body["kind"], body["pages"], body["status"]) == ("pdf", 2, "uploaded")
    assert "Jude Okafor" in body["lines"]
    assert body["draft"] is None
    # The person's own token goes along, so Storage's policies apply to them.
    request = web["upload"].calls.last.request
    assert request.headers["Authorization"] == f"Bearer {token}"
    assert request.headers["Content-Type"] == "application/pdf"
    assert request.url.path.startswith(f"/storage/v1/object/cvs/{user}/")

    listed = (await client.get("/documents", headers=auth(token))).json()
    assert [item["id"] for item in listed["items"]] == [body["id"]]
    assert listed["reads_left_today"] == 5


async def test_the_same_file_again_is_the_same_document(
    make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    token = make_token(uuid.uuid4())
    first = (await upload(token)).json()
    second = (await upload(token, name="another name.pdf")).json()

    assert first["id"] == second["id"]
    assert web["upload"].call_count == 1


async def test_files_that_cannot_be_used(
    make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    token = make_token(uuid.uuid4())

    for data, code in (
        (b"", "file_empty"),
        (b"%PDF-" + b"0" * 4_000_000, "file_too_large"),
        (cv("locked.pdf"), "file_unreadable"),
    ):
        response = await upload(token, data)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == code
    assert not web["upload"].called


async def test_nothing_is_kept_when_storage_is_down(
    client: httpx.AsyncClient, make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    token = make_token(uuid.uuid4())
    web["upload"].mock(side_effect=httpx.ConnectError("down"))

    response = await upload(token)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "storage_unavailable"
    assert (await client.get("/documents", headers=auth(token))).json()["items"] == []


async def test_a_limit_on_stored_cvs(
    make_token: TokenFactory,
    web: respx.MockRouter,
    upload: Upload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "MAX_DOCUMENTS", 1)
    token = make_token(uuid.uuid4())
    await upload(token)

    response = await upload(token, cv("word_tables.docx"))

    assert response.status_code == 409


async def test_reading_gives_a_draft_to_review(
    client: httpx.AsyncClient, make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    web.post(GROQ, name="groq").mock(return_value=model_reply(JUDE))
    token = make_token(uuid.uuid4())
    document = (await upload(token)).json()

    response = await client.post(f"/documents/{document['id']}/read", json={}, headers=auth(token))

    body = response.json()
    assert body["status"] == "ready"
    assert body["read_by"] == "gpt-oss-120b on Groq"
    assert body["draft"]["full_name"] == "Jude Okafor"
    assert [item["title"] for item in body["draft"]["items"]][:2] == [
        "Data Engineer",
        "Junior Data Engineer",
    ]
    sent = web["groq"].calls.last.request.content.decode()
    assert "okafor@" not in sent
    assert "+49" not in sent


async def test_a_busy_model_makes_the_cv_wait_and_the_scheduler_finishes_it(
    app: FastAPI,
    settings: Settings,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    web: respx.MockRouter,
    upload: Upload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(refresh, "WATCHLIST", ())
    web.post(GROQ, name="groq").mock(return_value=BUSY)
    web.post(CLOUDFLARE, name="cloudflare").mock(return_value=BUSY)
    token = make_token(uuid.uuid4())
    document = (await upload(token)).json()

    waiting = (
        await client.post(f"/documents/{document['id']}/read", json={}, headers=auth(token))
    ).json()

    assert waiting["status"] == "waiting"
    assert waiting["draft"] is None
    wait = datetime.fromisoformat(waiting["next_try_at"]) - datetime.now(UTC)
    assert timedelta(minutes=9) < wait < timedelta(minutes=11)

    # Ten minutes later.
    async with app.state.sessionmaker() as session:
        now = datetime.now(UTC)
        await session.execute(update(Task).values(run_after=now))
        await session.execute(update(ModelCall).values(retry_at=now))
        await session.execute(update(Document).values(next_try_at=now))
        await session.commit()
    web["groq"].mock(return_value=model_reply(JUDE))
    summary = await run_tick(app.state.sessionmaker, settings=settings)

    assert (summary.done, summary.failed) == (2, 0)  # The retry, and the backup with no work.
    done = (await client.get(f"/documents/{document['id']}", headers=auth(token))).json()
    assert done["status"] == "ready"
    assert done["read_by"] == "gpt-oss-120b on Groq"


async def test_after_many_tries_the_rules_take_over(
    app: FastAPI,
    settings: Settings,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    web: respx.MockRouter,
    upload: Upload,
) -> None:
    web.post(GROQ).mock(return_value=BUSY)
    web.post(CLOUDFLARE).mock(return_value=BUSY)
    user = uuid.uuid4()
    token = make_token(user)
    document = (await upload(token)).json()
    async with app.state.sessionmaker() as session:
        document_id = uuid.UUID(document["id"])
        assert await service.claim(session, document_id, user)
        await service.read_document(session, settings, document_id, user, tries=service.MAX_TRIES)

    body = (await client.get(f"/documents/{document['id']}", headers=auth(token))).json()
    assert (body["status"], body["read_by"]) == ("ready", "rules")
    assert "Python" in body["draft"]["skills"]


async def test_people_can_go_on_without_a_model(
    client: httpx.AsyncClient, make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    token = make_token(uuid.uuid4())
    document = (await upload(token)).json()

    body = (
        await client.post(
            f"/documents/{document['id']}/read", json={"method": "rules"}, headers=auth(token)
        )
    ).json()

    assert (body["status"], body["read_by"]) == ("ready", "rules")
    listed = (await client.get("/documents", headers=auth(token))).json()
    assert listed["reads_left_today"] == 5  # Rules cost nothing.


async def test_two_reads_at_once_ask_the_model_once(
    app: FastAPI,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    web: respx.MockRouter,
    upload: Upload,
) -> None:
    web.post(GROQ, name="groq").mock(return_value=model_reply(JUDE))
    user = uuid.uuid4()
    token = make_token(user)
    document = (await upload(token)).json()
    async with app.state.sessionmaker() as session:
        assert await service.claim(session, uuid.UUID(document["id"]), user)

    body = (
        await client.post(f"/documents/{document['id']}/read", json={}, headers=auth(token))
    ).json()

    assert body["status"] == "reading"
    assert not web["groq"].called


async def test_reads_are_limited_per_day(
    app: FastAPI,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    web: respx.MockRouter,
    upload: Upload,
) -> None:
    web.post(GROQ).mock(return_value=model_reply(JUDE))
    token = make_token(uuid.uuid4())
    document = (await upload(token)).json()
    address = f"/documents/{document['id']}/read"

    answers = [(await client.post(address, json={}, headers=auth(token))) for _ in range(6)]

    assert [answer.status_code for answer in answers] == [200] * 5 + [429]
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(DailyUsage.used)) == 5


def reviewed(draft: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """The review page's form, sent as it came."""
    basics = ("full_name", "headline", "city", "country", "summary", "links")
    return {
        "profile": {name: draft[name] for name in basics},
        "items": [
            {name: value for name, value in item.items() if name not in ("lines", "unsure")}
            for item in draft["items"]
        ],
        "skills": draft["skills"],
        "languages": draft["languages"],
        **changes,
    }


async def test_the_reviewed_draft_becomes_the_profile(
    client: httpx.AsyncClient, make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    web.post(GROQ).mock(return_value=model_reply(JUDE))
    token = make_token(uuid.uuid4())
    document = (await upload(token)).json()
    address = f"/documents/{document['id']}"
    draft = (await client.post(f"{address}/read", json={}, headers=auth(token))).json()["draft"]

    response = await client.post(f"{address}/apply", json=reviewed(draft), headers=auth(token))

    assert response.status_code == 200, response.text
    profile = (await client.get("/profile", headers=auth(token))).json()
    assert profile == response.json()
    assert profile["full_name"] == "Jude Okafor"
    assert profile["links"] == ["https://jokafor.dev"]
    kinds = [item["kind"] for item in profile["items"]]
    assert kinds.count("experience") == 2
    assert profile["skills"][0] == {
        "slug": "python",
        "name": "Python",
        "group": "Programming languages",
    }
    assert {"code": "ig", "level": "native"} in profile["languages"]
    assert (await client.get(address, headers=auth(token))).json()["applied_at"] is not None

    # A second CV replaces the first one's profile.
    fewer = reviewed(draft, items=[], skills=["SQL"], languages=[])
    replaced = (await client.post(f"{address}/apply", json=fewer, headers=auth(token))).json()
    assert (replaced["items"], replaced["languages"]) == ([], [])
    assert [skill["name"] for skill in replaced["skills"]] == ["SQL"]


async def test_interests_and_references_stay_with_us(
    client: httpx.AsyncClient, make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    file = docx.Document()
    for line in (
        "Jude Okafor", "Data Engineer", "Berlin, Germany", "Work experience",
        "Data Engineer, Stromwerk GmbH, 2022 to 2025",
        "I built the pipelines that tell the people in the control room how much power there is.",
        "Interests", "Long walks with a camera, and bread that takes two days to bake",
        "References", "Anna Virtanen, Head of Data, Stromwerk GmbH",
        "anna.virtanen@stromwerk.example",
    ):  # fmt: skip
        file.add_paragraph(line)
    file.save(data := BytesIO())
    nothing = {"experience": [], "education": [], "projects": [], "certificates": []}
    web.post(GROQ, name="groq").mock(return_value=model_reply(JUDE | nothing))
    token = make_token(uuid.uuid4())
    document = (await upload(token, data.getvalue(), "CV.docx")).json()
    address = f"/documents/{document['id']}"

    draft = (await client.post(f"{address}/read", json={}, headers=auth(token))).json()["draft"]

    interests, references = draft["own_sections"]
    assert interests["lines"] == ["Long walks with a camera, and bread that takes two days to bake"]
    anna = "Anna Virtanen, Head of Data, Stromwerk GmbH"
    assert references == {
        "heading": "References",
        "lines": [f"{anna}, anna.virtanen@stromwerk.example"],
        "spot": {"first": 9, "last": 11},
    }
    # The model read the rest.
    sent = web["groq"].calls.last.request.content.decode()
    assert "control room" in sent
    assert "bread" not in sent and "Virtanen" not in sent and "Head of Data" not in sent
    # The person sees all of it, beside the draft.
    assert document["lines"][9] == anna

    async def apply(**changes: Any) -> Any:
        form = reviewed(draft, languages=[], **changes)
        response = await client.post(f"{address}/apply", json=form, headers=auth(token))
        assert response.status_code == 200, response.text
        return response.json()["own_sections"]

    mine = {"heading": "References", "lines": ["Available on request"]}
    [saved] = await apply(own_sections=[mine])
    assert saved == mine | {"on_cv": True, "key": saved["key"]}
    # A page from before there were any doesn't take them away.
    assert await apply() == [saved]
    assert await apply(own_sections=[]) == []


async def test_a_new_cv_leaves_alone_what_is_kept_off(
    client: httpx.AsyncClient, make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    web.post(GROQ).mock(return_value=model_reply(JUDE))
    token = make_token(uuid.uuid4())
    address = f"/documents/{(await upload(token)).json()['id']}"
    draft = (await client.post(f"{address}/read", json={}, headers=auth(token))).json()["draft"]

    async def apply(**changes: Any) -> tuple[list[tuple[str, bool]], list[tuple[str, bool]]]:
        form = reviewed(draft, languages=[], **changes)
        answer = await client.post(f"{address}/apply", json=form, headers=auth(token))
        assert answer.status_code == 200, answer.text
        saved = answer.json()
        return (
            [(item["title"], item["on_cv"]) for item in saved["items"]],
            [(own["heading"], own["on_cv"]) for own in saved["own_sections"]],
        )

    old = {"kind": "project", "title": "Radio log", "highlights": ["Python"]}
    radios = {"heading": "Interests", "lines": ["Old radios"]}
    await apply(items=[old | {"on_cv": False}], own_sections=[radios | {"on_cv": False}])

    # The new one can't have it, so that says nothing.
    new = {"kind": "project", "title": "Tide table"}
    assert await apply(items=[new], own_sections=[]) == (
        [("Tide table", True), ("Radio log", False)],
        [("Interests", False)],
    )
    # Unless it does.
    assert await apply(items=[old], own_sections=[radios]) == (
        [("Radio log", True)],
        [("Interests", True)],
    )


async def test_a_review_with_mistakes_says_where_they_are(
    client: httpx.AsyncClient, make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    web.post(GROQ).mock(return_value=model_reply(JUDE))
    token = make_token(uuid.uuid4())
    document = (await upload(token)).json()
    address = f"/documents/{document['id']}"
    draft = (await client.post(f"{address}/read", json={}, headers=auth(token))).json()["draft"]
    form = reviewed(draft)
    form["items"][1] |= {"title": " ", "start_date": "soon"}
    form["languages"][0]["level"] = None

    response = await client.post(f"{address}/apply", json=form, headers=auth(token))

    assert response.status_code == 422
    paths = {field["path"] for field in response.json()["error"]["fields"]}
    assert paths == {"items.1.title", "items.1.start_date", "languages.0.level"}
    assert (await client.get("/profile", headers=auth(token))).json()["items"] == []


async def test_downloading_and_deleting(
    app: FastAPI,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    web: respx.MockRouter,
    upload: Upload,
) -> None:
    token = make_token(uuid.uuid4())
    document = (await upload(token, name="Jude Okafor (2026).pdf")).json()
    address = f"/documents/{document['id']}"

    link = (await client.get(f"{address}/file", headers=auth(token))).json()["url"]
    assert link == (
        f"{STORAGE}/object/sign/cvs/x?token=abc&download=Jude%20Okafor%20%282026%29.pdf"
    )
    assert json.loads(web["sign"].calls.last.request.content) == {"expiresIn": 60}

    assert (await client.delete(address, headers=auth(token))).status_code == 204
    assert web["delete"].called
    assert (await client.get(address, headers=auth(token))).status_code == 404
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Document)) == 0


async def test_a_file_that_cannot_be_deleted_stays_listed(
    client: httpx.AsyncClient, make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    token = make_token(uuid.uuid4())
    document = (await upload(token)).json()
    web["delete"].mock(return_value=httpx.Response(500, text="no"))

    response = await client.delete(f"/documents/{document['id']}", headers=auth(token))

    assert response.status_code == 502
    again = await client.get(f"/documents/{document['id']}", headers=auth(token))
    assert again.status_code == 200


async def test_other_people_cannot_reach_a_cv(
    client: httpx.AsyncClient, make_token: TokenFactory, web: respx.MockRouter, upload: Upload
) -> None:
    document = (await upload(make_token(uuid.uuid4()))).json()
    other = auth(make_token(uuid.uuid4(), email="other@example.com"))
    address = f"/documents/{document['id']}"

    assert (await client.get("/documents", headers=other)).json()["items"] == []
    assert (await client.get(address, headers=other)).status_code == 404
    assert (await client.post(f"{address}/read", json={}, headers=other)).status_code == 404
    empty = {"profile": {}, "items": [], "skills": [], "languages": []}
    assert (await client.post(f"{address}/apply", json=empty, headers=other)).status_code == 404
    assert (await client.get(f"{address}/file", headers=other)).status_code == 404
    assert (await client.delete(address, headers=other)).status_code == 404
    assert not web["delete"].called


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("C:\\Users\\me\\My CV.PDF", "My CV.pdf"),
        ("../../etc/passwd", "passwd.pdf"),
        ("", "CV.pdf"),
        ("a\nb.pdf", "ab.pdf"),
        ("x" * 300 + ".pdf", "x" * 150 + ".pdf"),
    ],
)
def test_file_names_are_tidied(name: str, expected: str) -> None:
    assert service.tidy_file_name(name, "pdf") == expected
