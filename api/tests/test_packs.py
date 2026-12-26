"""What an ad asks for, what we'd send, and all of it in one file."""

import io
import uuid
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pypdfium2 as pdfium
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import select, update

from landswell.attachments.advice import (
    Job,
    Said,
    missing,
    sorted_out,
    to_take_along,
    warnings,
)
from landswell.attachments.asked import Asked, asked_in
from landswell.attachments.pages import look_through
from landswell.db.models import Attachment, JobRequirements, Profile
from landswell.db.models import Job as JobRow
from landswell.documents.extract import extract, pdfium_lock
from tests.agent_helpers import Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ
from tests.files_helpers import pdf_with
from tests.letter_helpers import Letters, code
from tests.storage_helpers import Bucket

FINNISH, GERMAN = Job(["FI"], "en"), Job(["DE"], "de")


def _asked(ad: str) -> list[str]:
    return [ask.what for ask in asked_in(ad).documents]


# What an ad asks for


@pytest.mark.parametrize(
    ("ad", "documents"),
    [
        ("Send us your CV and a cover letter by 8 January.", ["cv", "letter"]),
        ("Please attach your CV, transcript of records and two references.",
         ["cv", "transcript", "reference"]),
        ("Your application should include a CV, a copy of your degree certificate and letters of "
         "recommendation.", ["cv", "diploma", "reference"]),
        ("Apply with your resume and a link to your portfolio.", ["cv", "work_sample"]),
        ("A portfolio that shows how you think.", ["work_sample"]),
        ("Lähetä hakemuskirje, ansioluettelo ja opintosuoritusote.",
         ["cv", "letter", "transcript"]),
        ("Liitä hakemukseesi CV ja kopiot työtodistuksista.", ["cv", "work_certificate"]),
        ("Skicka in ditt personliga brev och CV samt betyg och intyg.",
         ["cv", "letter", "certificate"]),
        ("Bitte sende uns deine Bewerbung mit Lebenslauf, Anschreiben und Zeugnissen.",
         ["cv", "letter", "certificate"]),
        ("Bifoga gärna arbetsprov.", ["work_sample"]),
    ],
)  # fmt: skip
def test_what_ads_ask_for(ad: str, documents: list[str]) -> None:
    assert _asked(f"We build bakery software.\n{ad}\nWelcome!") == documents


@pytest.mark.parametrize(
    "sentence",
    [
        "You own a portfolio of products and apply data to grow it.",
        "Manage certificates and secrets for the application.",
        "Give clear recommendations to the application teams.",
        "We offer trainings and certifications that you can apply for.",
        "Raise the attach rate of our product portfolio.",
        "We do background and reference checks before you apply your signature.",
        "Every bug has a number attached to it.",
        "Experience with resuming long jobs.",
    ],
)
def test_the_same_words_about_something_else(sentence: str) -> None:
    assert _asked(sentence) == []


def test_where_it_says_so() -> None:
    asked = asked_in(
        "We're Hiillos Data.\n- Send your CV as one PDF. If you like, add a cover letter.\n"
        "Please write your application in English."
    )

    cv, letter = asked.documents
    assert (cv.line, cv.optional) == ("Send your CV as one PDF.", False)
    # "If you like" is about the letter.
    assert letter.optional
    both = asked_in("Send us your CV and, if you like, a cover letter. You can add references.")
    assert [(ask.what, ask.optional) for ask in both.documents] == [
        ("cv", False), ("letter", True), ("reference", True),
    ]  # fmt: skip
    assert asked.one_file == "Send your CV as one PDF."
    assert (asked.written, asked.written_line) == (
        "en", "Please write your application in English.",
    )  # fmt: skip


@pytest.mark.parametrize(
    "sentence",
    [
        "Send your CV. No cover letter needed!",
        "You don't need a cover letter to apply.",
        "Answer three questions instead of a cover letter.",
        "Send your CV; a cover letter is not required.",
        "Lähetä CV. Emme tarvitse erillistä hakemuskirjettä.",
        "Ein Anschreiben ist nicht nötig, sende uns deinen Lebenslauf.",
    ],
)
def test_ads_that_can_do_without_a_letter(sentence: str) -> None:
    asked = asked_in(sentence)

    assert asked.no_letter
    assert asked.ask_for("letter") is None


