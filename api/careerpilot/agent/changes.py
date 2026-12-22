"""What the agent may change, once the person has seen it and said yes."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Literal, get_args

from sqlalchemy import update

from careerpilot.agent.answer import check_notes
from careerpilot.agent.desk import Desk
from careerpilot.applications import board
from careerpilot.db.models import Preferences
from careerpilot.db.repositories import get_preferences
from careerpilot.jobs.search import EmploymentType, WorkMode, read_viewer
from careerpilot.llm.plain import tidy_line

SAVE_AT_ONCE = 10
# As many entries as the form in Settings takes.
MOST = 20

What = Literal["job_titles", "places", "hidden_employers", "work_modes", "contracts"]
_COLUMNS: dict[What, str] = {
    "job_titles": "job_titles",
    "places": "locations",
    "hidden_employers": "excluded_companies",
    "work_modes": "work_modes",
    "contracts": "employment_types",
}
_CHOICES: dict[What, tuple[str, ...]] = {
    "work_modes": get_args(WorkMode),
    "contracts": get_args(EmploymentType),
}
_WORDS = {
    "onsite": "on-site",
    "full_time": "full-time",
    "part_time": "part-time",
}


@dataclass(frozen=True)
class Proposal:
    # "Save 5 jobs"
    title: str
    # {"jobs": [{"id", "note"}]} or {"change": {"what", "add", "remove"}, "says": [...]}
    data: dict[str, Any]
    jobs: tuple[int, ...] = ()


async def propose_jobs(desk: Desk, wanted: Iterable[tuple[int, str]]) -> Proposal | str:
    """The jobs to save with a checked note for each, or what's wrong with the call."""
    known = {job_id: note for job_id, note in wanted if job_id in desk.seen}
    if not known:
        return "None of these ids came from your tools. Search first."
    notes, _ = await check_notes(desk, list(known.items())[:SAVE_AT_ONCE])
    if not notes:
        return "None of these jobs are open any more."
    count = "1 job" if len(notes) == 1 else f"{len(notes)} jobs"
    return Proposal(
        f"Save {count}",
        {"jobs": [{"id": note.job_id, "note": note.text} for note in notes]},
        tuple(note.job_id for note in notes),
    )


async def save(desk: Desk, jobs: Sequence[dict[str, Any]], run_id: Any = None) -> None:
    async with desk.sessions() as session:
        for job in jobs:
            await board.keep(
                session, desk.user_id, job["id"], reason=job["note"], by_agent=True, run_id=run_id
            )
        await session.commit()


def propose_change(
    desk: Desk, what: What, add: Sequence[str], remove: Sequence[str]
) -> Proposal | str:
    """The change in plain words, or what's wrong with the call."""
    now: list[str] = getattr(desk.preferences, _COLUMNS[what])
    have = {value.casefold(): value for value in now}
    new = _tidy(what, add)
    adding = [value for value in new if value.casefold() not in have]
    dropping = [have[value.casefold()] for value in _tidy(what, remove) if value.casefold() in have]
    choices = _CHOICES.get(what, ())
    if choices and (unknown := [value for value in new if value not in choices]):
        return f"{', '.join(unknown)} isn't a choice. These are: {', '.join(choices)}."
    if not adding and not dropping:
        return f"That changes nothing. Their {what} now: {', '.join(now) or 'none'}."
    if len(now) + len(adding) - len(dropping) > MOST:
        return f"They can have at most {MOST} of these."
    says = [_says(what, value, more=True) for value in adding]
    says += [_says(what, value, more=False) for value in dropping]
    return Proposal(
        says[0] if len(says) == 1 else "Change what you look for",
        {"change": {"what": what, "add": adding, "remove": dropping}, "says": says},
    )


# How the title of a change reads once the person has said yes.
_DONE = {"Add": "Added", "Take": "Took", "Hide": "Hid", "Show": "Showed", "Change": "Changed"}


def changed_title(title: str) -> str:
    """ "Added Turku to your places" """
    verb, rest = title.split(" ", 1)
    return f"{_DONE[verb]} {rest}"


def _tidy(what: What, values: Iterable[str]) -> list[str]:
    tidy = [tidy_line(value, 80) for value in values]
    if what in _CHOICES:
        tidy = [value.lower().replace("-", "_").replace("on_site", "onsite") for value in tidy]
    return list(dict.fromkeys(filter(None, tidy)))


def _says(what: What, value: str, *, more: bool) -> str:
    value = _WORDS.get(value, value)
    if what == "hidden_employers":
        return f"Hide jobs at {value}" if more else f"Show jobs at {value} again"
    lists = {
        "job_titles": "the job titles you want",
        "places": "your places",
        "work_modes": "your ways of working",
        "contracts": "your types of contract",
    }
    return f"Add {value} to {lists[what]}" if more else f"Take {value} off {lists[what]}"


async def change(desk: Desk, wanted: dict[str, Any]) -> None:
    """Change the preferences, and look at every job again with the new ones."""
    column = _COLUMNS[wanted["what"]]
    async with desk.sessions() as session:
        # What they are now: the person may have opened Settings in the meantime.
        now: list[str] = getattr(await get_preferences(session, desk.user_id), column)
        out = {value.casefold() for value in [*wanted["remove"], *wanted["add"]]}
        values = [value for value in now if value.casefold() not in out] + wanted["add"]
        await session.execute(
            update(Preferences)
            .where(Preferences.user_id == desk.user_id)
            .values({column: values[:50]})
        )
        await session.commit()
        desk.viewer = await read_viewer(session, desk.user_id)
        desk.preferences = await get_preferences(session, desk.user_id)
        await session.refresh(desk.preferences)
