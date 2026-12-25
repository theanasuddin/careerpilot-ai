"""What an invitation to an interview says, so that nobody has to type it over.

"Thursday 14 January at 13:00-14:00 EET, on Teams, with Petra Salo (Team Lead)". Rules read it.
Whatever they aren't sure of stays empty, and the person sees all of it before it's saved.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

from landswell.interviews.planned import Kind, clock
from landswell.reading.dates import NamedDay, days_in
from landswell.reading.people import Name, names_in, role_of

LONGEST = 20_000
MOST_MOMENTS = 6
MOST_PEOPLE = 6
_MOST_REQUESTS = 3


@dataclass(frozen=True)
class Moment:
    on: date
    at: time | None = None
    minutes: int | None = None


@dataclass(frozen=True)
class Invitation:
    name: str | None = None
    kind: Kind | None = None
    # Some offer several times to choose from.
    moments: tuple[Moment, ...] = ()
    place: str | None = None
    # "Petra Salo, Team Lead"
    people: tuple[str, ...] = ()
    # What they ask for: "Please bring your laptop."
    notes: str | None = None
    # What's worth a second look: "They wrote 13:00 CET, which is 14:00 on your clock."
    remarks: tuple[str, ...] = ()


def read_invitation(text: str, now: datetime, *, me: str | None = None) -> Invitation:
    """`now` is on the person's own clock, with its time zone. `me` is their name, which a
    calendar puts among the guests."""
    text = re.sub(r"[^\S\n]+", " ", text[:LONGEST].replace("\r\n", "\n"))
    text = _HEADERS.sub("", text)
    text = _WRAPPED.sub(" ", text)
    text = _NOON.sub("12:00", text)
    kind = _kind(text)
    moments, remarks = _moments(text, now, until=kind in ("recorded", "task"))
    return Invitation(
        name=_name(text),
        kind=kind,
        moments=moments,
        place=_place(text, kind),
        people=tuple(_people(text, me)),
        notes=_requests(text),
        remarks=remarks,
    )


# Emails break their lines in the middle of a sentence.
_WRAPPED = re.compile(
    r"(?<=[^\n]{60})(?<![.!?:])\n(?=[^\W_])(?!\d\d?[:.]\d\d\b)|(?<=\bklo)\n|(?<=\bat)\n"
)
_NOON = re.compile(r"\b(?:noon|midday)\b", re.IGNORECASE)


# When: the days

_WEEKDAYS = {
    name: number
    for number, names in enumerate(
        (
            "monday mon maanantaina maanantai ma måndag montag",
            "tuesday tue tues tiistaina tiistai ti tisdag dienstag",
            "wednesday wed keskiviikkona keskiviikko ke onsdag mittwoch",
            "thursday thu thur thurs torstaina torstai to torsdag donnerstag",
            "friday fri perjantaina perjantai pe fredag freitag",
            "saturday sat lauantaina lauantai la lördag samstag",
            "sunday sun sunnuntaina sunnuntai su söndag sonntag",
        )
    )
    for name in names.split()
}
_NAMES_OF_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_ANY_DAY = "|".join(sorted(_WEEKDAYS, key=len, reverse=True))
# On their own only the long ones count: "to" and "sun" are words as well.
_LONG_DAY = "|".join(name for name in _WEEKDAYS if len(name) > 5)
_DAY_BEFORE = re.compile(rf"\b({_ANY_DAY})\b\.?,?\s?(?:the\s)?$", re.IGNORECASE)
_DAY_AFTER = re.compile(rf"\s?[,(]?\s?({_LONG_DAY})\b", re.IGNORECASE)
_NUMBERED = re.compile(
    rf"\b(?P<weekday>{_LONG_DAY}),?\s(?:the\s)?(?P<day>\d{{1,2}})(?:st|nd|rd|th)\b", re.IGNORECASE
)
_WEEKDAY = re.compile(rf"\b({_LONG_DAY})\b", re.IGNORECASE)
_TOMORROW = re.compile(r"\b(?:tomorrow|huomenna|imorgon|i morgon)\b", re.IGNORECASE)
_TODAY = re.compile(r"\b(?:today|tänään|idag|i dag|heute)\b", re.IGNORECASE)

# The head of the email: "Sent: Tue 22 December 2026 10:14", and "On 22 Dec 2026, Petra wrote:"
_FIELD = (
    r"(?:from|to|cc|subject|sent|received|lähettäjä|vastaanottaja|kopio|aihe|lähetetty|från|till|"
    r"kopia|ämne|skickat|von|an|betreff|gesendet)"
)
_HEADERS = re.compile(
    rf"^[>\s*]{{0,6}}{_FIELD}\*?\s?:.{{0,300}}$|"
    rf"^[>\s*]{{0,6}}(?:date|päivämäärä|päiväys|datum)\*?\s?:.{{0,100}}$"
    rf"(?=\n[>\s*]{{0,6}}{_FIELD}\*?\s?:)|"
    r"^.{0,200}\b(?:wrote|kirjoitti|skrev|schrieb)\s?:$",
    re.IGNORECASE | re.MULTILINE,
)
# "Please reply by 5 January"
_UNTIL = re.compile(
    r"\b(?:by|before|until|no later than|latest|deadline|viimeistään|senast|bis|spätestens)\W"
    r"(?:\w+\W+){0,2}$",
    re.IGNORECASE,
)
_UNTIL_AFTER = re.compile(r"\W{1,2}(?:mennessä|at the latest|asti)\b", re.IGNORECASE)
_LONG_PAST = re.compile(
    r"\b(?:applied|application|applying|hakemuksesi|born|founded|since|received)\b"
    r"(?:\W+\w+){0,4}\W+$",
    re.IGNORECASE,
)
# "Petra can't make it on 14 January, so we'd like to move the interview to the 15th."
_NOT_ANY_MORE = re.compile(
    r"\b(?:can(?:'t|\u2019t|not)|unable|instead of|rather than|original(?:ly)?|moved? (?:it )?from|"
    r"cancel\w*|peru\w*)\b[^.!?\n]{0,60}$",
    re.IGNORECASE,
)
# A day so far back is meant for next year.
_LONG_AGO = timedelta(days=60)


@dataclass(frozen=True)
class _Day:
    start: int
    end: int
    on: date
    # "Thursday", when that isn't the day of the week it falls on.
    called: str | None = None
    # Whether it's a day that they take back.
    off: bool = False


def _days(text: str, today: date, *, until: bool) -> list[_Day]:
    """The days that are still to come, in the order of the text. `until` when the last day to
    do something is what counts."""
    found: list[_Day] = []
    for named in days_in(text):
        before, after = text[max(0, named.start - 60) : named.start], text[named.end :][:30]
        if _LONG_PAST.search(before):
            continue
        if not until and (_UNTIL.search(before) or _UNTIL_AFTER.match(after)):
            continue
        said = _DAY_BEFORE.search(before)
        weekday = said or _DAY_AFTER.match(after)
        start = named.start - len(said[0]) if said else named.start
        if day := _in_the_year(named, today, weekday and _WEEKDAYS[weekday[1].lower()]):
            called = weekday and _WEEKDAYS[weekday[1].lower()]
            odd = called is not None and called != day.weekday()
            found.append(
                _Day(start, named.end, day, _NAMES_OF_DAYS[called] if odd and called else None)
            )
    for match in _NUMBERED.finditer(text):
        if _overlaps(found, match) or (not until and _UNTIL.search(text[: match.start()][-60:])):
            continue
        if day := _numbered(int(match["day"]), _WEEKDAYS[match["weekday"].lower()], today):
            found.append(_Day(match.start(), match.end(), day))
    if not found:
        found = list(_said_from_today(text, today, until=until))
    found = sorted((day for day in found if day.on >= today), key=lambda day: day.start)
    return [
        replace(day, off=_NOT_ANY_MORE.search(text[: day.start][-100:]) is not None)
        for day in found
    ]


def _overlaps(days: Sequence[_Day], match: re.Match[str]) -> bool:
    return any(day.start < match.end() and match.start() < day.end for day in days)


def _in_the_year(named: NamedDay, today: date, weekday: int | None) -> date | None:
    """Most invitations leave the year out. In December, a day in January is next year's."""
    if named.month > 12 and named.day and named.day <= 12:
        # "01/14/2027" is how Americans write the 14th.
        named = replace(named, month=named.day, day=named.month)
    if named.month > 12:
        return None
    if named.year:
        return named.in_year(named.year)
    days = [day for year in (today.year, today.year + 1) if (day := named.in_year(year))]
    ahead = [day for day in days if day >= today]
    fits = [day for day in ahead if day.weekday() == weekday]
    if fits:
        return fits[0]
    return next((day for day in days if day >= today - _LONG_AGO), None)


