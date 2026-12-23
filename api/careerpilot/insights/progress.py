"""How far someone's applications got, and how long employers took to answer."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from statistics import median_high
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.applications.board import ORDER
from careerpilot.db.models import Application, ApplicationEvent, Job, Preferences

# How an application can end with a word from the employer.
_ANSWERS = {"accepted", "rejected"}


@dataclass(frozen=True)
class Wait:
    """An application that nobody has answered."""

    application_id: uuid.UUID
    title: str
    employer: str
    days: int


@dataclass(frozen=True)
class Progress:
    # How many jobs were on the board at some time, and how many of them got this far or further.
    saved: int
    applied: int
    interviews: int
    offers: int
    # Those they applied to and heard about, and how many days that usually took.
    answered: int
    usual_days: int | None
    waiting: int
    longest: Wait | None


async def read_progress(session: AsyncSession, user_id: uuid.UUID) -> Progress:
    zone = ZoneInfo(
        await session.scalar(select(Preferences.timezone).where(Preferences.user_id == user_id))
        or "UTC"
    )
    today = datetime.now(zone).date()
    rows = (
        await session.execute(
            select(Application, Job.title, Job.company_name)
            .join(Job, Job.id == Application.job_id)
            .where(Application.user_id == user_id)
        )
    ).all()
    moves: defaultdict[uuid.UUID, list[ApplicationEvent]] = defaultdict(list)
    for event in await session.scalars(
        select(ApplicationEvent)
        .join(Application, Application.id == ApplicationEvent.application_id)
        .where(Application.user_id == user_id, ApplicationEvent.kind == "stage")
        .order_by(ApplicationEvent.at, ApplicationEvent.id)
    ):
        moves[event.application_id].append(event)

    furthest: list[int] = []
    took: list[int] = []
    waits: list[Wait] = []
    for application, title, employer in rows:
        history = moves[application.id]
        furthest.append(got := _furthest(application, history))
        if application.applied_on is None:
            continue
        if (answer := _answer(history)) and (got > ORDER["applied"] or application.outcome):
            took.append(max((answer.at.astimezone(zone).date() - application.applied_on).days, 0))
        elif application.stage == "applied":
            days = max((today - application.applied_on).days, 0)
            waits.append(Wait(application.id, title, employer, days))

    def got_to(stage: str) -> int:
        return sum(place >= ORDER[stage] for place in furthest)

    return Progress(
        saved=len(rows),
        applied=got_to("applied"),
        interviews=got_to("interview"),
        offers=got_to("offer"),
        answered=len(took),
        usual_days=median_high(took) if took else None,
        waiting=len(waits),
        longest=max(waits, key=lambda wait: wait.days, default=None),
    )


def _furthest(application: Application, history: Sequence[ApplicationEvent]) -> int:
    """The stage it's at, or was at when it was closed. Whoever moves one back corrects it, so
    the last stage counts and not the best one."""
    if application.stage != "closed":
        return ORDER[application.stage]
    if application.outcome == "accepted":
        return ORDER["offer"]
    before = [ORDER[event.stage] for event in history if event.stage and event.stage != "closed"]
    # Nobody turns down what was never sent.
    sent = application.applied_on or application.outcome in ("rejected", "no_answer")
    return max(before[-1] if before else 0, ORDER["applied"] if sent else 0)


def _answer(history: Sequence[ApplicationEvent]) -> ApplicationEvent | None:
    """The first word from the employer."""
    return next(
        (
            event
            for event in history
            if event.stage in ("interview", "offer") or event.outcome in _ANSWERS
        ),
        None,
    )
