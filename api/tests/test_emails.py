"""Emails: how they look, how they go out, and who gets the daily one when."""

import smtplib
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
import pytest
import respx
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import delete, func, select, update

from landswell.core.config import Settings
from landswell.db.models import (
    AgentRun,
    Application,
    Email,
    Interview,
    Job,
    JobRequirements,
    Preferences,
    Profile,
    ScoutedJob,
    Task,
)
from landswell.emails.outbox import GOOD_FOR, prune_emails
from landswell.emails.page import (
    Buttons,
    Item,
    JobCard,
    Jobs,
    Lead,
    Link,
    Listing,
    Numbers,
    Page,
    Said,
    Steps,
    as_html,
    as_plain,
)
from landswell.emails.send import NotSent, as_message, send
from landswell.scout.round import make_round
from landswell.tasks.tick import TickSummary, run_tick
from tests.agent_helpers import FERRIES, PIPELINES, SAUNAS, Opening, set_up
from tests.cv_helpers import GROQ, model_reply
from tests.mail_server import MailServer, mail_server, part

WEB = "http://localhost:3000"
WHY = "They keep a ferry line's bookings running. You built pipelines in Python and Spark."
JOB = JobCard(
    title="Data Engineer <b>",
    url=f"{WEB}/jobs/1",
    where="Öljy & Söhne, Helsinki (hybrid)",
    fit=("82", "Strong"),
    note="They keep a ferry line's bookings running.",
    facts="Listed 3 days ago. Apply by 3 January 2027.",
    new=True,
)
PAGE = Page(
    subject="Data Engineer at Öljy & Söhne, and 1 more",
    preview="2 new jobs fit you.",
    heading="Hi, Mira",
    date="Wednesday 23 December",
    summary="2 new jobs fit you.",
    blocks=(
        Lead(JOB, "Best match today", buttons=(Link("See the job", f"{WEB}/jobs/1"),)),
        Jobs((JobCard("Developer", f"{WEB}/jobs/2", "Ferry Oy", None),), "Also worth a look"),
        Buttons((Link("Ask about these jobs", f"{WEB}/agent/1"),), quiet=True),
        Listing(
            "Coming up",
            (Item("Call Laura", "Backend Developer, Ferry Oy", f"{WEB}/a/1", when="Today"),),
        ),
        Listing("Next steps", ()),
    ),
    small_print="You get this at 7:00 on days when there's something to say.",
    small_links=(Link("Stop these emails", f"{WEB}/emails/off?token=1"),),
)


@pytest.fixture
async def mail() -> AsyncIterator[MailServer]:
    async with mail_server() as server:
        yield server


# How it looks


def test_what_ads_say_is_text_and_not_html() -> None:
    html = as_html(PAGE)
    assert "Data Engineer &lt;b&gt;" in html and "Öljy &amp; Söhne, Helsinki (hybrid)" in html
    assert "<b>" not in html
    assert html.count(f'href="{WEB}/jobs/1"') == 2 and ">Ask about these jobs</a>" in html
    assert ">New</span>" in html
    assert ">New<" not in as_html(replace(PAGE, blocks=(Lead(replace(JOB, new=False)),)))


def test_the_same_as_plain_text() -> None:
    assert (
        as_plain(PAGE)
        == f"""\
Hi, Mira
Wednesday 23 December

2 new jobs fit you.

Best match today
Data Engineer <b> (new)
Öljy & Söhne, Helsinki (hybrid). Fit 82, strong.
They keep a ferry line's bookings running.
Listed 3 days ago. Apply by 3 January 2027.
See the job: {WEB}/jobs/1

ALSO WORTH A LOOK

Developer
Ferry Oy.
{WEB}/jobs/2

Ask about these jobs:
{WEB}/agent/1

COMING UP

Today: Call Laura
Backend Developer, Ferry Oy
{WEB}/a/1

--
You get this at 7:00 on days when there's something to say.
Stop these emails: {WEB}/emails/off?token=1
"""
    )