def _numbered(number: int, weekday: int, today: date) -> date | None:
    """ "Tuesday the 12th" is the next 12th that's a Tuesday, within some weeks."""
    for ahead in range(62):
        day = today + timedelta(days=ahead)
        if day.day == number and day.weekday() == weekday:
            return day
    return None


def _said_from_today(text: str, today: date, *, until: bool) -> Iterator[_Day]:
    for says, days in ((_TODAY, 0), (_TOMORROW, 1)):
        for match in says.finditer(text):
            yield _Day(match.start(), match.end(), today + timedelta(days=days))
    for match in _WEEKDAY.finditer(text):
        if until or not _UNTIL.search(text[: match.start()][-60:]):
            ahead = (_WEEKDAYS[match[1].lower()] - today.weekday()) % 7 or 7
            yield _Day(match.start(), match.end(), today + timedelta(days=ahead))


# When: the times

_HOUR = r"(?:[01]?\d|2[0-3])"
_MARK = r"(?:\b(?:at|from|between|klo|kello|kl|um|ab)\b\.?|@)\s?"
_TO = r"\s?(?:-|\u2013|\u2014|to|till|until|and|bis)\s?"
_CLOCK = re.compile(
    # "13:00-14:00", "1:30 pm", "klo 13.00", "at 13", "from 1 to 2 pm"
    rf"(?P<mark>{_MARK})?(?<![\d.:/+-])(?P<hour>{_HOUR})(?:[:.](?P<minute>[0-5]\d))?(?![\d/%])"
    r"(?:\s?(?P<half>[ap]\.?m\b\.?))?"
    rf"(?:{_TO}(?:(?:klo|kello|at)\b\.?\s?)?"
    rf"(?P<to_hour>{_HOUR})(?:[:.](?P<to_minute>[0-5]\d))?(?![\d/%])"
    r"(?:\s?(?P<to_half>[ap]\.?m\b\.?))?)?",
    re.IGNORECASE,
)
_NOT_A_CLOCK = re.compile(
    r"^\s?(?:st|nd|rd|th|min|h\b|hours?|hrs?|tun|tim|days?|weeks?|months?|years?|people|persons?|"
    r"rounds?|stages?|steps?|questions?|%|€|\$|x\b|[A-Z]\b(?!M))",
    re.IGNORECASE,
)
_ZONES = (
    (re.compile(r"\bEES?T\b|\bEastern European|Helsinki|Finnish time|Suomen aikaa"), "Helsinki"),
    (
        re.compile(
            r"\bCES?T\b|\bCentral European|(?:Stockholm|Swedish|Berlin|German|Copenhagen|Danish|"
            r"Oslo|Amsterdam|Paris|Madrid|Warsaw|Zurich) time"
        ),
        "Stockholm",
    ),
    (re.compile(r"\bBST\b|\bGMT\b(?!\s?[+-]\d)|(?:UK|London|British|Irish|Dublin) time"), "London"),
    (re.compile(r"\bE[SD]?T\b"), "America/New_York"),
    (re.compile(r"\bC[SD]T\b"), "America/Chicago"),
    (re.compile(r"\bP[SD]?T\b"), "America/Los_Angeles"),
)
_OFFSET = re.compile(r"\b(?:UTC|GMT)\s?([+-])\s?(\d{1,2})(?::?([0-5]\d))?\b|\bUTC\b")


