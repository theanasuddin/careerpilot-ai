"""What someone's CV and letters look like, in the API: choosing, previews and files."""

import base64
import uuid
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from urllib.parse import unquote

import docx
import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from landswell.db.models import DailyUsage, Document, Job, Preferences, Profile, ProfileItem
from landswell.db.usage import DAILY_LIMITS
from landswell.documents.extract import extract
from landswell.typeset import fit
from landswell.typeset.engine import LatexFailed
from tests.agent_helpers import Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.letter_helpers import Letters, code

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

JOB = Opening("Data Engineer", ("Python",), "Helsinki, Finland")
LETTER = """\
Dear Acme team,

I built pipelines in Python and Spark. \U0001f680

Kind regards,
Test Person"""


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


class Desk(Letters):
    """Someone's documents, as their browser sees them."""

    async def choose(self, **choices: Any) -> Any:
        return await self.done("PUT", "/design", **choices)

    async def preview(self, show: str = "cv", choices: Any = None, **body: Any) -> Any:
        return await self.done("POST", "/design/preview", choices=choices or {}, show=show, **body)

    async def text_of(self, path: str) -> str:
        response = await self.ask("GET", path)
        assert response.status_code == 200, response.text
        return extract(response.content).text


@pytest.fixture
async def desk(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID
) -> Desk:
    ids = await set_up(app, user_id, JOB)
    desk = Desk(client, auth(make_token(user_id=user_id)))
    desk.application = (await desk.done("PUT", f"/jobs/{ids[JOB]}/saved"))["id"]
    return desk


async def test_choosing_a_design(desk: Desk, app: FastAPI) -> None:
    async def changed() -> Any:
        async with app.state.sessionmaker() as session:
            return await session.scalar(select(Preferences.updated_at))

    now = await desk.done("GET", "/design")
    assert now["choices"]["style"] == "classic" and now["choices"]["typeface"] is None
    assert now["styles"]["shoreline"]["typeface"] == "inter"
    assert now["typefaces"]["inter"] == {"size": 9.5, "small_caps": False}
    assert now["colours"]["red"] == "D41F1F"
    assert now["parts"] == ["skills", "experience", "education", "languages"]
    assert now["usual_order"][:3] == ["skills", "experience", "project"]
    before = await changed()

    mine = await desk.choose(style="shoreline", colour="blue", size=1)
    assert (mine["style"], mine["colour"], mine["typeface"]) == ("shoreline", "blue", None)
    assert (await desk.done("GET", "/design"))["choices"] == mine
    # Saving it again without a colour gives back the style's own.
    assert (await desk.choose(style="shoreline"))["colour"] is None
    # No score depends on any of this.
    assert await changed() == before
    assert code(await desk.ask("PUT", "/design", style="fancy")) == (422, "invalid_input")


async def test_a_preview_of_their_own(desk: Desk) -> None:
    seen = await desk.preview(choices={"style": "plain", "size": 2})
    [page] = seen.pop("pages")
    assert base64.b64decode(page).startswith(b"\x89PNG")
    assert seen == {
        "size": 11, "tighter": False, "fits": True, "crowded": False, "advice": None,
        "nearly_empty": False, "left_out": [], "odd_headings": [], "title": "Test Person, CV",
        "application": None, "example": False,
    }  # fmt: skip
    # Looking doesn't save anything.
    assert (await desk.done("GET", "/design"))["choices"]["style"] == "classic"

    # The CV for a job, and nobody else's.
    seen = await desk.preview(application=desk.application)
    assert (seen["title"], seen["example"]) == ("Test Person, CV, Acme", False)
    assert seen["application"] == desk.application
    other = await desk.ask(
        "POST", "/design/preview", choices={}, show="cv", application=str(uuid.uuid4())
    )
    assert code(other) == (404, "not_found")

    # Without a letter of theirs it's the made-up person's.
    seen = await desk.preview("letter")
    assert (seen["example"], seen["application"]) == (True, None)
    await desk.own(LETTER)
    seen = await desk.preview("letter")
    assert (seen["example"], seen["left_out"]) == (False, ["\U0001f680"])
    assert seen["application"] == desk.application
    assert (await desk.preview("letter", application=desk.application))["example"] is False