def test_an_email_with_little_in_it() -> None:
    little = replace(PAGE, blocks=(Listing("", (Item("No link", "Why"),)), Jobs(()), Said("")))
    assert "<h2" not in as_html(little) and "See the job" not in as_html(little)
    assert ">No link</div>" in as_html(little) and "\n\nNo link\nWhy\n\n--" in as_plain(little)
    assert "Next steps" not in as_html(PAGE) and "NEXT STEPS" not in as_plain(PAGE)


def test_what_else_can_be_in_one() -> None:
    lead = Lead(
        replace(JOB, note="", facts="", new=False, title="Data Engineer"),
        done=(("Your letter is ready", True), ("There are suggestions to look at", False)),
    )
    steps = Steps((Item("Upload your CV", "PDF or Word.", f"{WEB}/documents"), Item("Rest", "")))
    page = replace(PAGE, date="", blocks=(lead, steps, Numbers((("2", "sent"), ("0", "answers")))))
    assert (
        as_plain(page).partition("fit you.\n\n")[2].partition("\n\n--")[0]
        == f"""\
Data Engineer
Öljy & Söhne, Helsinki (hybrid). Fit 82, strong.
[x] Your letter is ready
[ ] There are suggestions to look at
{WEB}/jobs/1

1. Upload your CV
PDF or Word.
{WEB}/documents

2. Rest

2 sent
0 answers"""
    )
    html = as_html(page)
    # The line under the score is as full as the score is high: 49 of 60.
    assert 'class="full" width="49"' in html and 'class="rest" width="11"' in html
    assert ">2</div>" in html and ">answers</div>" in html and ">Upload your CV</a>" in html


# How it goes out


def message(settings: Settings, page: Page = PAGE) -> Any:
    return as_message(
        settings,
        to="mira@example.com",
        subject=page.subject,
        plain=as_plain(page),
        html=as_html(page),
        key="1234",
        stop_url=f"{WEB}/emails/stop/1?kind=daily",
    )