def test_either_language_is_their_choice() -> None:
    assert asked_in("Send your application in Finnish or in English.").written is None
    assert asked_in("Lähetä hakemuksesi suomeksi.").written == "fi"


# What we'd send


def _paper(kind: str, title: str = "", issued_on: str = "2024", **more: Any) -> Attachment:
    values = {"issuer": None, "plain_text": "", "pages": 1, "size_bytes": 200_000, "signed": False}
    return Attachment(
        id=uuid.uuid4(), kind=kind, title=title, issued_on=issued_on, **(values | more)
    )


def _sent(told: list[Said]) -> list[str | None]:
    return [said.paper.title for said in told if said.suggested]


def test_usually_a_letter_and_a_cv_are_enough() -> None:
    told = sorted_out(
        asked_in("Send your CV."),
        FINNISH,
        [_paper("work_sample", "Bus times"), _paper("diploma", "MSc"), _paper("other")],
    )

    assert _sent(told) == []
    assert [said.why for said in told] == [
        "The ad doesn't ask for it. Have it with you at the interview.",
        "The ad doesn't ask for it. A link on your CV does the same.",
        "Say what it is, and we can tell whether it helps.",
    ]


def test_what_the_ad_asks_for_goes_along() -> None:
    papers = [
        _paper("transcript", "older", "2021"),
        _paper("transcript", "newer", "2024"),
        _paper("certificate", "course"),
    ]

    told = sorted_out(asked_in("Attach your CV and transcripts."), FINNISH, papers)

    assert [(said.paper.title, said.suggested) for said in told] == [
        ("newer", True), ("older", False), ("course", False),
    ]  # fmt: skip
    assert told[0].why == "The ad asks for it."


def test_what_is_usual_in_germany() -> None:
    papers = [
        *(_paper("work_certificate", f"job {year}", str(year)) for year in range(2015, 2019)),
        _paper("diploma", "BSc Physics", "2025"),
        _paper("diploma", "MSc Physics", "2014"),
        _paper("certificate", "course", "2026"),
    ]

    told = sorted_out(Asked(), GERMAN, papers)

    # The newest three, and the higher degree although it's older.
    assert _sent(told) == ["job 2018", "job 2017", "job 2016", "MSc Physics"]
    assert told[0].why == "Employers in Germany expect it."
    # A Finnish employer with an office in Berlin does it the Finnish way.
    assert _sent(sorted_out(Asked(), Job(["FI", "DE"], "en"), papers)) == []


def test_what_proves_a_must_have() -> None:
    finnish = _paper("language", "YKI, Finnish")
    english = _paper("language", "IELTS")
    aws = _paper("certificate", "AWS Certified Developer")
    job = Job(
        ["FI"],
        "en",
        must=[{"text": "An AWS certification"}, {"text": "Three years of Python"}],
        languages=[{"code": "fi", "need": "required"}, {"code": "en", "need": "required"}],
    )

    told = sorted_out(Asked(), job, [finnish, english, aws])

    assert _sent(told) == ["YKI, Finnish", "AWS Certified Developer"]
    assert "The ad asks for Finnish, and this shows yours." in [said.why for said in told]
    without = Job(["FI"], "en", must=[{"text": "Experience with AWS"}])
    assert _sent(sorted_out(Asked(), without, [aws])) == []


def test_what_is_missing() -> None:
    asked = asked_in(
        "Attach a transcript, a link to your portfolio and references to your application."
    )

    def named(**more: Any) -> dict[str, bool]:
        values = {"in_finland": True, "links": [], "headings": []} | more
        return {each.what: each.optional for each in missing(asked, [], **values)}

    assert named() == {"work_sample": False, "transcript": False, "reference": False}
    # Their CV can answer two of these.
    answered = named(links=["https://mira.example"], headings=["References"])
    assert answered == {"work_sample": True, "transcript": False, "reference": True}
    (transcript,) = missing(
        asked, [_paper("work_sample"), _paper("reference")], in_finland=True, links=[], headings=[]
    )
    assert "opintopolku.fi" in transcript.how