async def test_what_could_go(desk: Desk, app: FastAPI, user_id: uuid.UUID) -> None:
    points = [f"Did thing number {part} by hand and wrote down how it went" for part in range(14)]
    projects = [
        {"title": f"Weather station {year}", "end_date": str(year), "highlights": points}
        for year in range(2009, 2015)
    ]
    await desk.done("PUT", "/profile/items/project", items=projects)
    referees = {"heading": "References", "lines": ["Available on request"]}
    await desk.done("PUT", "/profile/sections", sections=[referees])
    one_page = {"pages": 1}
    before = await desk.preview(choices=one_page)
    assert (before["fits"], before["crowded"], len(before["pages"])) == (False, True, 2)
    # The CV for one job has suggestions of its own.
    for_a_job = await desk.preview(choices=one_page, application=desk.application)
    assert for_a_job["crowded"] is False

    found = await desk.done("POST", "/design/shorter", **one_page)
    assert found["pages"] == 1
    pieces = {piece["key"]: piece for piece in (await desk.done("GET", "/design"))["pieces"]}
    # The oldest first, and only as many as it takes. The line about references is in nobody's way.
    names = [pieces[each["key"]]["name"] for each in found["spare"]]
    assert names == [f"Weather station {year}" for year in range(2009, 2009 + len(names))]
    assert {each["why"] for each in found["spare"]} == {
        "Jobs within your reach rarely ask for this."
    }

    # All of it in one go.
    keys = [each["key"] for each in found["spare"]]
    profile = await desk.done("PUT", "/profile/cv/entries", keys=keys, left_out=True)
    on_cv = [each["on_cv"] for each in profile["items"] if each["kind"] == "project"]
    assert on_cv.count(False) == len(keys)
    after = await desk.preview(choices=one_page)
    assert (after["fits"], after["crowded"], len(after["pages"])) == (True, False, 1)
    assert (await desk.done("POST", "/design/shorter", **one_page))["spare"] == []
    # Someone who hasn't said how many pages they want hears what the guides say.
    assert (await desk.done("POST", "/design/shorter", style="classic"))["pages"] == 2


async def test_how_many_pages(desk: Desk, app: FastAPI, user_id: uuid.UUID) -> None:
    async def add(*rows: ProfileItem | Document) -> None:
        async with app.state.sessionmaker() as session:
            session.add_all(rows)
            await session.commit()

    points = [f"Built part {part} of it." for part in range(5)]
    await add(
        *(
            ProfileItem(
                user_id=user_id,
                kind="experience",
                position=place,
                title=f"Developer {place}",
                start_date="2024-01",
                is_current=True,
                highlights=points,
            )
            for place in range(1, 9)
        )
    )
    long = await desk.preview()
    # They've worked for long enough to fill two pages.
    assert (len(long["pages"]), long["fits"], long["advice"]) == (2, True, None)
    # But the CV they made themselves says more about them than any rule.
    await add(
        Document(
            user_id=user_id,
            file_name="cv.pdf",
            mime_type="application/pdf",
            size_bytes=9,
            sha256="a" * 64,
            storage_path="cv.pdf",
            pages=1,
            plain_text="CV",
            status="ready",
            applied_at=datetime.now(UTC),
        )
    )
    assert (await desk.preview())["advice"] == {"pages": 1, "why": "uploaded"}

    # Once they say how many they want, there's nothing left to suggest.
    short = await desk.preview(choices={"pages": 1})
    assert (len(short["pages"]), short["tighter"], short["advice"]) == (1, True, None)
    assert short["size"] < long["size"]
    assert (await desk.preview(choices={"pages": 2}))["advice"] is None
    await desk.choose(pages=1)
    file = await desk.ask("GET", "/profile/cv/word")
    normal: Any = docx.Document(BytesIO(file.content)).styles["Normal"]
    # Word's typefaces are wider, so it can be a little closer still.
    assert normal.font.size.pt <= short["size"]
    assert code(await desk.ask("PUT", "/design", pages=0)) == (422, "invalid_input")