async def test_what_arrives(settings: Settings, mail: MailServer) -> None:
    ours = mail.settings(settings)
    await send(ours, message(ours))

    [got] = mail.got
    assert got["From"] == "Landswell <landswell@example.com>"
    assert (got["To"], got["Subject"]) == ("mira@example.com", PAGE.subject)
    # We come under the name of our own site, not of the computer that happens to run this.
    assert mail.callers == [urlsplit(ours.web_url).hostname]
    # The same each time it's tried, so nobody sees it twice.
    assert got["Message-ID"] == "<1234@example.com>"
    assert got["List-Unsubscribe"] == f"<{WEB}/emails/stop/1?kind=daily>"
    assert got["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert part(got, "plain") == as_plain(PAGE) and part(got, "html") == as_html(PAGE)


async def test_lines_that_start_with_from(settings: Settings, mail: MailServer) -> None:
    ours = mail.settings(settings)
    said = "From Monday on it asks for Finnish.\nFrom where?"
    page = replace(PAGE, blocks=(Said(said),))
    await send(ours, message(ours, page))

    [got] = mail.got
    assert said in part(got, "plain") and as_html(page) == part(got, "html")


@pytest.mark.parametrize(
    ("command", "answer", "for_good"),
    [
        ("RCPT", "550 No such person", True),
        ("RCPT", "450 Try later", False),
        ("MAIL", "421 Too many connections", False),
        ("DATA", "554 That looks like spam", True),
    ],
)
async def test_when_the_server_refuses_it(
    settings: Settings, mail: MailServer, command: str, answer: str, for_good: bool
) -> None:
    mail.refuses[command] = answer
    ours = mail.settings(settings)
    with pytest.raises(NotSent) as caught:
        await send(ours, message(ours))
    assert caught.value.for_good is for_good and not mail.got


async def test_when_the_server_does_not_like_our_name(
    settings: Settings, mail: MailServer, caplog: pytest.LogCaptureFixture
) -> None:
    mail.refuses["EHLO"] = "501 That is no name, closing connection"
    ours = mail.settings(settings)
    with pytest.raises(NotSent) as caught:
        await send(ours, message(ours))
    assert not caught.value.for_good and not mail.got
    assert "while greeting it" in caplog.text and "That is no name" in caplog.text


async def test_a_goodbye_that_goes_wrong(settings: Settings, mail: MailServer) -> None:
    mail.refuses["QUIT"] = "500 What?"
    ours = mail.settings(settings)
    await send(ours, message(ours))
    assert len(mail.got) == 1


async def test_when_there_is_no_server(settings: Settings, mail: MailServer) -> None:
    ours = mail.settings(settings).model_copy(update={"smtp_port": 1})
    with pytest.raises(NotSent) as caught:
        await send(ours, message(ours))
    assert not caught.value.for_good


@pytest.mark.parametrize(("code", "for_good"), [(535, True), (454, False)])
async def test_a_wrong_password(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    code: int,
    for_good: bool,
) -> None:
    asked: list[tuple[str, int, str, str]] = []

    class Google:
        def __init__(self, host: str, port: int, **options: Any) -> None:
            self.where = (host, port)
            # It knows whom to trust, whatever is installed on the computer it runs on.
            assert options["context"].check_hostname
            assert options["context"].cert_store_stats()["x509_ca"] > 50

        def ehlo(self) -> tuple[int, bytes]:
            return 250, b"At your service"

        def close(self) -> None:
            pass

        user = password = ""

        def auth_plain(self) -> str:
            return f"\0{self.user}\0{self.password}"

        def auth(self, way: str, answer: Callable[[], str]) -> None:
            assert (way, answer()) == ("PLAIN", f"\0{self.user}\0{self.password}")
            asked.append((*self.where, self.user, self.password))
            raise smtplib.SMTPAuthenticationError(
                code, b"5.7.8 Not accepted, see https://support.google.com/mail/?p=BadCredentials 1"
            )

    monkeypatch.setattr(smtplib, "SMTP_SSL", Google)
    ours = settings.model_copy(
        update={"smtp_username": "me@gmail.com", "smtp_password": SecretStr("abcdefgh")}
    )
    with pytest.raises(NotSent) as caught:
        await send(ours, message(ours))
    assert caught.value.for_good is for_good and "name and password" in str(caught.value)
    assert asked == [("smtp.gmail.com", 465, "me@gmail.com", "abcdefgh")]
    # The log says what to look at, and shows neither of the two.
    assert f"{code} BadCredentials" in caplog.text and "has 16 letters" in caplog.text
    assert "me@gmail.com" not in caplog.text and "abcdefgh" not in caplog.text


def test_the_password_as_google_shows_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMTP_USERNAME", " me@gmail.com\n")
    monkeypatch.setenv("SMTP_PASSWORD", "abcd efgh ijkl mnop ")
    ours = Settings()
    assert ours.can_email and ours.smtp_username == "me@gmail.com"
    assert ours.smtp_password and ours.smtp_password.get_secret_value() == "abcdefghijklmnop"
    monkeypatch.setenv("SMTP_PASSWORD", " ")
    assert not Settings().can_email


# The daily one


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, db: None, user_id: uuid.UUID) -> dict[Opening, int]:
    found = await set_up(app, user_id, PIPELINES, SAUNAS, FERRIES)
    await change(
        app,
        # They've been here for a while, or the scheduler would welcome them.
        update(Profile).values(
            email="mira@example.com",
            full_name="Mira Lind",
            created_at=datetime.now(UTC) - timedelta(days=30),
        ),
        # And it may be Friday while this runs.
        update(Preferences).values(weekly_enabled=False),
    )
    return found