def test_what_to_look_at_before_it_goes_out() -> None:
    long = _paper("work_sample", "Thesis", pages=80, size_bytes=6_200_000)
    signed = _paper("diploma", "MSc", issuer=None, signed=True)

    assert warnings([_paper("diploma")], one_file=True) == []
    assert warnings([long], one_file=False) == [
        "The attachments have 80 pages. Ten are enough for most people who read them.",
        "Together they have 6.2 MB. Many forms and mailboxes stop at 5 MB.",
    ]
    assert warnings([signed], one_file=False) == []
    assert "Degree certificate, MSc has a digital signature" in warnings([signed], one_file=True)[0]


def test_what_to_have_at_the_interview() -> None:
    jobs = [_paper("work_certificate", f"Certificate {at}", str(at)) for at in range(2018, 2023)]
    papers = [
        _paper("work_sample", "Bus times on a map"),
        _paper("other", "scan_0021"),
        *jobs,
        _paper("diploma", "Bachelor of Science", "2020"),
        _paper("diploma", "Master of Science", "2022"),
        _paper("reference", "Reference letter"),
    ]
    assert [paper.title for paper in to_take_along(papers)] == [
        "Certificate 2022", "Certificate 2021", "Certificate 2020", "Master of Science",
        "Reference letter", "Bus times on a map",
    ]  # fmt: skip


# The pack itself

JOB = Opening("Data Engineer", ("Python",), "Helsinki, Finland")
LETTER = "Dear Acme team,\n\nI built pipelines in Python and Spark.\n\nKind regards,\nTest Person"
TRANSCRIPT = """\
Kelohonka University
TRANSCRIPT OF RECORDS
Test Person
Course Credits Grade
Databases 5 ECTS 5
Helsinki, 1 June 2024"""


@pytest.fixture
def bucket() -> Iterator[Bucket]:
    with respx.mock(assert_all_called=False) as router:
        router.post(GROQ).mock(return_value=httpx.Response(500))
        router.post(CLOUDFLARE).mock(return_value=httpx.Response(500))
        yield Bucket(router)


class Desk(Letters):
    async def add(self, *lines: str) -> Any:
        response = await self._client.post(
            "/attachments",
            files=[("files", ("scan.pdf", pdf_with(*lines)))],
            headers=self._headers,
        )
        assert response.status_code == 200, response.text
        return response.json()

    async def pack(self) -> Any:
        return await self.done("GET", f"/applications/{self.application}/pack")

    async def pick(self, **parts: Any) -> Any:
        values = {"letter": True, "cv": True, "attachments": []} | parts
        return await self.done("PUT", f"/applications/{self.application}/pack", **values)

    async def file(self, format: str, only: str | None = None) -> httpx.Response:
        path = f"/applications/{self.application}/pack/{format}"
        return await self.ask("GET", f"{path}?only={only}" if only else path)


@pytest.fixture
async def desk(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory, db: None, bucket: Bucket
) -> Desk:
    user_id = uuid.uuid4()
    ids = await set_up(app, user_id, JOB)
    desk = Desk(client, auth(make_token(user_id=user_id)))
    desk.application = (await desk.done("PUT", f"/jobs/{ids[JOB]}/saved"))["id"]
    return desk


async def _ad(app: FastAPI, text: str, **requirements: Any) -> None:
    async with app.state.sessionmaker() as session:
        await session.execute(update(JobRow).values(description_text=text))
        if requirements:
            await session.execute(update(JobRequirements).values(**requirements))
        await session.commit()


def _chosen(pack: Any) -> list[str]:
    return [part["label"] for part in pack["parts"] if part["chosen"]]