@dataclass(frozen=True)
class _Time:
    start: int
    end: int
    at: time
    minutes: int | None
    zone: tzinfo | None
    # "13:00 CET"
    said: str


def _times(text: str, days: Sequence[_Day]) -> Iterator[_Time]:
    dates = [(named.start, named.end) for named in days_in(text)]
    dates += [(day.start, day.end) for day in days]
    for match in _CLOCK.finditer(text):
        start = match.start("hour")
        if any(first <= start < last for first, last in dates):
            continue
        # "3 rounds" and "60 minutes" aren't times. "At 13", "13:00" and "1 pm" are.
        if not (match["minute"] or match["half"] or match["to_half"]) and (
            not match["mark"] or _NOT_A_CLOCK.match(text[match.end() :][:12])
        ):
            continue
        if begins := _as_time(match["hour"], match["minute"], match["half"] or match["to_half"]):
            ends = match["to_hour"] and _as_time(
                match["to_hour"], match["to_minute"], match["to_half"] or match["half"]
            )
            if ends and begins > ends and not match["half"]:
                # "From 11 to 1 pm" begins in the morning.
                begins = _as_time(match["hour"], match["minute"], None) or begins
            zone, called = _zone(text[match.end() :][:50])
            yield _Time(
                start,
                match.end(),
                begins,
                _between(begins, ends) if ends else None,
                zone,
                f"{clock(begins)} {called}" if called else clock(begins),
            )


