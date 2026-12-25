"""What the agent may change, once the person has seen it and said yes."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Literal, get_args

from sqlalchemy import update

from landswell.agent.answer import JobNote, check_notes
from landswell.agent.desk import Desk
from landswell.applications import board
from landswell.db.models import Preferences
from landswell.db.repositories import get_preferences
from landswell.jobs.search import EmploymentType, WorkMode, read_viewer
from landswell.llm.plain import tidy_line
from landswell.matching.words import strength

SAVE_AT_ONCE = 10
# The most ads to read in one go, so the answer stays short enough to send along.
READ_AT_ONCE = 5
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
    # {"jobs": [{"id", "note"}]}, {"change": {"what", "add", "remove"}, "says": [...]}, or
    # {"job": {"title", "company", ...}, "ad": {...}} for one from a link.
    data: dict[str, Any]
    jobs: tuple[int, ...] = ()


async def propose_jobs(desk: Desk, wanted: Iterable[tuple[int, str]]) -> Proposal | str:
    """The jobs to save with a checked note for each, or what's wrong with the call."""
    known = {job_id: note for job_id, note in wanted if job_id in desk.seen}
    if not known:
        return "None of these ids came from your tools. Search first."
    if wait := _look_first(desk, list(known)):
        return wait
    desk.tried.add("save_jobs")
    notes, _ = await check_notes(desk, list(known.items())[:SAVE_AT_ONCE])
    return _to_save(notes) if notes else "None of these jobs are open any more."


def propose_named(desk: Desk, notes: Iterable[JobNote]) -> Proposal | None:
    """The jobs of an answer that could go on their board, when the agent forgot to ask. None
    when there aren't any."""
    fits = [note for note in notes if note.job_id not in desk.stands and not _is_weak(desk, note)]
    return _to_save(fits[:SAVE_AT_ONCE]) if fits else None


def _is_weak(desk: Desk, note: JobNote) -> bool:
    score = desk.seen[note.job_id].score
    return score is not None and strength(score) == "weak"


def _to_save(notes: Sequence[JobNote]) -> Proposal:
    count = "1 job" if len(notes) == 1 else f"{len(notes)} jobs"
    return Proposal(
        f"Save {count}",
        {"jobs": [{"id": note.job_id, "note": note.text} for note in notes]},
        tuple(note.job_id for note in notes),
    )


def _look_first(desk: Desk, wanted: Sequence[int]) -> str | None:
    """What to do before these can be saved. One that's on their board has been saved. A row in a
    table says too little about a job, and a weak match only gets on the list when they asked for
    it."""
    said: list[str] = []
    if there := [job_id for job_id in wanted if job_id in desk.stands]:
        ids = ", ".join(f"#{job_id}" for job_id in there)
        are = f"{ids} is" if len(there) == 1 else f"{ids} are"
        said.append(f"{are} on their board already, so leave that out.")
    unread = [job_id for job_id in wanted if job_id not in desk.knows]
    if unread and len(wanted) - len(unread) < READ_AT_ONCE:
        ids = ", ".join(f"#{job_id}" for job_id in unread[:READ_AT_ONCE])
        said.append(
            f"First read {ids} with read_jobs, so your notes say what's in the ads. Then call "
            "save_jobs again."
        )
    weak = [
        job_id
        for job_id in wanted
        if (score := desk.seen[job_id].score) is not None
        and strength(score) == "weak"
        and job_id not in desk.warned
    ]
    if weak:
        desk.warned.update(weak)
        ids = ", ".join(f"#{job_id}" for job_id in weak)
        are = f"{ids} is a weak match" if len(weak) == 1 else f"{ids} are weak matches"
        said.append(f"{are}. Leave out what they didn't ask for, and look for something better.")
    return " ".join(said) or None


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