@pytest.mark.db
async def test_a_pack_for_a_job(desk: Desk, app: FastAPI) -> None:
    await _ad(app, "Attach your CV, a cover letter and a transcript of records.")
    empty = await desk.pack()
    assert [ask["what"] for ask in empty["asked"]] == ["cv", "letter", "transcript"]
    assert [each["what"] for each in empty["missing"]] == ["transcript"]
    assert [ask["is_there"] for ask in empty["asked"]] == [True, True, False]
    letter = empty["parts"][0]
    assert (letter["ready"], letter["why"]) == (False, "There's none for this job yet.")

    await desk.add(TRANSCRIPT)
    draft = await desk.own(LETTER)
    assert (await desk.pack())["parts"][0]["why"] == "Approve it, and it comes along."
    await desk.done("POST", f"/texts/{draft['id']}/approve")
    pack = await desk.pack()

    assert not pack["missing"]
    assert [part["name"] for part in pack["parts"]] == [
        "Test-Person-Cover-Letter-Acme.pdf",
        "Test-Person-CV-Acme.pdf",
        "Test-Person-Transcript-of-Records-Kelohonka-University.pdf",
    ]
    assert _chosen(pack) == ["Cover letter", "CV", "Transcript of records, Kelohonka University"]
    assert (pack["is_theirs"], pack["name"]) == (False, "Test-Person-Application-Acme")


@pytest.mark.db
async def test_all_of_it_in_one_file(desk: Desk, app: FastAPI) -> None:
    await _ad(app, "Attach your CV and a transcript of records.")
    await desk.add(TRANSCRIPT)
    letter = await desk.own(LETTER)
    await desk.done("POST", f"/texts/{letter['id']}/approve")

    together, folder = await desk.file("pdf"), await desk.file("zip")

    assert together.headers["Content-Disposition"].endswith("''Test-Person-Application-Acme.pdf")
    read = extract(together.content)
    assert read.pages == 3
    first, second, third = (read.text.index(word) for word in ("Dear Acme", "Work exp", "TRANSCR"))
    assert first < second < third
    with pdfium_lock, pdfium.PdfDocument(together.content) as both:
        assert both.get_metadata_value("Title") == "Test Person, application, Acme"
    assert folder.headers["Content-Type"] == "application/zip"
    assert folder.headers["Content-Disposition"].endswith("''Test-Person-Application-Acme.zip")
    with zipfile.ZipFile(io.BytesIO(folder.content)) as files:
        assert files.namelist() == [
            "Test-Person-Cover-Letter-Acme.pdf",
            "Test-Person-CV-Acme.pdf",
            "Test-Person-Transcript-of-Records-Kelohonka-University.pdf",
        ]
        assert "Databases" in look_through(files.read(files.namelist()[2])).text


@pytest.mark.db
async def test_all_of_it_on_paper(desk: Desk) -> None:
    async def meet(**interview: Any) -> Any:
        path = f"/applications/{desk.application}/interviews"
        day = (datetime.now(UTC).date() + timedelta(days=3)).isoformat()
        body = {"name": "Interview", "on": day, "at": "13:00"} | interview
        for each in (await desk.done("GET", f"/applications/{desk.application}"))["interviews"]:
            await desk.done("DELETE", f"/interviews/{each['id']}")
        assert (await desk.ask("POST", path, **body)).status_code == 201
        found = await desk.done("GET", f"/applications/{desk.application}/preparation")
        return found["take_along"]

    paper = await desk.add(TRANSCRIPT)
    label = "Transcript of records, Kelohonka University"
    assert await meet(kind="video", place="https://meet.example/abc") is None
    assert await meet(kind="phone", place="They call me") is None
    along = [{"id": paper["id"], "label": label, "pages": 1}]
    assert await meet(kind="on_site") == along
    # An address and nothing about a call.
    assert await meet(place="Depot 4, Tampere", notes="Ask for Petra at the door") == along

    letter = await desk.own(LETTER)
    await desk.done("POST", f"/texts/{letter['id']}/approve")
    path = f"/applications/{desk.application}/preparation"
    day = " ".join(extract((await desk.ask("GET", f"{path}/pdf")).content).text.split())
    assert "Depot 4, Tampere" in day and f"Ask for Petra at the door {label}" in day
    printed = await desk.ask("GET", f"{path}/papers")
    assert "Interview-Papers-Acme-" in printed.headers["Content-Disposition"]
    read = extract(printed.content)
    assert read.pages == 4
    said = [read.text.index(each) for each in ("Depot 4", "Dear Acme", "Work exp", "TRANSCR")]
    assert said == sorted(said)