def time_in(text: str) -> time | None:
    """The first time of day in a few words, whatever day it's for: "Interview at 13:00"."""
    return next((each.at for each in _times(text, ())), None)


def _as_time(hour: str, minute: str | None, half: str | None) -> time | None:
    hours = int(hour)
    if half:
        if not 1 <= hours <= 12:
            return None
        hours = hours % 12 + (12 if half[0].lower() == "p" else 0)
    return time(hours, int(minute or 0))


def _between(begins: time, ends: time) -> int | None:
    minutes = (ends.hour - begins.hour) * 60 + ends.minute - begins.minute
    return minutes if 0 < minutes <= _LONGEST_TALK else None


def _zone(after: str) -> tuple[tzinfo | None, str | None]:
    """Whose clock a time is on, when they say so, and what they call it."""
    after = after.split("\n")[0]
    # What stands behind the next time belongs to that one.
    after = re.split(r"\d\d?[:.]\d\d", after, maxsplit=1)[0] if "UTC" not in after else after
    if match := _OFFSET.search(after):
        hours = int(match[2] or 0) + int(match[3] or 0) / 60
        ahead = timedelta(hours=-hours if match[1] == "-" else hours)
        return (timezone(ahead), match[0]) if hours <= 14 else (None, None)
    for says, city in _ZONES:
        if match := says.search(after):
            return ZoneInfo(city if "/" in city else f"Europe/{city}"), match[0]
    return None, None


def _moments(
    text: str, now: datetime, *, until: bool
) -> tuple[tuple[Moment, ...], tuple[str, ...]]:
    days = _days(text, now.date(), until=until)
    if not days:
        return (), ()
    times = list(_times(text, days))
    length = _length(text)
    remarks: list[str] = []
    found: list[tuple[_Day, Moment]] = []
    for each in times:
        if day := _day_of(each, days, text):
            moment = Moment(day.on, each.at, each.minutes or length)
            if each.zone and now.tzinfo:
                # They said when it is where they are.
                there = datetime.combine(day.on, each.at, each.zone)
                here = there.astimezone(now.tzinfo)
                if here.utcoffset() != there.utcoffset():
                    moment = Moment(here.date(), here.time(), moment.minutes)
                    remarks.append(
                        f"They wrote {each.said}, which is {clock(here.time())} for you."
                    )
            found.append((day, moment))
    if not found:
        found = [(day, Moment(day.on, None, length)) for day in days]
    found = [each for each in found if not each[0].off] or found
    found = [each for each in found if not any(_inside(each[1], other) for _, other in found)]
    remarks += [
        f"They wrote {day.called}, but {day.on.day} {day.on:%B %Y} is a "
        f"{_NAMES_OF_DAYS[day.on.weekday()]}. Ask them which one they mean."
        for day in dict.fromkeys(day for day, _ in found)
        if day.called
    ]
    moments = tuple(dict.fromkeys(moment for _, moment in found))[:MOST_MOMENTS]
    return moments, tuple(dict.fromkeys(remarks))[:2]


