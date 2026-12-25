"""What an invitation to an interview says. All of these are made up."""

from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from landswell.interviews.invitation import Invitation, Moment, read_invitation

# A Tuesday
NOW = datetime(2026, 12, 22, 9, 30, tzinfo=ZoneInfo("Europe/Helsinki"))


def read(text: str, **options: Any) -> Invitation:
    return read_invitation(text, NOW, **options)


BY_EMAIL = """From: Neea Turunen <neea.turunen@example.com>
Sent: Tuesday, 22 December 2026 9.14
To: Mira Lind
Subject: Invitation to an interview

Hi Mira,

Thanks for your application on 14 December! We'd like to invite you to a technical interview on
Thursday 14 January at 13:00-14:30 (EET) on Microsoft Teams.

You'll meet Petra Salo (Team Lead) and Joonas Virta, our CTO. Please bring an example of a data
model you're proud of. Please confirm by 4 January.

Join the meeting: https://teams.microsoft.com/l/meetup-join/19%3ameeting_abc/0?context=1.

Best regards,
Neea Turunen
Talent Acquisition Partner
https://hiillos.example/privacy
"""


def test_reads_an_email() -> None:
    said = read(BY_EMAIL)
    assert said.name == "Technical interview"
    assert said.kind == "video"
    assert said.moments == (Moment(date(2027, 1, 14), time(13), 90),)
    assert said.place == "https://teams.microsoft.com/l/meetup-join/19%3ameeting_abc/0?context=1"
    assert said.people == ("Petra Salo, Team Lead", "Joonas Virta, CTO")
    assert said.remarks == ()


FINNISH = """Hei Mira,

kiitos hakemuksestasi! Haluaisimme kutsua sinut ensimmäiseen haastatteluun torstaina 14.1. klo
13.00\u201314.00 toimistollemme osoitteeseen Satamakatu 5 A, 33200 Tampere. Paikalla ovat Petra
Salo (tiiminvetäjä) ja Joonas Virta. Haastattelu kestää noin tunnin.

Ystävällisin terveisin
Neea Turunen
"""


def test_reads_finnish() -> None:
    said = read(FINNISH)
    assert said.name == "First interview"
    assert said.kind == "on_site"
    assert said.moments == (Moment(date(2027, 1, 14), time(13), 60),)
    assert said.place == "Satamakatu 5 A, 33200 Tampere"
    assert [person.split(",")[0] for person in said.people] == ["Petra Salo", "Joonas Virta"]


def moment(
    day: int, hour: int | None = None, minute: int = 0, *, minutes: int | None = None
) -> Moment:
    """In January 2027."""
    return Moment(date(2027, 1, day), None if hour is None else time(hour, minute), minutes)


@pytest.mark.parametrize(
    ("text", "moments"),
    [
        ("Your interview is on Thursday, January 14, 2027 at 1:30 PM - 2:15 PM",
         [moment(14, 13, 30, minutes=45)]),
        ("Invitation: Interview, Backend Developer @ Thu 14 Jan 2027 14:00 - 15:00 (EET)",
         [moment(14, 14, minutes=60)]),
        ("14:00 - 14:30, Thursday, 14 January 2027 (Eastern European Time)",
         [moment(14, 14, minutes=30)]),
        ("Could we talk at 10 on Thursday 14 January? It takes 45 minutes.",
         [moment(14, 10, minutes=45)]),
        ("Date: 14.1.2027\nTime: 9.15\nPlace: Satamakatu 5, Tampere", [moment(14, 9, 15)]),
        ("Aika: to 14.1. klo 9-10", [moment(14, 9, minutes=60)]),
        ("2027-01-14 13:00", [moment(14, 13)]),
        ("The interview is on 14/01/2027 at 13:00", [moment(14, 13)]),
        ("The interview is on 01/14/2027 at 1pm", [moment(14, 13)]),
        ("We'd like to meet you on 14 January.", [moment(14)]),
        ("From 11 to 1 pm on 14 January", [moment(14, 11, minutes=120)]),
        ("Välkommen på intervju torsdag 14 januari kl. 13.00\u201314.00",
         [moment(14, 13, minutes=60)]),
        ("Gespräch am Donnerstag, 14. Januar um 13 Uhr", [moment(14, 13)]),
        # Several to choose from
        ("Would Tuesday 12 January at 14:00 or Wednesday 13 January at 10:00 suit you?",
         [moment(12, 14), moment(13, 10)]),
        ("Which one suits you: Tue 12 Jan 14:00, Tue 12 Jan 15:30, Wed 13 Jan 10:00?",
         [moment(12, 14), moment(12, 15, 30), moment(13, 10)]),
        ("- 12.1. klo 13 tai 15\n- 13.1. klo 9", [moment(12, 13), moment(13, 9)]),
        # Without a month
        ("Does Tuesday the 12th at 14:00 suit you for a 30-minute call?",
         [moment(12, 14, minutes=30)]),
        # What isn't when it is
        ("Please reply by 4 January. The interview is on 14 January at 13:00.", [moment(14, 13)]),
        ("You applied on 23 December. Let's meet on 14 January at 13:00.", [moment(14, 13)]),
        ("Join 10 minutes early. 14 January, 13:00. There are 3 rounds.", [moment(14, 13)]),
        ("Call +358 40 123 4567 on 14 January at 13.", [moment(14, 13)]),
        ("Thank you for applying!", []),
    ],
)  # fmt: skip
def test_finds_the_day_and_the_time(text: str, moments: list[Moment]) -> None:
    assert list(read(text).moments) == moments


