"""Certificates from upload to download, through the API, with Storage and the models faked."""

import io
import uuid
from collections.abc import Awaitable, Callable, Iterator
from typing import Any

import httpx
import pypdfium2 as pdfium
import pytest
import respx
from fastapi import FastAPI
from PIL import Image
from sqlalchemy import select

from landswell.attachments import service
from landswell.attachments.pages import look_through
from landswell.db.models import Attachment, DailyUsage, ModelCall
from landswell.profile.sample import write_sample
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.files_helpers import pdf_with, photo_of, snapshot_of
from tests.storage_helpers import Bucket

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

WORK = """\
Saunavuoro Oy
CERTIFICATE OF EMPLOYMENT
Mira Lind (131052-308T) has been employed by Saunavuoro Oy as a Software Developer
from 1 August 2024 to 31 May 2026.
Main duties: the booking service in Python, and deployments with Kubernetes.
Mira's work was excellent. She takes responsibility for what she builds and explains it well.
Tampere, 2 June 2026"""
# The rules can't tell what this is.
UNCLEAR = """\
Kelohonka Academy
Mira Lind
has been with us in the spring of 2025 and has shown what can be done with a small budget.
We looked at soil, water and light, and at what they do to a garden in Tampere.
Garden planning for small spaces, 40 hours
Tampere, 14 May 2025"""


@pytest.fixture
def web() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        router.post(GROQ, name="groq").mock(return_value=httpx.Response(500))
        router.post(CLOUDFLARE, name="cloudflare").mock(return_value=httpx.Response(500))
        yield router


@pytest.fixture
def bucket(web: respx.MockRouter) -> Bucket:
    return Bucket(web)


class Mira:
    """The made-up person of the demo, and what she asks the API."""

    def __init__(self, client: httpx.AsyncClient, app: FastAPI, user_id: uuid.UUID, token: str):
        self.client, self.app, self.id, self.token = client, app, user_id, token

    async def ask(self, method: str, path: str, **options: Any) -> httpx.Response:
        return await self.client.request(method, path, headers=auth(self.token), **options)

    async def add(self, *parts: bytes, name: str = "scan.pdf") -> httpx.Response:
        files = [("files", (name, part)) for part in parts]
        return await self.ask("POST", "/attachments", files=files, data={"file_name": name})

    async def added(self, *parts: bytes, name: str = "scan.pdf") -> dict[str, Any]:
        response = await self.add(*parts, name=name)
        assert response.status_code == 200, response.text
        return response.json()


NewMira = Callable[[], Awaitable[Mira]]


@pytest.fixture
def new_mira(client: httpx.AsyncClient, app: FastAPI, make_token: TokenFactory) -> NewMira:
    async def make() -> Mira:
        user_id = uuid.uuid4()
        async with app.state.sessionmaker() as session:
            await write_sample(session, user_id)
            await session.commit()
        return Mira(client, app, user_id, make_token(user_id))

    return make


@pytest.fixture
async def mira(new_mira: NewMira) -> Mira:
    return await new_mira()


def _code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


async def test_a_certificate_is_sorted_and_named(mira: Mira, bucket: Bucket) -> None:
    pdf = pdf_with(WORK)

    found = await mira.added(pdf, name="C:\\Scans\\doc 0017 (final).pdf")

    assert (found["kind"], found["title"], found["issuer"], found["issued_on"]) == (
        "work_certificate", "Software Developer", "Saunavuoro Oy", "2026-06-02",
    )  # fmt: skip
    assert found["label"] == "Work certificate, Saunavuoro"
    assert found["name"] == "Mira-Lind-Work-Certificate-Saunavuoro.pdf"
    assert found["file_name"] == "doc 0017 (final).pdf"
    assert (found["pages"], found["is_scan"], found["checked"]) == (1, False, False)
    # Anyone who gets it would see her identity code.
    assert found["shows"] == ["identity_code"]
    assert not found["was_there"]
    assert {fact["key"].partition(":")[0] for fact in found["facts"]} == {"dates", "quote", "skill"}
    # Her own token goes along, so that Storage's rules count for her.
    assert bucket.tokens == {mira.token}
    assert list(bucket.files.values()) == [pdf]
    assert next(iter(bucket.files)).startswith(f"{mira.id}/")

    listed = (await mira.ask("GET", "/attachments")).json()
    assert [item["name"] for item in listed["items"]] == [found["name"]]
    assert [item["offers"] for item in listed["items"]] == [len(found["facts"])]
    assert listed["bytes_used"] == len(pdf)