def _inside(part: Moment, whole: Moment) -> bool:
    """ "9:00 to 12:30, first with Petra from 9:00 to 10:00" is one interview."""
    if part.on != whole.on or not (part.at and whole.at and whole.minutes) or part == whole:
        return False
    begins = _between(whole.at, part.at) or 0
    return part.at >= whole.at and begins + (part.minutes or 0) <= whole.minutes


# A time belongs to a day this near, in letters.
_NEAR = 160


def _day_of(at: _Time, days: Sequence[_Day], text: str) -> _Day | None:
    """The last day before a time, or the next one when the text begins with the time."""
    before = [day for day in days if day.end <= at.start and at.start - day.end <= _NEAR]
    if before:
        return before[-1]
    after = [day for day in days if day.start >= at.end]
    if after and "\n\n" not in text[at.end : after[0].start] and after[0].start - at.end <= _NEAR:
        return after[0]
    return None


_LONGEST_TALK = 10 * 60
_LENGTH = re.compile(
    r"\b(?:(?P<half>half an hour|puoli tuntia|puolisen tuntia|en halvtimme|eine halbe stunde)|"
    r"(?P<one>an hour|one hour|tunnin|tunti|en timme|eine stunde)(?P<more> and a half)?|"
    r"(?:\d{1,3}\s?(?:-|\u2013|to)\s?)?(?P<number>\d{1,3}(?:[.,]5)?)\s?-?\s?"
    r"(?:(?P<minutes>min(?:ute[ns]?|uuttia|uuttinen|uutin\w{0,3}|uter|s)?)|"
    r"(?P<hours>h(?:ours?|rs?)?|tuntia|timmar|stunden)))(?!\w)",
    re.IGNORECASE,
)
# "Within 24 hours", "in the last 2 hours", "10 minutes early"
_NOT_A_LENGTH = re.compile(r"\b(?:within|last|past|next|every|per)\s+$", re.IGNORECASE)
_EARLY = re.compile(r"\s(?:early|before|in advance|earlier|ennen|ago|walk|away)", re.IGNORECASE)


def _length(text: str) -> int | None:
    for match in _LENGTH.finditer(text):
        if _NOT_A_LENGTH.search(text[: match.start()][-12:]) or _EARLY.match(text[match.end() :]):
            continue
        if match["half"]:
            return 30
        if match["one"]:
            return 90 if match["more"] else 60
        number = float(match["number"].replace(",", "."))
        minutes = round(number if match["minutes"] else number * 60)
        if 5 <= minutes <= _LONGEST_TALK:
            return minutes
    return None


# Where and how

