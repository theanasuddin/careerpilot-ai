"""How applications stand, in words: for the agent, and to hold what it says about them to."""

from collections.abc import Mapping
from datetime import date
from zoneinfo import ZoneInfo

from careerpilot.applications.board import Outcome, Stage
from careerpilot.db.models import Application
from careerpilot.jobs.search import JobRow

STAGES: dict[Stage, str] = {
    "saved": "Saved",
    "applied": "Applied",
    "interview": "Interview",
    "offer": "Offer",
    "closed": "Closed",
}
ENDED: dict[Outcome, str] = {
    "accepted": "you took the job",
    "rejected": "they said no",
    "no_answer": "no answer",
    "withdrawn": "you withdrew",
}


def stages_in_words(stages: Mapping[Stage, int]) -> str:
    """ "6 saved, 4 applied, 1 at interview" """
    names = {"interview": "at interview", "offer": "with an offer"}
    return ", ".join(f"{count} {names.get(stage, stage)}" for stage, count in stages.items())


def how_it_stands(row: JobRow, today: date, timezone: str) -> str:
    """ "applied 19 days ago, on 3 December" """
    application = row.application
    assert application is not None
    stage, applied_on = application.stage, application.applied_on
    came = application.moved_at.astimezone(ZoneInfo(timezone)).date()
    if stage == "applied" and applied_on:
        came = applied_on
    done = {"interview": "moved to interview", "offer": "got an offer"}
    said = f"{done.get(stage, stage)} {_ago(came, today)}"
    if application.outcome:
        said += f", {ENDED[application.outcome]}"  # type: ignore[index]
    if applied_on and stage not in ("saved", "applied"):
        said += f", applied on {day_label(applied_on, today)}"
    if stage == "saved":
        closing = "but the ad is closed" if row.job.closed_at else closing_label(row, today)
        said += f", {closing}" if closing else ""
    return said


def tell_them(row: JobRow, today: date, timezone: str) -> str:
    """ "You got an offer yesterday. You applied on 3 December." """
    application = row.application
    assert application is not None
    stage, applied_on = application.stage, application.applied_on
    moved = application.moved_at.astimezone(ZoneInfo(timezone)).date()
    if stage == "applied":
        return f"You applied {_ago(applied_on or moved, today)}."
    ended = f": {ENDED[application.outcome]}" if application.outcome else ""  # type: ignore[index]
    said = {
        "saved": f"You saved it {_ago(moved, today)}.",
        "interview": f"It moved to interview {_ago(moved, today)}.",
        "offer": f"You got an offer {_ago(moved, today)}.",
        "closed": f"It ended {_ago(moved, today)}{ended}.",
    }[stage]
    return f"{said} You applied on {day_label(applied_on, today)}." if applied_on else said


def next_step(application: Application, today: date) -> str:
    """ "Call Laura, on Tue 5 January 2027" """
    if not application.next_step or application.stage == "closed":
        return ""
    return f"{application.next_step.rstrip('.')}{when_label(application.next_on, today)}"


def closing_label(row: JobRow, today: date) -> str:
    """ "applications close on 3 January", when the ad says so"""
    on = row.found.closes_on if row.found else None
    if on is None:
        return ""
    if on < today:
        return f"applications closed on {day_label(on, today)}"
    when = {0: "today", 1: "tomorrow"}.get((on - today).days, f"on {day_label(on, today)}")
    return f"applications close {when}"


def day_label(day: date, today: date) -> str:
    return f"{day:%-d %B}" if day.year == today.year else f"{day:%-d %B %Y}"


def when_label(day: date | None, today: date) -> str:
    """What comes after a next step: ", tomorrow" or ", on Tue 5 January 2027"."""
    if day is None:
        return ""
    if day < today:
        return f", was due on {day_label(day, today)}"
    days = (day - today).days
    return {0: ", today", 1: ", tomorrow"}.get(days, f", on {day:%a} {day_label(day, today)}")


def _ago(day: date, today: date) -> str:
    days = (today - day).days
    if days < 2:
        return "yesterday" if days == 1 else "today"
    return f"{days} days ago, on {day_label(day, today)}"