async def test_no_code_is_stored_with_the_text(mira: Mira, bucket: Bucket, app: FastAPI) -> None:
    await mira.added(pdf_with(WORK))

    async with app.state.sessionmaker() as session:
        attachment = (await session.scalars(select(Attachment))).one()

    assert "131052" not in attachment.plain_text
    assert "[identity code]" in attachment.plain_text


async def test_the_same_file_again(mira: Mira, bucket: Bucket) -> None:
    pdf = pdf_with(WORK)
    first = await mira.added(pdf)
    second = await mira.added(pdf, name="another name.pdf")

    assert second["id"] == first["id"]
    assert (second["was_there"], len(bucket.files)) == (True, 1)


async def test_photos_are_one_document(mira: Mira, bucket: Bucket) -> None:
    page = pdf_with(WORK)

    found = await mira.added(photo_of(page), photo_of(page, turned=True), name="degree.jpg")

    assert (found["pages"], found["is_scan"], found["is_read"]) == (2, True, True)
    # What stands on it counts more than what the file is called.
    assert (found["kind"], found["issuer"]) == ("work_certificate", "Saunavuoro Oy")
    assert found["shows"] == ["identity_code"]
    assert [spot["page"] for spot in found["found"]] == [0, 1]
    (stored,) = bucket.files.values()
    assert stored.startswith(b"%PDF-")


async def test_a_photo_that_lies_on_its_side(mira: Mira, bucket: Bucket) -> None:
    found = await mira.added(snapshot_of(pdf_with(WORK), lies=90), name="IMG_2031.jpg")

    assert found["label"] == "Work certificate, Saunavuoro"
    # It's stored the way people read it.
    (stored,) = bucket.files.values()
    assert look_through(stored).turns == (0,)


async def test_a_picture_without_words(mira: Mira, bucket: Bucket) -> None:
    blank = io.BytesIO()
    Image.new("RGB", (900, 1200), "white").save(blank, "JPEG")

    found = await mira.added(blank.getvalue(), name="Diploma.jpg")

    # Then only the file's name can tell.
    assert (found["is_scan"], found["is_read"], found["kind"]) == (True, False, "diploma")
    assert found["facts"] == []


async def test_files_we_cannot_take(mira: Mira, bucket: Bucket) -> None:
    for data, code in (
        (b"", "file_empty"),
        (b"%PDF-" + b"0" * 4_000_000, "file_too_large"),
        (b"PK\x03\x04 a Word file", "file_unreadable"),
        (b"just words", "file_unreadable"),
        (b"%PDF-1.7 and nothing else", "file_unreadable"),
    ):
        assert _code(await mira.add(data)) == (422, code)
    assert not bucket.files


async def test_storage_that_is_down(mira: Mira, bucket: Bucket) -> None:
    bucket.down = True

    assert _code(await mira.add(pdf_with(WORK))) == (502, "storage_unavailable")
    assert (await mira.ask("GET", "/attachments")).json()["items"] == []