async def test_somebody_with_an_empty_profile(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    new = Desk(client, auth(make_token(user_id=uuid.uuid4())))
    assert (await new.preview())["example"] is True
    assert (await new.preview("letter"))["example"] is True


async def test_files_look_the_way_they_chose(desk: Desk, app: FastAPI) -> None:
    async with app.state.sessionmaker() as session:
        await session.execute(update(Profile).values(email="test@example.com"))
        await session.commit()
    letter = await desk.own(LETTER)
    path = f"/texts/{letter['id']}"
    assert code(await desk.ask("GET", f"{path}/pdf")) == (409, "not_approved")
    await desk.done("POST", f"{path}/approve")
    await desk.choose(style="compact", typeface="charter")

    text = await desk.text_of(f"{path}/pdf")
    assert text.startswith("Test Person\n") and "Data engineer" in text
    assert "APPLICATION FOR DATA ENGINEER" in text and "Acme" in text
    assert text.endswith("Kind regards,\nTest Person")

    for where, name in (
        ("/profile/cv", "Test-Person-CV"),
        (f"/applications/{desk.application}/cv", "Test-Person-CV-Acme"),
    ):
        response = await desk.ask("GET", f"{where}/pdf")
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["content-disposition"].endswith(f"''{name}.pdf")
        assert "WORK EXPERIENCE" in extract(response.content).text
        tex = await desk.ask("GET", f"{where}/latex")
        assert tex.headers["content-disposition"].endswith(f"''{name}.tex")
        assert "XCharter-TLF" in tex.text and "% Compact:" in tex.text
    assert (await desk.ask("GET", "/profile/cv/odt")).status_code == 422


async def test_the_name_of_a_file(desk: Desk, app: FastAPI, client: httpx.AsyncClient) -> None:
    async def name_of(path: str) -> str:
        headers = (await desk.ask("GET", path)).headers
        assert headers["access-control-expose-headers"] == "Content-Disposition"
        return unquote(headers["content-disposition"].partition("''")[2])

    async def call_them(**values: str | None) -> None:
        async with app.state.sessionmaker() as session:
            await session.execute(update(Profile).values(full_name=values["person"]))
            job = {"company_name": values["company"], "title": values["job"]}
            await session.execute(update(Job).values(**job))
            await session.commit()

    await call_them(person="Äinö Öst", company='A/B: "Labs" Inc.', job="C++ Developer (m/f/d)")
    letter = await desk.own(LETTER)
    await desk.done("POST", f"/texts/{letter['id']}/approve")
    # The page comes from another address, and may read the name all the same.
    client.headers["Origin"] = "http://localhost:3000"
    path = f"/texts/{letter['id']}/latex"
    assert await name_of(path) == "Aino-Ost-Cover-Letter-A-B-Labs.tex"
    page = await desk.done("GET", "/design")
    assert page["file_names"] == {
        "short": "Aino-Ost-CV.pdf",
        "company": "Aino-Ost-CV-Kaarnavene-Labs.pdf",
        "job": "Aino-Ost-CV-Backend-Developer-Python-Kaarnavene-Labs.pdf",
    }

    await desk.choose(file_names="job")
    assert await name_of(path) == "Aino-Ost-Cover-Letter-Cpp-Developer-A-B-Labs.tex"
    cv = f"/applications/{desk.application}/cv/latex"
    assert await name_of(cv) == "Aino-Ost-CV-Cpp-Developer-A-B-Labs.tex"
    # What's in no job's name can't be missing on the CV for it.
    await call_them(person=None, company="Őszi Kft", job="Анализ")
    assert await name_of(cv) == "CV-Анализ-Oszi-Kft.tex"
    await desk.choose(file_names="short")
    assert await name_of(path) == "Cover-Letter.tex"


async def test_what_software_reads(desk: Desk, app: FastAPI, user_id: uuid.UUID) -> None:
    async def read(**body: Any) -> tuple[dict[str, tuple[int, int]], str, str]:
        seen = await desk.done("POST", "/design/reading", **{"show": "cv"} | body)
        parts = {part["part"]: (part["found"], part["of"]) for part in seen["parts"]}
        return parts, seen["text"], seen["plain"]

    parts, text, plain = await read()
    assert list(parts) == ["contact", "skills", "languages", "experience", "education"]
    assert all(found == of for found, of in parts.values())
    assert text.startswith("Test Person\n") and "\nWork experience\n" in text
    assert plain.startswith("Test Person\n") and "\n\nWORK EXPERIENCE\n" in plain

    # It follows the design they saved, or the one on their screen.
    await desk.choose(headings="capitals")
    assert "\nWORK EXPERIENCE\n" in (await read())[1]
    assert "\nWork experience\n" in (await read(choices={"headings": "written"}))[1]

    # A letter with a sign that no typeface has.
    await desk.own(LETTER)
    parts, text, plain = await read(show="letter", application=desk.application)
    assert parts == {"contact": (parts["contact"][1],) * 2, "letter": (3, 3)}
    assert "\U0001f680" not in text and plain == LETTER
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(DailyUsage.used)) == 4
    unknown = await desk.ask("POST", "/design/reading", application=str(uuid.uuid4()))
    assert code(unknown) == (404, "not_found")


