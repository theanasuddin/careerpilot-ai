"""What someone's CV and letters look like, in the API: choosing, previews and files."""

import base64
import uuid
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from careerpilot.db.models import DailyUsage, Preferences, Profile
from careerpilot.db.usage import DAILY_LIMITS
from careerpilot.documents.extract import extract
from careerpilot.typeset import fit
from careerpilot.typeset.engine import LatexFailed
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
    assert now["styles"]["pilot"]["typeface"] == "inter"
    assert now["typefaces"]["inter"] == {"size": 9.5, "small_caps": False}
    assert now["colours"]["red"] == "D41F1F"
    assert now["parts"] == ["skills", "experience", "education", "languages"]
    assert now["usual_order"][:3] == ["skills", "experience", "project"]
    before = await changed()

    mine = await desk.choose(style="pilot", colour="blue", size=1)
    assert (mine["style"], mine["colour"], mine["typeface"]) == ("pilot", "blue", None)
    assert (await desk.done("GET", "/design"))["choices"] == mine
    # Saving it again without a colour gives back the style's own.
    assert (await desk.choose(style="pilot"))["colour"] is None
    # No score depends on any of this.
    assert await changed() == before
    assert code(await desk.ask("PUT", "/design", style="fancy")) == (422, "invalid_input")


async def test_a_preview_of_their_own(desk: Desk) -> None:
    seen = await desk.preview(choices={"style": "plain", "size": 2})
    [page] = seen.pop("pages")
    assert base64.b64decode(page).startswith(b"\x89PNG")
    assert seen == {
        "size": 11, "tighter": False, "fits": True, "nearly_empty": False, "left_out": [],
        "title": "Test Person, CV", "application": None, "example": False,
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
        ("/profile/cv", "Test%20Person%2C%20CV"),
        (f"/applications/{desk.application}/cv", "Test%20Person%2C%20CV%2C%20Acme"),
    ):
        response = await desk.ask("GET", f"{where}/pdf")
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["content-disposition"].endswith(f"''{name}.pdf")
        assert "WORK EXPERIENCE" in extract(response.content).text
        tex = await desk.ask("GET", f"{where}/latex")
        assert tex.headers["content-disposition"].endswith(f"''{name}.tex")
        assert "XCharter-TLF" in tex.text and "% Compact:" in tex.text
    assert (await desk.ask("GET", "/profile/cv/odt")).status_code == 422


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