@pytest.mark.parametrize(
    ("text", "on", "at"),
    [
        ("I'll call you tomorrow at 10.", date(2026, 12, 23), time(10)),
        ("Can we talk today at 15:30?", date(2026, 12, 22), time(15, 30)),
        ("Let's talk on Monday at 10.", date(2026, 12, 28), time(10)),
        ("Sopisiko sinulle torstaina klo 12?", date(2026, 12, 24), time(12)),
        # A day of the week is in the next seven days, and never today.
        ("Does Tuesday at 9:00 work?", date(2026, 12, 29), time(9)),
    ],
)
def test_counts_from_today(text: str, on: date, at: time) -> None:
    assert read(text).moments == (Moment(on, at),)


def test_puts_their_time_on_the_persons_clock() -> None:
    said = read("Interview on 14 January, 13:00-14:00 CET, on Teams.")
    assert said.moments == (moment(14, 14, minutes=60),)
    assert said.remarks == ("They wrote 13:00 CET, which is 14:00 for you.",)
    late = read("Final interview: 14 January at 23:30 GMT")
    assert late.moments == (moment(15, 1, 30),)
    assert read("14 January at 13:00 (UTC+02:00) Helsinki").moments == (moment(14, 13),)
    assert read("14 January at 13:00 UTC").moments == (moment(14, 15),)


def test_says_when_the_weekday_is_another_one() -> None:
    said = read("See you on Friday 14 January 2027 at 13:00!")
    assert said.moments == (moment(14, 13),)
    assert said.remarks == (
        "They wrote Friday, but 14 January 2027 is a Thursday. Ask them which one they mean.",
    )


@pytest.mark.parametrize(
    ("text", "kind", "place"),
    [
        ("Join on Teams.\nMeeting ID: 312 456 789 12\nPasscode: aB3dEf", "video",
         "Microsoft Teams, meeting ID 312 456 789 12, passcode aB3dEf"),
        ("We'll meet on Google Meet: https://meet.google.com/abc-defg-hij", "video",
         "https://meet.google.com/abc-defg-hij"),
        ("The interview is a Teams call with Petra Salo.", "video", "Microsoft Teams"),
        ("Haastattelu pidetään Teamsissa.", "video", "Microsoft Teams"),
        ("Our recruiter will call you.", "phone", None),
        ("Please call +358 40 123 4567 at 10.", None, None),
        ("A phone interview. Call us at 040 123 4567.", "phone", "040 123 4567"),
        ("You're welcome to our office. Address: Itämerenkatu 11-13, Helsinki", "on_site",
         "Itämerenkatu 11-13, Helsinki"),
        ("Come to our office at Vasagatan 11, 111 20 Stockholm.", "on_site",
         "Vasagatan 11, 111 20 Stockholm"),
        ("Location: Technopolis, Kalevantie 2, 33100 Tampere", "on_site",
         "Technopolis, Kalevantie 2, 33100 Tampere"),
        ("Please record your answers by 4 January: https://app.recright.example/x", "recorded",
         "https://app.recright.example/x"),
        ("Do the take-home task by 4 January.", "task", None),
        ("Before we meet at our office, there's a short coding task.", "on_site", None),
        ("Our teams work with Kafka.", None, None),
    ],
)  # fmt: skip
def test_finds_where_it_is(text: str, kind: str | None, place: str | None) -> None:
    said = read(text)
    assert (said.kind, said.place) == (kind, place)


def test_the_last_day_counts_for_a_recording_or_a_task() -> None:
    said = read("Please record your answers to five questions by 4 January 2027.")
    assert (said.kind, said.moments) == ("recorded", (moment(4),))
    said = read("Here's the take-home task. Send it back by Monday 4 January at 16:00.")
    assert (said.kind, said.moments) == ("task", (moment(4, 16),))