async def test_sections_of_their_own(desk: Desk) -> None:
    before = await desk.done("GET", "/design")
    assert before["usual_order"][-1] == "own" and "own" not in before["parts"]
    referees = ["Anna Virtanen, Kuura Oy, +358 40 123 4567", "Pekka Korhonen, Loimu"]
    sections = [
        {"heading": "Interests", "lines": ["Old radios"]},
        {"heading": "References", "lines": referees},
    ]
    await desk.done("PUT", "/profile/sections", sections=sections)
    after = await desk.done("GET", "/design")
    assert after["parts"][-1] == "own"
    pieces = [(each["part"], each["name"], each["about"]) for each in after["pieces"]]
    assert pieces == [
        *((each["part"], each["name"], each["about"]) for each in before["pieces"]),
        ("own", "Interests", ""),
        ("own", "References", ""),
    ]

    seen = await desk.done("POST", "/design/reading", show="cv")
    assert seen["parts"][-1] == {"part": "own", "found": 3, "of": 3}
    assert seen["plain"].endswith(
        "\n\n".join(["", "INTERESTS\nOld radios", "REFERENCES\n"]) + "\n".join(referees)
    )
    # An order from before there were any still counts, and they go last.
    order = [
        "languages",
        *(part for part in before["usual_order"] if part not in ("languages", "own")),
    ]
    await desk.choose(order=order, language="fi")
    assert (await desk.done("GET", "/design"))["choices"]["order"] == [*order, "own"]
    text = (await desk.text_of("/profile/cv/pdf")).lower()
    assert text.index("koulutus") < text.index("harrastukset") < text.index("suosittelijat")


async def test_calling_a_part_something_else(desk: Desk) -> None:
    before = await desk.done("GET", "/design")
    assert before["headings"]["en"]["certificate"] == "Certificates"
    assert before["headings"]["fi"]["skills"] == "Taidot"
    assert before["summary"] is False

    called = {"en": {"skills": " What I bring ", "experience": "Experience"}}
    choices: dict[str, Any] = {"called": called}
    await desk.choose(**choices)
    kept = (await desk.done("GET", "/design"))["choices"]["called"]
    assert kept == {"en": {"skills": "What I bring", "experience": "Experience"}}
    assert (await desk.preview(choices=choices))["odd_headings"] == ["What I bring"]
    mine = f"/applications/{desk.application}/cv"
    for path in ("/profile/cv/pdf", f"{mine}/pdf"):
        text = (await desk.text_of(path)).lower()
        assert "what i bring" in text and "work experience" not in text
    cv = (await desk.done("GET", mine))["cv"]
    assert cv["skills_heading"] == "What I bring"
    assert "Experience" in [section["heading"] for section in cv["sections"]]
    # On a CV with headings in Finnish these say nothing.
    choices = {"called": called, "language": "fi"}
    await desk.choose(**choices)
    assert (await desk.preview(choices=choices))["odd_headings"] == []
    assert (await desk.done("GET", mine))["cv"]["skills_heading"] == "Taidot"

    for heading in ("", "x" * 41):
        answer = await desk.ask("PUT", "/design", called={"en": {"skills": heading}})
        assert code(answer) == (422, "invalid_input")


