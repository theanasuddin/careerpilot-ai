"""The welcome, the notes before a job closes and before an interview, and the week on Fridays: who
gets one when, and what it says."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import asdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from landswell.agent.answer import JobNote
from landswell.core.config import Settings
from landswell.cv.store import CvStanding
from landswell.db.models import (
    AgentRun,
    Application,
    ApplicationEvent,
    ApplicationText,
    Attachment,
    Email,
    Interview,
    InterviewPrep,
    Job,
    JobRequirements,
    Preferences,
    Profile,
)
from landswell.emails.closing import put_closing, queue_closing, what_is_done
from landswell.emails.interview import put_interviews, queue_interviews
from landswell.emails.week import FRIDAY, Week, in_a_sentence, put_week, queue_weeks
from landswell.emails.welcome import put_welcomes
from landswell.letters.store import Standing
from tests.agent_helpers import FERRIES, PIPELINES, SAUNAS, Opening, set_up
from tests.mail_server import MailServer, mail_server, part
from tests.test_emails import WEB, WHY, change, here, tick

HERE = ZoneInfo("Europe/Helsinki")
HOUR, DAY = timedelta(hours=1), timedelta(days=1)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def mail() -> AsyncIterator[MailServer]:
    async with mail_server() as server:
        yield server


@pytest.fixture
async def ids(app: FastAPI, db: None, user_id: uuid.UUID) -> dict[Opening, int]:
    found = await set_up(app, user_id, PIPELINES, SAUNAS, FERRIES)
    now = datetime.now(UTC)
    await change(
        app,
        update(Profile).values(
            email="mira@example.com",
            full_name="Mira Lind",
            created_at=now - 30 * DAY,
            last_seen_at=now - DAY,
        ),
    )
    return found


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=HERE)


async def save(app: FastAPI, user_id: uuid.UUID, job_id: int, **values: Any) -> uuid.UUID:
    """A job on their board since the day before yesterday, or since `moved_at`."""
    since = {"moved_at": datetime.now(UTC) - 2 * DAY}
    async with app.state.sessionmaker() as session:
        application = Application(user_id=user_id, job_id=job_id, **since | values)
        session.add(application)
        await session.commit()
        return application.id


async def closes(app: FastAPI, *job_ids: int, on: date) -> None:
    ours = JobRequirements.job_id.in_(job_ids)
    await change(app, update(JobRequirements).where(ours).values(closes_on=on))


async def emails(app: FastAPI, kind: str) -> list[Email]:
    async with app.state.sessionmaker() as session:
        found = await session.scalars(select(Email).where(Email.kind == kind))
        return list(found)


# The evening before a job closes


@pytest.mark.db
async def test_when_the_note_goes_out(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    today = here()
    await save(app, user_id, ids[PIPELINES])
    await closes(app, ids[PIPELINES], on=today + DAY)

    async def due(now: datetime | None = None) -> int:
        """Without leaving anything behind."""
        async with app.state.sessionmaker() as session:
            return await queue_closing(session, now or at(today, 18))

    assert [await due(at(today, *time)) for time in ((16, 59), (17, 0), (21, 59), (22, 0))] == [
        0, 1, 1, 0,
    ]  # fmt: skip
    # The day itself is in the morning's email, and the day before that is too early.
    assert await due(at(today - DAY, 18)) == 0 and await due(at(today + DAY, 18)) == 0
    async with app.state.sessionmaker() as session:
        assert await queue_closing(session, at(today, 18)) == 1
        # One an evening is enough.
        assert await queue_closing(session, at(today, 18, 1)) == 0

    # They saved it this afternoon, and have just seen when it closes.
    board = update(Application)
    await change(app, board.values(moved_at=at(today, 13)))
    assert await due() == 0 and await due(at(today, 19, 1)) == 1
    await change(app, board.values(moved_at=at(today - DAY, 9), stage="applied"))
    assert await due() == 0
    await change(app, board.values(stage="saved"), update(Job).values(closed_at=at(today, 9)))
    assert await due() == 0
    await change(app, update(Job).values(closed_at=None))
    assert await due() == 1
    await change(app, update(Preferences).values(closing_enabled=False))
    assert await due() == 0
    await change(
        app, update(Preferences).values(closing_enabled=True), update(Profile).values(email=None)
    )
    assert await due() == 0


@pytest.mark.db
async def test_what_the_note_says(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    today = here()
    first = await save(app, user_id, ids[PIPELINES])
    await closes(app, ids[PIPELINES], on=today + DAY)
    async with app.state.sessionmaker() as session:
        assert await put_closing(session, settings, user_id, today)
        # The same evening gets no second one.
        assert await put_closing(session, settings, user_id, today) is None
    [email] = await emails(app, "closing")
    assert email.subject == "Closes tomorrow: Data Engineer at Acme"
    assert "You saved this job and haven't applied yet." in email.plain
    assert "[ ] There's no letter yet\n" in email.plain
    assert f"Finish the application: {WEB}/applications/{first}\n" in email.plain
    assert "\nOpen the ad: https://" in email.plain
    assert "You get one of these the evening before a job on your board closes." in email.plain
    assert "Change your emails" in email.html and "Stop these emails" in email.html

    # The next evening another two close, and the letter for one of them is ready.
    second, third = [await save(app, user_id, ids[each]) for each in (SAUNAS, FERRIES)]
    await closes(app, ids[SAUNAS], ids[FERRIES], on=today + 2 * DAY)
    async with app.state.sessionmaker() as session:
        letter = ApplicationText(application_id=second, kind="letter", body="Dear all")
        letter.status, letter.approved_at = "approved", datetime.now(UTC)
        session.add(letter)
        await session.commit()
        assert await put_closing(session, settings, user_id, today + DAY)
    [_, email] = sorted(await emails(app, "closing"), key=lambda each: each.created_at)
    assert email.subject.startswith("Closes tomorrow: Backend ") and email.subject.endswith(
        ", and 1 more"
    )
    assert "You saved these 2 jobs and haven't applied yet." in email.plain
    assert "[x] Your letter is ready\n" in email.plain
    assert f"Send your application: {WEB}/applications/{second}\n" in email.plain
    assert f"Finish the application: {WEB}/applications/{third}\n" in email.plain

    # Nothing closes the day after, or by then they've sent it.
    async with app.state.sessionmaker() as session:
        assert await put_closing(session, settings, user_id, today + 3 * DAY) is None


@pytest.mark.parametrize(
    ("letter", "cv", "said"),
    [
        (None, None, [("There's no letter yet", False)]),
        ("writing", None, [("A letter is being written", False)]),
        ("draft", "writing", [("Your letter needs a last look", False)]),
        (
            "approved",
            "ready",
            [("Your letter is ready", True), ("Your CV for this job is ready", True)],
        ),
        (
            "approved",
            "open",
            [
                ("Your letter is ready", True),
                ("There are suggestions for your CV to look at", False),
            ],
        ),
    ],
)
def test_what_is_done_for_a_job(letter: Any, cv: Any, said: list[tuple[str, bool]]) -> None:
    now = datetime.now(UTC)
    found = what_is_done(letter and Standing(letter, now), cv and CvStanding(cv, now))
    assert list(found) == said


# The evening before an interview


async def invited(app: FastAPI, application_id: uuid.UUID, on: date, **said: Any) -> None:
    """They wrote it down the day before yesterday."""
    row = {"name": "Technical interview", "created_at": datetime.now(UTC) - 2 * DAY} | said
    async with app.state.sessionmaker() as session:
        session.add(Interview(application_id=application_id, held_on=on, **row))
        await session.commit()


@pytest.mark.db
async def test_when_they_hear_about_an_interview(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    today = here()
    application = await save(app, user_id, ids[PIPELINES], stage="interview")
    await invited(app, application, today + DAY)

    async def due(now: datetime | None = None) -> int:
        async with app.state.sessionmaker() as session:
            return await queue_interviews(session, now or at(today, 18))

    assert [await due(at(today, *time)) for time in ((16, 59), (17, 0), (21, 59), (22, 0))] == [
        0, 1, 1, 0,
    ]  # fmt: skip
    assert await due(at(today - DAY, 18)) == 0 and await due(at(today + DAY, 18)) == 0
    async with app.state.sessionmaker() as session:
        assert await queue_interviews(session, at(today, 18)) == 1
        assert await queue_interviews(session, at(today, 18, 1)) == 0

    # They've only just written it down.
    await change(app, update(Interview).values(created_at=at(today, 17, 30)))
    assert await due() == 0 and await due(at(today, 18, 31)) == 1
    await change(app, update(Interview).values(created_at=at(today, 9)))
    await change(app, update(Application).values(stage="closed", outcome="rejected"))
    assert await due() == 0
    await change(app, update(Application).values(stage="interview", outcome=None))
    assert await due() == 1
    await change(app, update(Preferences).values(interview_enabled=False))
    assert await due() == 0


@pytest.mark.db
async def test_what_they_hear_about_it(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    today = here()
    application = await save(app, user_id, ids[SAUNAS], stage="interview")
    call = "https://teams.microsoft.com/l/meetup-join/19%3ameeting_abc"
    await invited(
        app, application, today + DAY, starts_at=time(13), minutes=60, kind="video", place=call,
        people=["Petra Salo, Team Lead", "Jari Koski"], notes="Meeting ID: 123 456",
    )  # fmt: skip
    async with app.state.sessionmaker() as session:
        assert await put_interviews(session, settings, user_id, today)
        assert await put_interviews(session, settings, user_id, today) is None
        # They hadn't looked at the page yet. Now it's there.
        prep = await session.get_one(InterviewPrep, application)
        assert (prep.status, prep.made_by, prep.problem) == ("ready", None, None)
    [email] = await emails(app, "interview")
    assert email.subject == "Tomorrow at 13:00: Technical interview at Borealis"
    page = f"{WEB}/applications/{application}/interview"
    assert (
        "Tomorrow, 13:00 to 14:00\n"
        "Technical interview\n"
        "Backend Engineer at Borealis.\n"
        "On Microsoft Teams, with Petra Salo (Team Lead) and Jari Koski.\n"
        "Meeting ID: 123 456\n"
        f"Open your preparation: {page}\n"
        f"Open Microsoft Teams: {call}\n"
    ) in email.plain
    first, across, gap, ask = (
        email.plain.index(each)
        for each in (
            "Your interview is tomorrow", "WHAT TO GET ACROSS", "IF THEY ASK ABOUT KUBERNETES",
            "WHAT TO ASK THEM",
        )
    )  # fmt: skip
    assert first < across < gap < ask
    assert "I haven't worked with Kubernetes yet" in email.plain
    assert "You get one of these the evening before an interview." in email.plain
    assert "Stop these emails" in email.html

    # Two on one day are for different employers. Each has its own page.
    other = await save(app, user_id, ids[PIPELINES], stage="interview")
    await invited(app, application, today + 2 * DAY, name="Final interview", starts_at=time(15))
    await invited(
        app, other, today + 2 * DAY, name="First call", starts_at=time(9, 30), kind="on_site",
        place="Kalevankatu 12, Helsinki",
    )  # fmt: skip
    async with app.state.sessionmaker() as session:
        assert await put_interviews(session, settings, user_id, today + DAY)
        assert await put_interviews(session, settings, user_id, today + 3 * DAY) is None
    [_, email] = sorted(await emails(app, "interview"), key=lambda each: each.created_at)
    assert email.subject == "Tomorrow at 09:30: First call at Acme, and 1 more"
    assert "WHAT TO GET ACROSS" not in email.plain
    assert email.plain.index("First call\n") < email.plain.index("Final interview\n")
    assert "api=1&query=Kalevankatu+12%2C+Helsinki" in email.plain


@pytest.mark.db
async def test_what_to_take_along(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    application = await save(app, user_id, ids[SAUNAS], stage="interview")
    await invited(app, application, here() + DAY, kind="on_site", place="Satamakatu 4, Tampere")
    async with app.state.sessionmaker() as session:
        session.add(
            Attachment(
                user_id=user_id, kind="work_certificate", issuer="Tuulikello Oy", file_name="t.pdf",
                size_bytes=1, pages=1, sha256="a" * 64, storage_path="a", plain_text="",
            )
        )  # fmt: skip
        assert await put_interviews(session, settings, user_id, here())
    [email] = await emails(app, "interview")
    along = email.plain[email.plain.index("WHAT TO TAKE ALONG") : email.plain.index("WHAT TO GET")]
    assert [line for line in along.splitlines() if line] == [
        "WHAT TO TAKE ALONG",
        "Your letter and your CV",
        "Work certificate, Tuulikello",
        "Print all of it:",
        f"{WEB}/applications/{application}/interview",
    ]


@pytest.mark.db
async def test_a_task_is_due(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    application = await save(app, user_id, ids[SAUNAS], stage="interview")
    await invited(app, application, here() + DAY, name="Take-home task", kind="task")
    async with app.state.sessionmaker() as session:
        assert await put_interviews(session, settings, user_id, here())
    [email] = await emails(app, "interview")
    assert email.subject == "Due tomorrow: Take-home task for Borealis"
    assert "It's due tomorrow" in email.plain and "WHAT TO GET ACROSS" not in email.plain


# The week


def a_friday() -> date:
    """This one, or the last one."""
    return here() - timedelta(days=(here().isoweekday() - FRIDAY) % 7)


@pytest.mark.db
async def test_when_the_week_goes_out(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    friday = a_friday()

    async def due(now: datetime) -> int:
        async with app.state.sessionmaker() as session:
            return await queue_weeks(session, now)

    times = ((15, 59), (16, 0), (20, 59), (21, 0))
    assert [await due(at(friday, *time)) for time in times] == [0, 1, 1, 0]
    assert [await due(at(friday + days * DAY, 18)) for days in range(1, 8)] == [0] * 6 + [1]
    async with app.state.sessionmaker() as session:
        assert await queue_weeks(session, at(friday, 16)) == 1
        assert await queue_weeks(session, at(friday, 17)) == 0
    # It's still morning where they are.
    await change(app, update(Preferences).values(timezone="America/New_York"))
    assert await due(at(friday, 16)) == 0
    await change(app, update(Preferences).values(timezone="Europe/Helsinki", weekly_enabled=False))
    assert await due(at(friday, 16)) == 0
    # Somebody who hasn't been here for a month has moved on.
    await change(app, update(Preferences).values(weekly_enabled=True))
    await change(app, update(Profile).values(last_seen_at=at(friday - 29 * DAY, 16)))
    assert await due(at(friday, 16)) == 0


@pytest.mark.db
async def test_what_the_week_says(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    today, now = here(), datetime.now(UTC)

    async def write(day: date = today) -> Email | None:
        async with app.state.sessionmaker() as session:
            await put_week(session, settings, user_id, day)
        found = await emails(app, "week")
        return next((each for each in found if each.key.endswith(f":{day}")), None)

    # They came in long ago, nothing was picked, and there's nothing on the board.
    await change(app, update(Job).values(first_seen_at=now - 30 * DAY, listed_at=now - 30 * DAY))
    assert await write() is None

    notes = [asdict(JobNote(ids[each], WHY)) for each in (PIPELINES, SAUNAS)]
    async with app.state.sessionmaker() as session:
        run_id = uuid.uuid4()
        session.add(
            AgentRun(
                id=run_id, chat_id=run_id, user_id=user_id, scheduled=True, goal="",
                status="done", answer={"text": "", "jobs": notes}, created_at=now - HOUR,
            )
        )  # fmt: skip
        await session.commit()
    sent = await save(
        app, user_id, ids[FERRIES], stage="interview", applied_on=today - DAY,
        next_step="Call Laura", next_on=today + 2 * DAY,
    )  # fmt: skip
    # What they've saved already needs no reminding. This one was dragged to Interview by mistake
    # and back again, so nothing was sent and nobody has answered.
    back = await save(app, user_id, ids[SAUNAS], applied_on=today)
    async with app.state.sessionmaker() as session:
        for application_id in (sent, back):
            session.add(
                ApplicationEvent(
                    application_id=application_id, kind="stage", stage="interview", at=now
                )
            )
        await session.commit()

    email = await write()
    assert email and email.subject == "Your week: 1 application sent, 1 answer"
    plain = email.plain
    assert plain.startswith("Your week, Mira\n")
    assert "You sent 1 application, and 1 employer answered." in plain
    assert "\n1 application sent\n1 answer\n" in plain and "\n0 " not in plain
    [_, still_open] = plain.split("PICKED FOR YOU, AND STILL OPEN\n\n")
    assert still_open.startswith("Data Engineer\nAcme, Helsinki. Fit ") and WHY in still_open
    assert "Backend Engineer\nBorealis" not in plain
    assert "Call Laura\nBackend Developer, Acme\n" in plain
    assert f"Open your board:\n{WEB}/applications\n" in plain
    assert "You get this on Fridays at 16:00, when there's something to say." in plain


@pytest.mark.parametrize(
    ("week", "said"),
    [
        (Week(3, 1, 0, 1, 0, ()), "You sent 1 application this week."),
        (Week(3, 5, 2, 1, 0, ()), "You sent 5 applications, and 2 employers answered."),
        (Week(3, 0, 1, 1, 0, ()), "1 employer answered you this week."),
        (Week(0, 0, 0, 1, 4, ()), "A quiet week. This is what's next."),
        (
            Week(9, 0, 0, 0, 4, ((None, None),)),  # pyright: ignore[reportArgumentType]
            "We picked 4 jobs for you this week, and 1 of them is still open.",
        ),
    ],
)
def test_the_week_in_a_sentence(week: Week, said: str) -> None:
    assert in_a_sentence(week) == said


# The welcome


@pytest.mark.db
async def test_the_welcome(
    app: FastAPI, settings: Settings, mail: MailServer, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    ours, now = mail.settings(settings), datetime.now(UTC)
    # Nobody who was here before gets one.
    async with app.state.sessionmaker() as session:
        assert await put_welcomes(session, ours) == 0
    # It comes once, also to those who don't want any others.
    off = dict.fromkeys(
        ("digest_enabled", "alerts_enabled", "closing_enabled", "weekly_enabled"), False
    )
    await change(app, update(Profile).values(created_at=now), update(Preferences).values(**off))
    for _ in range(2):
        await tick(app, ours)
    [got] = mail.got
    assert (got["To"], got["Subject"]) == (
        "mira@example.com",
        "Welcome to Landswell: three things to do first",
    )
    plain = part(got, "plain")
    assert "1. Upload your CV\n" in plain and f"\n{WEB}/documents\n" in plain
    assert "The daily email comes at 7:00\n" in plain and "You get this once" in plain
    # There's nothing to stop.
    assert got["List-Unsubscribe"] is None and "Stop these emails" not in plain

    # The demo's visitors have no address.
    async with app.state.sessionmaker() as session:
        await session.execute(update(Profile).values(email=None))
        assert await put_welcomes(session, ours, now) == 0