async def change(app: FastAPI, *statements: Any) -> None:
    async with app.state.sessionmaker() as session:
        for statement in statements:
            await session.execute(statement)
        await session.commit()


async def the_email(app: FastAPI) -> Email | None:
    async with app.state.sessionmaker() as session:
        return await session.scalar(select(Email).order_by(Email.created_at.desc()).limit(1))


def here() -> date:
    return datetime.now(ZoneInfo("Europe/Helsinki")).date()


async def go(app: FastAPI, settings: Settings, user_id: uuid.UUID, *chosen: int) -> None:
    """A round in which the model picks these."""
    picks = [{"job": job_id, "why": WHY} for job_id in chosen]
    with respx.mock:
        respx.post(GROQ).mock(return_value=model_reply({"plan": "Python", "picks": picks}))
        assert await make_round(app.state.sessionmaker, settings, user_id, here())


async def tick(app: FastAPI, settings: Settings) -> TickSummary:
    """Only the emails, and no boards."""
    await change(app, delete(Task).where(Task.kind != "send_email"))
    with respx.mock:
        respx.route().mock(return_value=httpx.Response(404))
        return await run_tick(app.state.sessionmaker, settings=settings, budget_seconds=5)


@pytest.mark.db
async def test_the_daily_email(
    app: FastAPI, settings: Settings, mail: MailServer, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    ours = mail.settings(settings)
    await go(app, ours, user_id, ids[PIPELINES], ids[SAUNAS])
    email = await the_email(app)
    assert email and (email.kind, email.status) == ("daily", "ready")

    await tick(app, ours)

    [got] = mail.got
    assert got["To"] == "mira@example.com"
    assert got["Subject"] == "Data Engineer at Acme, and 1 more"
    async with app.state.sessionmaker() as session:
        run = (await session.scalars(select(AgentRun))).one()
        token = await session.scalar(select(Preferences.email_token))
    plain = part(got, "plain")
    assert plain.startswith("Hi, Mira\n") and "2 new jobs fit you." in plain
    assert "\nData Engineer\nAcme, Helsinki. Fit " in plain and WHY in plain
    assert f"See the job: {WEB}/jobs/{ids[PIPELINES]}\nOpen the ad: https://" in plain
    assert "ALSO WORTH A LOOK\n\nBackend Engineer\n" in plain
    assert f"{WEB}/jobs/{ids[SAUNAS]}\n" in plain and f"{WEB}/agent/{run.id}\n" in plain
    assert "You get this at 7:00 on days" in plain
    assert f"{WEB}/emails/off?token={token}" in plain
    assert got["List-Unsubscribe"] == f"<{WEB}/emails/stop/{token}?kind=daily>"

    email = await the_email(app)
    assert email and (email.status, email.error) == ("sent", None) and email.sent_at
    # It's gone, and stays gone.
    await tick(app, ours)
    assert len(mail.got) == 1


@pytest.mark.db
async def test_new_jobs_come_first_and_say_so(
    app: FastAPI, settings: Settings, mail: MailServer, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    long_ago = datetime.now(UTC) - timedelta(days=90)
    await change(app, update(Job).where(Job.id == ids[PIPELINES]).values(listed_at=long_ago))
    await go(app, mail.settings(settings), user_id, ids[PIPELINES], ids[SAUNAS])

    email = await the_email(app)
    assert email and email.subject == "Backend Engineer at Borealis, and 1 more"
    assert "Backend Engineer (new)\nBorealis" in email.plain
    assert "\nData Engineer\nAcme" in email.plain
    assert "1 new job fits you, and 1 that has been open for a while." in email.plain


@pytest.mark.db
async def test_only_when_there_is_something_to_say(
    app: FastAPI, settings: Settings, mail: MailServer, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    ours = mail.settings(settings)

    async def subject() -> str | None:
        await change(app, delete(AgentRun), delete(ScoutedJob), delete(Email))
        await go(app, ours, user_id)
        email = await the_email(app)
        return email.subject if email else None

    async def plan(on: date | None, step: str | None = "Call Laura") -> None:
        await change(app, update(Application).values(next_step=step, next_on=on))

    async def closes(on: date) -> None:
        one = JobRequirements.job_id == ids[FERRIES]
        await change(app, update(JobRequirements).where(one).values(closes_on=on))

    assert await subject() is None

    async with app.state.sessionmaker() as session:
        session.add(Application(user_id=user_id, job_id=ids[FERRIES]))
        await session.commit()
    today, day = here(), timedelta(days=1)
    await plan(today)
    assert await subject() == "Today: Call Laura"
    # What they've missed, and what's for tomorrow, is in an email that goes out anyway.
    for other in (today - day, today + day):
        await plan(other)
        assert await subject() is None
    await plan(None, None)

    said = {0: "Last day to apply", 3: "3 days left to apply"}
    for days in (0, 1, 2, 3, 4):
        await closes(today + days * day)
        expected = f"{said[days]}: Backend Developer at Acme" if days in said else None
        assert await subject() == expected, days
    # The day before has an email of its own, unless they don't want that.
    await closes(today + day)
    await change(app, update(Preferences).values(closing_enabled=False))
    assert await subject() == "Apply by tomorrow: Backend Developer at Acme"

    # Once it's sent, the last day to apply doesn't matter any more.
    await closes(today)
    await change(app, update(Application).values(stage="applied"))
    assert await subject() is None


@pytest.mark.db
async def test_reminders_under_the_jobs(
    app: FastAPI, settings: Settings, mail: MailServer, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    today, day = here(), timedelta(days=1)
    async with app.state.sessionmaker() as session:
        session.add_all(
            [
                Application(
                    user_id=user_id, job_id=ids[FERRIES], stage="applied",
                    next_step="Ask how it's going", next_on=today - day,
                ),
                Application(
                    user_id=user_id, job_id=ids[SAUNAS], stage="interview",
                    next_step="Call Laura", next_on=today,
                ),
            ]
        )  # fmt: skip
        await session.commit()
    ours = mail.settings(settings)
    await go(app, ours, user_id, ids[PIPELINES])
    await tick(app, ours)
    [got] = mail.got
    assert got["Subject"] == "Data Engineer at Acme"
    plain = part(got, "plain")
    [_, below] = plain.split("COMING UP\n\n")
    assert below.startswith("Yesterday: Ask how it's going\nBackend Developer, Acme\n")
    assert "\n\nToday: Call Laura\nBackend Engineer, Borealis\n" in below
    assert "Today: Call Laura. 1 new job fits you." in part(got, "html")


@pytest.mark.db
async def test_an_interview_today(
    app: FastAPI, settings: Settings, mail: MailServer, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    today, day = here(), timedelta(days=1)
    async with app.state.sessionmaker() as session:
        application = Application(user_id=user_id, job_id=ids[SAUNAS], stage="interview")
        session.add(application)
        await session.flush()
        its = {"application_id": application.id}
        session.add_all(
            [
                Interview(**its, name="Final interview", held_on=today + day),
                Interview(**its, name="Technical interview", held_on=today, starts_at=time(23, 58)),
                Interview(**its, name="First call", held_on=today - day),
            ]
        )
        await session.commit()
    ours = mail.settings(settings)
    await go(app, ours, user_id)
    await tick(app, ours)
    [got] = mail.got
    assert got["Subject"] == "Today: Technical interview, 23:58, Borealis"
    [_, below] = part(got, "plain").split("COMING UP\n\n")
    first, second = below.split("\n\n")[:2]
    link = f"{WEB}/applications/{application.id}/interview"
    assert first.splitlines() == [
        "Today: Technical interview, 23:58", "Backend Engineer, Borealis", link,
    ]  # fmt: skip
    assert second.startswith("Tomorrow: Final interview\n")
    assert "First call" not in below


@pytest.mark.db
async def test_next_steps_at_the_end(
    app: FastAPI, settings: Settings, mail: MailServer, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    ours = mail.settings(settings)
    async with app.state.sessionmaker() as session:
        silent = Application(user_id=user_id, job_id=ids[FERRIES], stage="applied")
        silent.applied_on = here() - timedelta(days=16)
        session.add(silent)
        await session.commit()
    # That alone isn't worth an email. It would be the same one every morning.
    await go(app, ours, user_id)
    assert await the_email(app) is None

    await change(app, delete(AgentRun), delete(ScoutedJob))
    await go(app, ours, user_id, ids[PIPELINES])
    email = await the_email(app)
    assert email and email.plain.count("NEXT STEPS") == 1
    lines = email.plain.split("NEXT STEPS\n\n")[1].splitlines()
    assert lines[0].startswith("No answer yet from ") and lines[1].endswith(" 16 days ago.")
    assert lines[2] == f"{WEB}/applications/{silent.id}#next-step"
    assert lines[0] in email.html


@pytest.mark.db
async def test_who_gets_none(
    app: FastAPI, settings: Settings, mail: MailServer, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    ours = mail.settings(settings)
    # Without a mail account there's nothing to send it with.
    await go(app, settings, user_id, ids[PIPELINES])
    assert await the_email(app) is None
    for unwanted in (
        update(Preferences).values(digest_enabled=False),
        update(Profile).values(email=None),
    ):
        await change(app, delete(AgentRun), delete(ScoutedJob), unwanted)
        await go(app, ours, user_id, ids[PIPELINES])
        assert await the_email(app) is None
        await change(
            app,
            update(Preferences).values(digest_enabled=True),
            update(Profile).values(email="mira@example.com"),
        )


@pytest.mark.db
async def test_when_it_does_not_go_out(
    app: FastAPI, settings: Settings, mail: MailServer, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    ours = mail.settings(settings)

    async def write() -> None:
        await change(app, delete(AgentRun), delete(ScoutedJob), delete(Email), delete(Task))
        await go(app, ours, user_id, ids[PIPELINES])

    async def standing() -> tuple[str, str | None]:
        email = await the_email(app)
        assert email
        return email.status, email.error

    # It tries again in a few minutes, and by then all is well.
    await write()
    mail.refuses["MAIL"] = "451 Come back later"
    summary = await tick(app, ours)
    assert summary.retrying == 1
    assert await standing() == ("ready", "The mail server refused the email (451).")
    mail.refuses.clear()
    await change(app, update(Task).values(run_after=func.now()))
    await tick(app, ours)
    assert await standing() == ("sent", None)

    await write()
    mail.refuses["RCPT"] = "550 No such person"
    summary = await tick(app, ours)
    assert (summary.failed, summary.retrying) == (1, 0)
    assert await standing() == ("failed", "The mail server refused the address.")
    mail.refuses.clear()

    # This morning's jobs are no news in the evening.
    await write()
    await change(app, update(Email).values(created_at=func.now() - GOOD_FOR - timedelta(minutes=1)))
    await tick(app, ours)
    assert await standing() == ("failed", "By the time we could send it, it was old news.")

    # They switched it off a minute ago.
    await write()
    await change(app, update(Preferences).values(digest_enabled=False))
    await tick(app, ours)
    assert await the_email(app) is None
    assert len(mail.got) == 1


@pytest.mark.db
async def test_old_emails_are_deleted(
    app: FastAPI, settings: Settings, mail: MailServer, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    await go(app, mail.settings(settings), user_id, ids[PIPELINES])
    async with app.state.sessionmaker() as session:
        assert await prune_emails(session) == 0
        assert await prune_emails(session, datetime.now(UTC) + timedelta(days=31)) == 1
