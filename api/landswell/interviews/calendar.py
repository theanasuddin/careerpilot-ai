"""An interview as a file that every calendar can open."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from landswell.db.models import Interview
from landswell.interviews.planned import DUE, USUALLY, clock, length_label

# In bytes, and without the line break.
_LONGEST_LINE = 75


def as_calendar(interview: Interview, *, company: str, job: str, zone: str, page: str) -> str:
    """`page` is the address of the preparation."""
    about = [f"{job} at {company}"]
    if interview.people:
        about.append(f"With {'; '.join(interview.people)}")
    if interview.minutes:
        about.append(f"It takes {length_label(interview.minutes)}.")
    if interview.notes:
        about.append(interview.notes)
    about.append(f"Your preparation: {page}")
    changed = int((interview.updated_at - interview.created_at).total_seconds() // 60)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Landswell//Interviews//EN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{interview.id}@landswell",
        # A calendar that has it already takes the one with the higher number.
        f"SEQUENCE:{changed}",
        f"DTSTAMP:{_moment(interview.updated_at)}",
        *_when(interview, ZoneInfo(zone)),
        f"SUMMARY:{_escaped(_title(interview, company))}",
        *([f"LOCATION:{_escaped(interview.place)}"] if interview.place else []),
        f"DESCRIPTION:{_escaped('\n'.join(about))}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "".join(f"{_folded(line)}\r\n" for line in lines)


def _title(interview: Interview, company: str) -> str:
    until = interview.starts_at if interview.kind in DUE else None
    return f"{interview.name}, {company}" + (f" (until {clock(until)})" if until else "")


def _when(interview: Interview, zone: ZoneInfo) -> list[str]:
    day = interview.held_on
    if interview.starts_at is None or interview.kind in DUE:
        # The whole day, up to the next one.
        return [f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + _A_DAY:%Y%m%d}"]
    begins = datetime.combine(day, interview.starts_at, zone).astimezone(UTC)
    ends = begins + timedelta(minutes=interview.minutes or USUALLY)
    return [f"DTSTART:{_moment(begins)}", f"DTEND:{_moment(ends)}"]


_A_DAY = timedelta(days=1)


def _moment(at: datetime) -> str:
    return f"{at.astimezone(UTC):%Y%m%dT%H%M%SZ}"


def _escaped(text: str) -> str:
    text = text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return "\\n".join(text.splitlines())


def _folded(line: str) -> str:
    """A line that's too long goes on after a break and a space, and no letter gets cut."""
    pieces, room = [""], _LONGEST_LINE
    for letter in line:
        size = len(letter.encode())
        if size > room:
            pieces.append("")
            # The space counts too.
            room = _LONGEST_LINE - 1
        pieces[-1] += letter
        room -= size
    return "\r\n ".join(pieces)