async def test_there_is_only_so_much_room(
    mira: Mira, bucket: Bucket, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = pdf_with(WORK)
    await mira.added(first)
    monkeypatch.setattr(service, "MAX_BYTES", len(first) + 10)
    response = await mira.add(pdf_with("One more"))
    assert _code(response) == (409, "too_many_documents")

    monkeypatch.setattr(service, "MAX_BYTES", 40_000_000)
    monkeypatch.setattr(service, "MAX_ATTACHMENTS", 1)
    assert _code(await mira.add(pdf_with("One more"))) == (409, "too_many_documents")
    # The one that's there is no problem.
    assert (await mira.added(first))["was_there"]


async def test_a_large_scan_comes_through_their_folder(mira: Mira, bucket: Bucket) -> None:
    arrived = f"in-{uuid.uuid4()}.pdf"
    heavy = _scan(3)
    assert len(heavy) > service.HEAVY
    bucket.files[f"{mira.id}/{arrived}"] = heavy

    response = await mira.ask(
        "POST", "/attachments/arrived", json={"name": arrived, "file_name": "Diploma.pdf"}
    )

    found = response.json()
    assert response.status_code == 200, response.text
    assert (found["kind"], found["pages"], found["is_scan"]) == ("diploma", 3, True)
    # What came is gone, and what's kept is lighter.
    (kept,) = bucket.files.items()
    assert kept[0].startswith(f"{mira.id}/a-")
    assert len(kept[1]) < len(heavy) * 0.7
    assert found["size_bytes"] == len(kept[1])


async def test_what_arrives_can_only_be_their_own(mira: Mira, bucket: Bucket) -> None:
    for name in (f"../{uuid.uuid4()}/a.pdf", "a.pdf", f"in-{uuid.uuid4()}.pdf/../b"):
        response = await mira.ask("POST", "/attachments/arrived", json={"name": name})
        assert response.status_code == 422
    missing = {"name": f"in-{uuid.uuid4()}.pdf"}
    response = await mira.ask("POST", "/attachments/arrived", json=missing)
    assert _code(response) == (502, "storage_unavailable")


def _scan(pages: int) -> bytes:
    """Pages as an office scanner leaves them, far finer than anyone needs."""
    noise = Image.effect_noise((2480, 3508), 60).convert("RGB")
    out = io.BytesIO()
    noise.save(out, "JPEG", quality=60)
    file = io.BytesIO()
    with pdfium.PdfDocument.new() as document:
        for _ in range(pages):
            page = document.new_page(595, 842)
            image = pdfium.PdfImage.new(document)
            image.load_jpeg(io.BytesIO(out.getvalue()), inline=True)
            image.set_matrix(pdfium.PdfMatrix().scale(595, 842))
            page.insert_obj(image)
            page.gen_content()
        document.save(file)
    return file.getvalue()


# A model helps where the rules can't


async def test_a_model_sorts_what_the_rules_cannot(
    mira: Mira, bucket: Bucket, web: respx.MockRouter, app: FastAPI
) -> None:
    answer = {
        "kind": "certificate",
        "title": "Garden planning for small spaces",
        "issuer": "Kelohonka Academy",
    }
    web["groq"].mock(return_value=model_reply(answer))

    found = await mira.added(pdf_with(UNCLEAR))

    assert (found["kind"], found["title"], found["issuer"]) == tuple(answer.values())
    assert found["read_by"] == "gpt-oss-20b on Groq"
    asked = web["groq"].calls.last.request.content.decode()
    # The model needn't know who it is.
    assert "[name]" in asked
    assert "Lind" not in asked
    async with app.state.sessionmaker() as session:
        call = (await session.scalars(select(ModelCall))).one()
    assert (call.purpose, call.user_id) == ("read_attachment", mira.id)


async def test_a_model_may_only_copy(mira: Mira, bucket: Bucket, web: respx.MockRouter) -> None:
    web["groq"].mock(
        return_value=model_reply(
            {"kind": "certificate", "title": "Master Gardener", "issuer": "Kelohonka Academy"}
        )
    )

    found = await mira.added(pdf_with(UNCLEAR))

    assert found["kind"] == "certificate"
    assert found["title"] != "Master Gardener"
    assert found["issuer"] == "Kelohonka Academy"


@pytest.mark.parametrize(
    "text",
    [
        f"{UNCLEAR}\nPersonal identity code 131052-308T",
        "To whom it may concern\nI was Mira's teacher, and I'm happy to recommend her for any "
        "work with gardens.\nKind regards,\nHelena Ruusuvirta",
        WORK.replace(" (131052-308T)", ""),
        None,
    ],
    ids=["identity code", "reference letter", "the rules are enough", "scan"],
)
async def test_what_no_model_sees(
    mira: Mira, bucket: Bucket, web: respx.MockRouter, text: str | None
) -> None:
    found = await mira.added(pdf_with(text) if text else photo_of(pdf_with(UNCLEAR)))

    assert found["read_by"] is None
    assert not web["groq"].called
    assert not web["cloudflare"].called


async def test_it_works_without_the_models(mira: Mira, bucket: Bucket) -> None:
    found = await mira.added(pdf_with(UNCLEAR), name="Garden course certificate.pdf")

    assert (found["kind"], found["read_by"]) == ("certificate", None)


# What it is, in their words


async def test_they_say_what_it_is(mira: Mira, bucket: Bucket) -> None:
    scan = await mira.added(photo_of(pdf_with("words")), name="IMG_2031.jpg")
    assert (scan["kind"], scan["label"]) == ("other", "Document")

    said = {
        "kind": "certificate",
        "title": " Garden planning ",
        "issuer": "",
        "issued_on": "2025-05",
    }
    response = await mira.ask("PUT", f"/attachments/{scan['id']}", json=said)

    found = response.json()
    assert (found["title"], found["issuer"]) == ("Garden planning", None)
    assert found["issued_on"] == "2025-05"
    assert found["checked"]
    assert found["name"] == "Mira-Lind-Certificate-Garden-Planning.pdf"
    assert [fact["key"] for fact in found["facts"]] == ["item"]
    wrong = said | {"issued_on": "2025-13"}
    assert (await mira.ask("PUT", f"/attachments/{scan['id']}", json=wrong)).status_code == 422


# What it can add to the profile


async def test_facts_count_after_a_yes(mira: Mira, bucket: Bucket) -> None:
    found = await mira.added(pdf_with(WORK))
    keys = {fact["key"].partition(":")[0]: fact["key"] for fact in found["facts"]}
    before = (await mira.ask("GET", "/profile")).json()
    assert sum(item["is_current"] for item in before["items"]) == 1

    path = f"/attachments/{found['id']}/facts"
    left = (await mira.ask("POST", path, json={"take": list(keys.values())})).json()

    assert left["facts"] == []
    after = (await mira.ask("GET", "/profile")).json()
    job = next(item for item in after["items"] if item["title"] == "Software Developer")
    assert (job["end_date"], job["is_current"]) == ("2026-05", False)
    story = after["stories"][-1]
    assert story["topic"] == "feedback"
    assert story["text"].startswith('Work certificate, Saunavuoro Oy: "She takes')
    assert "Kubernetes" in [skill["name"] for skill in after["skills"]]
    assert len(after["items"]) == len(before["items"])
    # Nothing's left to say yes to.
    again = await mira.ask("POST", path, json={"take": [keys["dates"]]})
    assert _code(again) == (409, "changed")


async def test_a_no_can_be_taken_back(mira: Mira, bucket: Bucket) -> None:
    found = await mira.added(pdf_with(WORK))
    path, key = f"/attachments/{found['id']}/facts", "skill:kubernetes"

    dropped = (await mira.ask("POST", path, json={"drop": [key]})).json()
    back = (await mira.ask("POST", path, json={"bring_back": [key]})).json()

    assert key not in [fact["key"] for fact in dropped["facts"]]
    assert key in [fact["key"] for fact in back["facts"]]


async def test_a_new_job_goes_where_it_belongs(mira: Mira, bucket: Bucket) -> None:
    text = (
        "Dhanshiri Technologies Ltd.\nCERTIFICATE OF EMPLOYMENT\nMira Lind worked with us as an "
        "Associate Engineer from 1 June 2024 to 31 July 2024.\nDhaka, 5 August 2024"
    )
    found = await mira.added(pdf_with(text))

    await mira.ask("POST", f"/attachments/{found['id']}/facts", json={"take": ["item"]})

    items = (await mira.ask("GET", "/profile")).json()["items"]
    jobs = [item["title"] for item in items if item["kind"] == "experience"]
    assert jobs == ["Software Developer", "Associate Engineer", "Teaching Assistant"]


# What nobody needs to see


async def test_bars_over_what_is_private(mira: Mira, bucket: Bucket) -> None:
    pdf = pdf_with(WORK)
    found = await mira.added(pdf)
    path = f"/attachments/{found['id']}"
    (spot,) = found["found"]
    bar = {name: spot[name] for name in ("page", "left", "top", "right", "bottom")}

    covered = (await mira.ask("PUT", f"{path}/bars", json={"bars": [bar]})).json()

    assert (covered["covered"], covered["shows"]) == (True, [])
    assert covered["bars"] == [spot]
    file = await mira.ask("GET", f"{path}/file")
    assert file.headers["Content-Disposition"] == (
        "attachment; filename*=UTF-8''Mira-Lind-Work-Certificate-Saunavuoro.pdf"
    )
    left = look_through(file.content)
    assert (left.is_scan, left.private) == (True, ())
    assert "131052" not in left.text
    assert covered["size_bytes"] == len(file.content)
    # What's stored is still the file that came.
    assert list(bucket.files.values()) == [pdf]

    without = (await mira.ask("PUT", f"{path}/bars", json={"bars": []})).json()
    assert (without["covered"], without["shows"]) == (False, ["identity_code"])
    assert (await mira.ask("GET", f"{path}/file")).content == pdf


async def test_bars_that_make_no_sense(mira: Mira, bucket: Bucket) -> None:
    found = await mira.added(pdf_with(WORK))
    good = {"page": 0, "left": 0.1, "top": 0.1, "right": 0.2, "bottom": 0.2}

    for wrong in ({"page": 1}, {"right": 0.05}, {"bottom": 1.2}):
        body = {"bars": [good | wrong]}
        response = await mira.ask("PUT", f"/attachments/{found['id']}/bars", json=body)
        assert response.status_code == 422


async def test_pages_to_look_at(mira: Mira, bucket: Bucket) -> None:
    found = await mira.added(pdf_with(WORK, "Second page"))
    path = f"/attachments/{found['id']}/pages"

    page = await mira.ask("GET", f"{path}/2")
    small = await mira.ask("GET", f"{path}/1?small=true")

    assert page.headers["Content-Type"] == "image/jpeg"
    assert Image.open(io.BytesIO(page.content)).width == 1240
    assert Image.open(io.BytesIO(small.content)).width == 240
    for number in (0, 3):
        assert _code(await mira.ask("GET", f"{path}/{number}")) == (404, "not_found")


# Whose it is


async def test_nobody_else_gets_to_it(new_mira: NewMira, bucket: Bucket) -> None:
    owner, other = await new_mira(), await new_mira()
    found = await owner.added(pdf_with(WORK))
    path = f"/attachments/{found['id']}"
    said = {"kind": "other"}

    for response in (
        await other.ask("GET", path),
        await other.ask("GET", f"{path}/file"),
        await other.ask("GET", f"{path}/pages/1"),
        await other.ask("PUT", path, json=said),
        await other.ask("PUT", f"{path}/bars", json={"bars": []}),
        await other.ask("POST", f"{path}/facts", json={}),
        await other.ask("DELETE", path),
    ):
        assert _code(response) == (404, "not_found")
    assert (await other.ask("GET", "/attachments")).json()["items"] == []


async def test_deleting_takes_the_file_along(mira: Mira, bucket: Bucket) -> None:
    found = await mira.added(pdf_with(WORK))

    response = await mira.ask("DELETE", f"/attachments/{found['id']}")

    assert response.status_code == 204
    assert not bucket.files
    assert _code(await mira.ask("GET", f"/attachments/{found['id']}")) == (404, "not_found")


async def test_a_day_has_an_end(mira: Mira, bucket: Bucket, app: FastAPI) -> None:
    await mira.added(pdf_with(WORK))
    async with app.state.sessionmaker() as session:
        usage = (await session.scalars(select(DailyUsage))).one()
        usage.used = 40
        await session.commit()

    assert _code(await mira.add(pdf_with("Another"))) == (429, "daily_limit")