async def test_the_headings_they_had(desk: Desk, app: FastAPI, user_id: uuid.UUID) -> None:
    async def offered() -> Any:
        return (await desk.done("GET", "/design"))["uploaded_headings"]

    assert await offered() == {}
    text = "Test Person\nWORK HISTORY\nTech stack\nVolunteer work\nEducation\nSpoken languages"
    async with app.state.sessionmaker() as session:
        uploaded = Document(
            user_id=user_id, file_name="cv.pdf", mime_type="application/pdf", size_bytes=1,
            sha256="1", storage_path="1", plain_text=text,
        )  # fmt: skip
        session.add(uploaded)
        await session.commit()
        # They haven't made it their profile.
        assert await offered() == {}
        uploaded.applied_at = datetime.now(UTC)
        await session.commit()
    # Not for a part that they have nothing in, and not what employers' software may not know.
    theirs = {"en": {"experience": "Work history", "languages": "Spoken languages"}}
    assert await offered() == theirs
    await desk.choose(called=theirs)
    assert "work history" in (await desk.text_of("/profile/cv/pdf")).lower()


async def test_only_so_many_a_day(desk: Desk, app: FastAPI, user_id: uuid.UUID) -> None:
    await desk.preview()
    async with app.state.sessionmaker() as session:
        [used] = await session.scalars(select(DailyUsage).where(DailyUsage.user_id == user_id))
        assert (used.action, used.used) == ("set_document", 1)
        used.used = DAILY_LIMITS["set_document"]
        await session.commit()
    assert code(await desk.ask("GET", "/profile/cv/pdf")) == (429, "daily_limit")
    # Word files take us next to nothing.
    assert (await desk.ask("GET", "/profile/cv/word")).status_code == 200


async def test_when_latex_fails(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fails(*_: Any) -> Any:
        raise LatexFailed("! Something's wrong.")

    monkeypatch.setattr(fit, "run", fails)
    answer = await desk.ask("GET", "/profile/cv/pdf")
    assert code(answer) == (500, "not_set")
    assert "wrong" not in answer.json()["error"]["message"]


async def test_a_cv_in_finnish(desk: Desk, app: FastAPI, user_id: uuid.UUID) -> None:
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(Profile)
            .where(Profile.user_id == user_id)
            .values(
                headline="Datainsinööri",
                summary="Rakennan tietovarastoja ja raportteja, joita koko yritys käyttää. Olen "
                "kehittänyt niitä kolme vuotta yhdessä myynnin kanssa.",
            )
        )
        await session.execute(
            update(ProfileItem)
            .where(ProfileItem.user_id == user_id)
            .values(title="Datainsinööri", highlights=["Siirsin raportit uuteen järjestelmään"])
        )
        await session.commit()
    mine = f"/applications/{desk.application}/cv"
    page = await desk.done("GET", "/design")
    assert page["language"] == "fi" and page["summary"] is True
    # Long words would leave gaps.
    assert page["styles"]["classic"]["justified"] is False
    assert (await desk.done("GET", mine))["cv"]["skills_heading"] == "Taidot"
    assert "Taidot" in (await desk.done("POST", "/design/reading", show="cv"))["text"].title()

    await desk.choose(style="shoreline", language="sv")
    for path in ("/profile/cv/pdf", f"{mine}/pdf"):
        text = await desk.text_of(path)
        assert "Arbetslivserfarenhet" in text and "Siirsin raportit" in text
    cv = (await desk.done("GET", mine))["cv"]
    assert (cv["skills_heading"], cv["language"], cv["written"]) == ("Kompetenser", "sv", "fi")
