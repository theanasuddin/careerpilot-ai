"""What someone needs on the day, on one page: where to be and when, who they'll meet, what to get
across, and what to ask.

It's looked up each time, like the outlines. Once the person has written down their own three
things, those stand there instead of what the rules chose.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from landswell.attachments.advice import called
from landswell.attachments.kinds import label
from landswell.db.models import Interview, InterviewQuestion
from landswell.interviews.planned import is_a_link, place_label, when_label
from landswell.interviews.store import Preparation
from landswell.interviews.topics import where_of
from landswell.letters.claims import Grounds
from landswell.letters.plan import Told, plan_for
from landswell.typeset.paper import DayLine, DayPaper, DayPart, sender_of

# People remember three things about someone, if it's few enough of them.
MOST_POINTS = 3
# Of their own, when they'd rather have more.
MOST_OWN = 5


@dataclass(frozen=True)
class KeyPoint:
    text: str
    # "Data engineer, Kuura Retail, since March 2024". Their own points have none.
    where: str | None = None


def key_points(grounds: Grounds) -> list[KeyPoint]:
    """The work that shows most of what the ad asks for, from as many places as there are."""
    if (plan := plan_for(grounds)) is None:
        return []
    closest = [Told(plan.opens, line) for line in plan.closest]
    told = [*closest[:1], *plan.more[:1], *closest[1:], *plan.more[1:]]
    # The bare name of a degree or a job is no example of anything.
    told = [each for each in told if each.line.text != each.entry.title] or told
    return [KeyPoint(each.line.text, where_of(each.entry)) for each in told[:MOST_POINTS]]


def points_of(found: Preparation) -> list[KeyPoint]:
    if found.prep and found.prep.points is not None:
        return [KeyPoint(text) for text in found.prep.points]
    return key_points(found.sides.grounds)


def paper_for(found: Preparation, interview: Interview | None) -> DayPaper:
    job = found.sides.job
    place = (interview and interview.place) or ""
    return DayPaper(
        sender=sender_of(found.sides.profile),
        name=interview.name if interview else "",
        job=job.title,
        company=job.company_name,
        when=when_label(interview) if interview else "",
        place=place_label(place),
        address=place if is_a_link(place) else "",
        day=f"{interview.held_on:%-d %B}" if interview else "",
        parts=tuple(_parts(found, interview)),
    )


def _parts(found: Preparation, interview: Interview | None) -> Iterator[DayPart]:
    if interview and interview.people:
        yield DayPart("Who you'll meet", _each(interview.people))
    notes = interview.notes if interview and interview.notes else ""
    along = [label(called(paper)) for paper in found.along or ()]
    if bring := _each([*notes.splitlines(), *along]):
        yield DayPart("Bring and remember", bring)
    if points := points_of(found):
        lines = (DayLine(point.text, aside=point.where or "") for point in points)
        yield DayPart("What to get across", tuple(lines))
    if gap := found.sides.grounds.gap:
        yield DayPart(f"If they ask about {' or '.join(gap.names)}", _each([gap.said]))
    if ask := [row.question for row in found.for_them if row.chosen]:
        yield DayPart("What to ask them", _each(ask))
    if noted := [row for row in found.questions if row.notes]:
        yield DayPart("What you want to say", tuple(map(_noted, noted)))


def _each(texts: Sequence[str]) -> tuple[DayLine, ...]:
    return tuple(DayLine(text.strip()) for text in texts if text.strip())


def _noted(row: InterviewQuestion) -> DayLine:
    return DayLine(row.notes, lead=row.question)