_LINK = re.compile(r"https?://[^\s<>\"')\]]{4,1500}", re.IGNORECASE)
_MEETS = re.compile(
    r"teams\.(?:microsoft|live)\.com|meet\.google\.com|zoom\.us|webex\.com|whereby\.com|"
    r"meet\.jit\.si|gotomeeting|coderpad\.io|meet\.\w",
    re.IGNORECASE,
)
_RECORDS = re.compile(
    r"\bone[- ]way (?:video )?interview|\brecord (?:your|a|the) (?:\w+ )?(?:answers?|videos?)|"
    r"\b(?:pre-?recorded|recorded|on-?demand|asynchronous) (?:video )?interview|"
    r"\btallenne(?:ttu|tun|ttava) ?(?:video)?haastattelu|hirevue|recright|willo\.video|myinterview|"
    r"videorecruiter|spark ?hire|videoask",
    re.IGNORECASE,
)
_APPS = (
    ("Microsoft Teams", re.compile(
        r"\b(?:on|via|in|over|through|using|by|with) Teams\b|\b(?:MS|Microsoft) Teams\b|"
        r"\bTeams[ -](?:meeting|call|link|interview|invit|palaver|haastattelu|kokous|kutsu|möte)|"
        r"\bTeams(?:issa|issä|illa|illä|in|iin|:issa|:in)\b|[,:(\n]\s?Teams\b(?=\s?(?:[,.)\n]|$))")),
    ("Google Meet", re.compile(r"\bGoogle Meet\b|\bHangouts\b")),
    ("Zoom", re.compile(r"\bZoom(?:issa|in|illa)?\b")),
    ("Webex", re.compile(r"\bWebex\b", re.IGNORECASE)),
)  # fmt: skip
_VIDEO = re.compile(
    r"\bvideo (?:call|meeting|interview|chat|conference)|\bvideo(?:haastattelu|puhelu|neuvottelu)|"
    r"\b(?:remote|online|virtual)(?:ly)?,? (?:interview|meeting|call|via|over|on)\b|"
    r"[:\n]\s?(?:remote|online|virtual)\b|"
    r"\betähaastattelu|\betänä\b|\bvideosamtal|\bvideointervju|\bdistans",
    re.IGNORECASE,
)
_PHONE = re.compile(
    r"\b(?:tele)?phone[- ](?:call|interview|screen|chat)|\b(?:by|over|on) (?:the )?phone\b|"
    r"\b(?:call|ring|phone) you\b|\bgive you a (?:call|ring)\b|\bpuhelimitse\b|"
    r"\bpuhelin(?:haastattelu|keskustelu)|\bpuhelu\b|\bsoit\w{1,8} sinulle|\btelefonintervju|"
    r"\bring(?:er)? (?:upp )?dig\b|\btelefoninterview|\btelefonisch",
    re.IGNORECASE,
)
_ON_SITE = re.compile(
    r"\b(?:at|to|in|visit) (?:our|their) (?:\w+ ){0,2}"
    r"(?:offices?|premises|headquarters|hq|studio|lab)\b|"
    r"\bon-?site\b|\bin person\b|\bface[- ]to[- ]face\b|\btoimisto(?:lla|lle|llamme|llemme)\b|"
    r"\bpaikan päällä\b|\bpå plats\b|\bvårt kontor\b|\bvor ort\b|\bat (?:the )?reception\b",
    re.IGNORECASE,
)
_TASK = re.compile(
    r"\btake[- ]home\b|\b(?:the|an|our|your) assignment\b|"
    r"\b(?:coding|programming|home|case|pre-?interview|work) "
    r"(?:assignment|task|test|challenge|exercise|sample)\b|\bennakkotehtävä|\bhackerrank|"
    r"\bcodility|\bharver\b|\baptitude tests?\b|\bsoveltuvuusarvio|\barbetsprov",
    re.IGNORECASE,
)
_STREET = re.compile(
    r"\b(?:(?:[A-ZÅÄÖØÆ][\w.'-]{0,24} ){0,2}[\w'-]{0,24}"
    r"(?:katu|tie|kuja|polku|aukio|ranta|väylä|kaari|tori|bulevardi|Bulevardi|esplanadi|linja|"
    r"gatan|vägen|gränd|torget|plan|gade|gata|gate|vej|vei|allé|brygge|straße|strasse|str\.|"
    r"platz|allee|straat|laan|gracht|plein|Straße|Str\.|Allee|Platz|Street|Road|Avenue)"
    r" \d{1,4}(?: ?-? ?\d{1,4})?(?: ?[A-Z]\b(?: ?\d{1,3}\b)?)?|"
    r"\d{1,4}[A-Z]? (?:[A-Z][\w'-]{0,24} ){1,3}(?:Street|Road|Avenue|Square|Lane|Way|Place|Court))"
    r"(?:,? \d{3} ?\d{1,2} [A-ZÅÄÖØÆ][\w-]{1,24}|, [A-ZÅÄÖØÆ][a-zåäöøæ-]{2,24}(?=[\s.,)]|$))?"
)
# "Location: Satamakatu 5, Tampere"
_PLACE_FIELD = re.compile(
    r"^[\s*\u2022-]{0,5}(?:location|place|where|venue|address|osoite|paikka|missä|plats|adress|ort|"
    r"adresse)\*{0,2}\s?:\s?(?P<place>[^\n]{3,150})$",
    re.IGNORECASE | re.MULTILINE,
)
_MEETING_ID = re.compile(
    r"\b(?:meeting|webinar|kokouksen|kokous|mötes)[- ]?(?:id|tunnus)\s?:\s?(\d[\d ]{6,20}\d)",
    re.IGNORECASE,
)
_PASSCODE = re.compile(
    r"\b(?:passcode|password|pääsykoodi|tunnuskoodi|salasana|lösenord|kod|kenncode)\s?:\s?"
    r"([\w@#*!?.-]{3,20})",
    re.IGNORECASE,
)
_CALL_THEM = re.compile(
    r"\b(?:call|dial|ring|soita)\b(?! you)[^.\n]{0,40}?((?:\+|\b0)\d[\d\s()-]{6,18}\d)",
    re.IGNORECASE,
)