@pytest.mark.parametrize(
    ("text", "people"),
    [
        ("The interview is with Petra Salo and Joonas Virta.", ["Petra Salo", "Joonas Virta"]),
        ("Interviewers:\n- Petra Salo, Team Lead\n- Joonas Virta, CTO",
         ["Petra Salo, Team Lead", "Joonas Virta, CTO"]),
        ("Guests: Mira Lind, Petra Salo", ["Petra Salo"]),
        ("You'll have a chat with me on Teams.\n\nBest regards,\nNeea Turunen", ["Neea Turunen"]),
        ("I'll call you on Monday.\n\nBest regards,\nNeea Turunen\nRecruiter",
         ["Neea Turunen, Recruiter"]),
        ("We'd like to meet you on Google Meet.\n\nBest regards,\nNeea Turunen", []),
        ("Meet our Head of Data Annika Ruohonen on Teams.", ["Annika Ruohonen, Head of Data"]),
    ],
)  # fmt: skip
def test_finds_who_will_be_there(text: str, people: list[str]) -> None:
    assert list(read(text, me="Mira Lind").people) == people


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("We'd like to have a short intro call with you.", "First call"),
        ("Welcome to the second round!", "Second interview"),
        ("Kutsu tekniseen haastatteluun", "Technical interview"),
        ("Before the final interview you'll meet the data team.", "Final interview"),
        ("Come and meet the team!", "Meet the team"),
        ("We'd like to interview you.", None),
    ],
)
def test_finds_what_its_called(text: str, name: str | None) -> None:
    assert read(text).name == name


def test_keeps_what_they_ask_for() -> None:
    said = read(
        "See you on 14 January at 13:00. Please bring your laptop. Prepare a short talk about a "
        "project of yours. We look forward to it!"
    )
    assert said.notes == "Please bring your laptop.\nPrepare a short talk about a project of yours."


@pytest.mark.parametrize(
    ("sentence", "asks"),
    [
        ("Please have a code sample ready that you'd like to talk about.", True),
        ("Have a pen at hand.", True),
        ("Think of a project you'd like to show us.", True),
        ("Take a look at our engineering blog before the call.", True),
        ("Prepare", False),
        ("Have a nice weekend!", False),
        ("Have a look at the calendar invite, it has the link.", False),
        ("Bring it on!", False),
    ],
)
def test_what_they_ask_for(sentence: str, asks: bool) -> None:
    said = read(f"See you on 14 January at 13:00.\n\n{sentence}\n\nBest, Petra")
    assert said.notes == (sentence if asks else None)


def test_reads_a_day_with_several_talks_as_one() -> None:
    said = read(
        "Your on-site interview is at our office (Satamakatu 16, 33200 Tampere) on Wednesday, "
        "January 13th from 9:00 AM to 12:30 PM EET.\n"
        "9:00 AM - 10:00 AM: System design with Petra Salo, Staff Engineer\n"
        "10:00 AM - 11:00 AM: Coding with Joonas Virta, Senior Engineer\n"
    )
    assert said.moments == (moment(13, 9, minutes=210),)
    assert said.people == ("Petra Salo, Staff Engineer", "Joonas Virta, Senior Engineer")
    assert said.place == "Satamakatu 16, 33200 Tampere"


def test_a_moved_interview_is_on_the_new_day() -> None:
    said = read(
        "Unfortunately Petra can't make it on 14 January at 13:00, so we have to move your "
        "interview to Friday 15 January at 9:00."
    )
    assert said.moments == (moment(15, 9),)


def test_reads_a_table_without_colons() -> None:
    said = read(
        "Date\nThursday 14 January 2027\nTime\n13:00\nDuration\n45 minutes\nLocation\nOnline, link "
        "will be sent separately\nInterviewers\nPetra Salo, Data Team Lead\nJoonas Virta, CTO"
    )
    assert (said.kind, said.moments) == ("video", (moment(14, 13, minutes=45),))
    assert said.people == ("Petra Salo, Data Team Lead", "Joonas Virta, CTO")


def test_american_time_is_put_on_the_persons_clock() -> None:
    said = read("Interview with the team on 1/14/2027 at 10am EST via Zoom.")
    assert said.moments == (moment(14, 17),)
    assert said.remarks == ("They wrote 10:00 EST, which is 17:00 for you.",)


def test_nothing_in_it_is_no_mistake() -> None:
    assert read("") == Invitation()
    assert read("Thanks for your message! We'll be in touch.") == Invitation()