@pytest.mark.db
async def test_they_pick_the_parts(desk: Desk, app: FastAPI) -> None:
    await _ad(app, "Attach your CV and a transcript of records.")
    transcript = await desk.add(TRANSCRIPT)
    course = await desk.add("Kelohonka Academy\nCertificate of completion\nGarden planning")

    picked = await desk.pick(letter=False, attachments=[course["id"], str(uuid.uuid4())])

    assert picked["is_theirs"]
    assert _chosen(picked) == ["CV", "Certificate, Garden planning"]
    # What we'd do still stands there.
    suggested = [part["key"] for part in picked["parts"] if part["suggested"]]
    assert suggested == ["letter", "cv", transcript["id"]]

    alone = await desk.pick(letter=False, cv=False)
    assert _chosen(alone) == []
    assert code(await desk.file("pdf")) == (409, "nothing_to_send")
    only_cv = await desk.pick(letter=False)
    assert _chosen(only_cv) == ["CV"]
    assert (await desk.file("pdf")).headers["Content-Disposition"].endswith("CV-Acme.pdf")

    # Each of them can be had by itself, picked or not.
    by_itself = await desk.file("pdf", only=course["id"])
    assert by_itself.headers["Content-Disposition"].endswith("Certificate-Garden-Planning.pdf")
    assert code(await desk.file("pdf", only="letter")) == (409, "nothing_to_send")
    assert code(await desk.file("pdf", only=str(uuid.uuid4()))) == (409, "nothing_to_send")

    back = await desk.done("DELETE", f"/applications/{desk.application}/pack")
    assert not back["is_theirs"]
    assert _chosen(back) == ["Cover letter", "CV", "Transcript of records, Kelohonka University"]


@pytest.mark.db
async def test_a_document_that_is_deleted_leaves_the_pack(desk: Desk) -> None:
    transcript = await desk.add(TRANSCRIPT)
    await desk.pick(attachments=[transcript["id"]])

    await desk.ask("DELETE", f"/attachments/{transcript['id']}")

    assert _chosen(await desk.pack()) == ["Cover letter", "CV"]


@pytest.mark.db
async def test_a_letter_in_another_language(desk: Desk, app: FastAPI) -> None:
    await _ad(app, "Send your application in English. No cover letter needed.")
    letter = await desk.own(
        "Hei,\n\nolen rakentanut dataputkia Pythonilla ja Sparkilla kahden vuoden ajan, ja haluan "
        "tehdä sitä teillä.\n\nYstävällisin terveisin\nTest Person"
    )
    await desk.done("POST", f"/texts/{letter['id']}/approve")

    pack = await desk.pack()

    assert pack["notes"] == ["The ad wants everything in English, and your letter is in Finnish."]
    assert pack["parts"][0]["why"] == "The ad says it can do without one."
    assert _chosen(pack) == ["CV"]
    assert pack["written_line"] == "Send your application in English."


@pytest.mark.db
async def test_what_a_document_shows(desk: Desk, app: FastAPI) -> None:
    transcript = await desk.add(f"{TRANSCRIPT}\nPersonal identity code 131052-308T")

    (part,) = [each for each in (await desk.pack())["parts"] if each["key"] == transcript["id"]]

    assert part["shows"] == ["identity_code"]
    assert (part["pages"], part["size_bytes"]) == (1, transcript["size_bytes"])


@pytest.mark.db
async def test_nobody_sees_the_pack_of_someone_else(
    desk: Desk, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    other = Desk(client, auth(make_token(user_id=uuid.uuid4())))
    path = f"/applications/{desk.application}/pack"

    for method, where in (("GET", path), ("DELETE", path), ("GET", f"{path}/pdf")):
        assert code(await other.ask(method, where)) == (404, "not_found")


@pytest.mark.db
async def test_choosing_changes_no_score(desk: Desk, app: FastAPI) -> None:
    async def changed() -> datetime:
        async with app.state.sessionmaker() as session:
            return (await session.scalars(select(Profile.updated_at))).one()

    before = await changed()
    await desk.pick(letter=False)

    assert await changed() == before <= datetime.now(UTC)