def _kind(text: str) -> Kind | None:
    if _RECORDS.search(text):
        return "recorded"
    if _meeting_link(text):
        return "video"
    ways: list[tuple[Kind, re.Pattern[str]]] = [
        *(("video", says) for _, says in _APPS),
        ("video", _VIDEO),
        ("phone", _PHONE),
        ("on_site", _ON_SITE),
        ("task", _TASK),
    ]
    found: list[tuple[int, Kind]] = [
        (match.start(), kind) for kind, says in ways if (match := says.search(text))
    ]
    # A task to do before a talk isn't the talk.
    kinds: list[Kind] = [kind for _, kind in sorted(found)]
    way: Kind | None = next((kind for kind in kinds if kind != "task"), None)
    if way:
        return way
    if _STREET.search(text):
        return "on_site"
    return "task" if kinds else None


def _meeting_link(text: str) -> str | None:
    """The link to the call. Most of the others are privacy notices and pictures."""
    links = (match[0].rstrip(".,;:!?") for match in _LINK.finditer(text))
    return next((link for link in links if _MEETS.search(link) or _RECORDS.search(link)), None)


def _place(text: str, kind: Kind | None) -> str | None:
    if link := _meeting_link(text):
        return link
    if kind == "phone":
        call = _CALL_THEM.search(text)
        return " ".join(call[1].split()) if call else None
    if kind in ("video", "recorded"):
        app = next((name for name, says in _APPS if says.search(text)), None)
        number, code = _MEETING_ID.search(text), _PASSCODE.search(text)
        said = [
            app,
            f"meeting ID {number[1]}" if number else None,
            f"passcode {code[1]}" if number and code else None,
        ]
        return ", ".join(filter(None, said)) or None
    if (field := _PLACE_FIELD.search(text)) and not _LINK.search(field["place"]):
        return field["place"].strip(" *.,") or None
    match = _STREET.search(text)
    return " ".join(match[0].split()).strip(" ,") if match else None


# What it's called, who's there, and what they ask for

_NAMES = (
    ("Technical interview", r"technical (?:interview|round|discussion|screen|chat)|"
                            r"coding interview|live[- ]coding|pair programming|"
                            r"tekni(?:nen|seen|sen) haastattelu|teknisk intervju|"
                            r"system design (?:interview|round)"),
    ("Final interview", r"(?:final|last) (?:interview|round|stage)|viimei(?:nen|seen) haastattelu|"
                        r"slutintervju"),
    ("Case interview", r"case (?:interview|study|presentation)"),
    ("Meet the team", r"meet (?:the|our|your (?:future|new|possible)) (?:[\w-]+ ){0,2}team|"
                      r"team fit|cultur(?:e|al) (?:fit|interview)|meet (?:your )?(?:future )?"
                      r"colleagues"),
    ("Second interview", r"second (?:interview|round)|2nd (?:interview|round)|"
                         r"toi(?:nen|seen|selle) (?:haastattelu|kierro)|andra intervju"),
    ("First call", r"(?:first|initial|intro(?:ductory)?|screening|short|quick|informal) "
                   r"(?:phone |video )?(?:call|chat|discussion|meeting|talk)|phone screen|"
                   r"get(?:ting)? to know (?:you|each other)|recruiter (?:call|screen)"),
    ("First interview", r"(?:first|1st|initial) (?:round )?(?:interview|round)|"
                        r"ensimmäi(?:nen|seen|selle) (?:haastattelu|kierro)|första intervju"),
)  # fmt: skip
_CALLED = tuple((name, re.compile(rf"\b(?:{says})", re.IGNORECASE)) for name, says in _NAMES)


def _name(text: str) -> str | None:
    """The kind of talk it is, whichever they mention first."""
    found = [(match.start(), name) for name, says in _CALLED if (match := says.search(text))]
    return min(found)[1] if found else None


_WITH = re.compile(
    r"\b(?:with|meet|meeting|joined by|(?:interviewers?|participants?|attendees?|guests?|"
    r"haastattelijat?|osallistujat?|deltagare|teilnehmer)(?: are| is| will be)?|"
    r"interviewed by|(?:mukana|paikalla|haastattelemassa) (?:on|ovat)|tapaat|träffar|"
    r"med(?! (?:vänlig|bästa|hjärtlig)))\s?:?\s+",
    re.IGNORECASE,
)
_WITH_ME = re.compile(
    r"\bwith me\b|\bI(?:'ll|\u2019ll| will) (?:call|phone|ring|meet)\b|\bkanssani\b|"
    r"\bsoit(?:an|taisin|telen)\b",
    re.IGNORECASE,
)
_SIGNED = re.compile(
    r"\b(?:regards|wishes|cheers|thanks|terveisin|yst\.? terv\.?|hälsningar|grüßen)[,!.]?\s{0,4}\n",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"[.!?](?=\s)|\n\s*\n")
_NOT_A_PERSON = re.compile(r"\b(?:Google|Microsoft|Teams|Zoom|Meet|Webex)\b")


def _people(text: str, me: str | None) -> Iterator[str]:
    """Those they name as the ones you'll meet, each with what they do."""
    seen = {me.casefold()} if me else set[str]()
    found: list[str] = []
    for piece, name in _named_with(text):
        if name.text.casefold() in seen or _NOT_A_PERSON.search(name.text):
            continue
        seen.add(name.text.casefold())
        does = role_of(piece, name)
        found.append(f"{name.text}, {does}" if does else name.text)
    yield from found[:MOST_PEOPLE]


def _named_with(text: str) -> Iterator[tuple[str, Name]]:
    """The piece of text that a name stands in, and the name."""
    for lead in _WITH.finditer(text):
        piece = text[lead.end() : lead.end() + 400]
        if end := _SENTENCE_END.search(piece):
            piece = piece[: end.start()]
        yield from ((piece, name) for name in names_in(piece))
    if _WITH_ME.search(text) and (signed := _SIGNED.search(text)):
        piece = text[signed.end() :][:80]
        yield from ((piece, name) for name in [*names_in(piece)][:1])


_REQUEST = re.compile(
    r"\W{0,3}(?:please |kindly )?(?:bring|prepare|have your|install|be (?:ready|prepared) to|"
    r"have [^.!?]{3,80} (?:ready|at hand|with you)|think (?:of|about)|read (?:through|up)|"
    r"(?:take a )?look at|come prepared|make sure (?:that )?you(?:r| have)|ota mukaan|valmistaudu|"
    r"valmistele|ta med|förbered)\b.{0,240}",
    re.IGNORECASE | re.DOTALL,
)
_PIECES = re.compile(r"(?<=[.!?])\s+|\n\s*\n|\n(?=\s*[-*\u2022])")


def _requests(text: str) -> str | None:
    """What they ask the person to bring or to prepare, in their words."""
    asked = [" ".join(piece.split()) for piece in _PIECES.split(text) if _REQUEST.match(piece)]
    # "Prepare" alone is a heading.
    found = [said for each in asked if len(said := each.lstrip("-*\u2022 ")) > 12]
    return "\n".join(found[:_MOST_REQUESTS]) or None
