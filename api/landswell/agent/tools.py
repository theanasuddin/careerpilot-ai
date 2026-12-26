"""The tools: everything the agent can do, and nothing else.

None of them takes SQL or a web address, or sends anything to anyone. They work with one
person's own data, and those that change something wait for that person's yes. Letters and CV
changes don't: they're drafts until the person has gone through them. A link that the person
wrote is opened by its number.
"""

from collections.abc import Sequence
from typing import Annotated, Any, Literal, get_args

from agents import FunctionTool, RunContextWrapper
from agents.decorators import tool
from agents.exceptions import ModelBehaviorError
from agents.tool_context import ToolContext
from pydantic import BaseModel, BeforeValidator, Field, ValidationError

from landswell.agent.answer import STILL_TO_DO, not_done
from landswell.agent.applications import (
    Update,
    also_there,
    apply_updates,
    board_table,
    propose_updates,
    read_board,
    updated_title,
)
from landswell.agent.changes import (
    READ_AT_ONCE,
    Proposal,
    What,
    change,
    changed_title,
    propose_change,
    propose_jobs,
    save,
)
from landswell.agent.desk import Desk
from landswell.agent.interviews import about_interviews, get_ready
from landswell.agent.jobs import Wanted, describe, find_gaps, find_jobs, read_jobs, table
from landswell.agent.links import add_found, open_link
from landswell.agent.papers import draft_letter, tailor_cv
from landswell.agent.stages import STAGES, stages_in_words
from landswell.agent.steps import Step
from landswell.applications.board import Stage, count_stages
from landswell.db.models import Profile
from landswell.insights.market import Gap
from landswell.letters.stories import ROOM, stories_of
from landswell.matching.explain import profile_lines, that_fit
from landswell.voice.voice import VoiceName

TOOL_SECONDS = 20.0

# Not `type` statements: the SDK has to see that these are the context.
Context = RunContextWrapper[Desk]
CallContext = ToolContext[Desk]
Why = Annotated[str, Field(description="Tell them why, in one short sentence")]
# Models write null for what they leave out, whatever the kind.
Names = Annotated[list[str], BeforeValidator(lambda sent: sent or [])]
YesNo = Annotated[bool, BeforeValidator(lambda sent: sent or False)]
# "friendly" isn't one of them, and no reason to call again.
Tone = Annotated[
    VoiceName | None, BeforeValidator(lambda sent: sent if sent in get_args(VoiceName) else None)
]


def _tool_failed(ctx: RunContextWrapper[Desk], error: Exception) -> str:
    """What the model hears when a tool breaks. The details are in our log."""
    if isinstance(error, ModelBehaviorError):
        ctx.context.wrong_calls.append(f"{error} {error.__cause__ or ''}"[:400])
        return "That call has something wrong in it. Look at the tool again, and call it once more."
    return "That didn't work because of a fault on our side. Go on with what you have."


@tool(strict_mode=False, timeout=TOOL_SECONDS, failure_error_function=_tool_failed)
async def search_jobs(
    ctx: Context,
    why: Why,
    work: Annotated[
        str | None, Field(description="Kind of work or job title, such as backend developer")
    ] = None,
    skills: Annotated[Names, Field(description="Skills the ad has to name, all of them")] = [],  # noqa: B006
    about: Annotated[
        str | None, Field(description="Other words to look for in the ad, such as payments")
    ] = None,
    places: Annotated[
        Names,
        Field(description="Cities or countries. Empty for their own places, anywhere for all"),
    ] = [],  # noqa: B006
    employers: Names = [],  # noqa: B006
    without_finnish: Annotated[
        YesNo, Field(description="Leave out jobs that need Finnish")
    ] = False,
    remote_only: YesNo = False,
    listed_within_days: int | None = None,
    at_least: Annotated[
        Literal["strong", "possible", "weak"],
        Field(description="The lowest fit to include"),
        BeforeValidator(lambda sent: sent or "weak"),
    ] = "weak",
    newest_first: YesNo = False,
    skip: Annotated[
        int,
        Field(description="Rows to skip, to see more of the same", ge=0),
        BeforeValidator(lambda sent: sent or 0),
    ] = 0,
) -> str:
    """Search the open jobs. Returns up to 12 rows, best fit first, and the total."""
    desk = ctx.context
    wanted = Wanted(
        work=work,
        skills=skills,
        about=about,
        places=places,
        employers=employers,
        without_finnish=without_finnish,
        remote_only=remote_only,
        within_days=listed_within_days or None,
        at_least=at_least,
        newest_first=newest_first,
        skip=skip,
    )
    what = _in_words(wanted)
    if any(wanted == earlier for earlier, _ in desk.searches):
        desk.wrong_calls.append(f"A second time: {what}")
        return f"You did this search already. {_GO_ON}"
    async with desk.steps.working(
        "search_jobs", f"Looking for {what}", f"Looked for {what}", why
    ) as step:
        async with desk.sessions() as session:
            found = await find_jobs(session, desk.viewer, wanted)
        step.jobs = desk.saw(found.rows)
        desk.last_found = step.jobs or desk.last_found
        strong, possible = found.counts["strong"], found.counts["possible"]
        wider = " ".join(
            f"{how[0].upper()}{how[1:]} there {'is 1' if count == 1 else f'are {count}'}."
            for how, count in found.more_with.items()
        )
        if not found.rows:
            desk.searches.append((wanted, []))
            if found.total:
                step.found = "No more of them"
                return f"There are no more rows. {_GO_ON}"
            step.found = "No jobs"
            hint = wider or _NOTHING_THERE[bool(employers)]
            return " ".join([*found.notes, "No open jobs match.", hint])
        step.found = _count(found.total, strong, possible)
        if found.where:
            step.found += f". {found.where[0].upper()}{found.where[1:]}"
        repeats = any(step.jobs == shown for _, shown in desk.searches)
        desk.searches.append((wanted, step.jobs))
        if repeats:
            return f"{step.found}. The same rows as in a search before. {_GO_ON}"
        first = wanted.skip + 1
        return desk.tells(
            f"{step.found}. Rows {first} to {wanted.skip + len(found.rows)}:\n"
            f"{table(found, desk.viewer)}" + (f"\n{wider}" if wider else "")
        )


_GO_ON = "Read the ads you may recommend, look for something else, or answer."
# Models remember best what they read last.
_HOW_TO_ANSWER = (
    "(In your answer, first one to three sentences that answer them. Then a line for each job you "
    "recommend, without its title: #123: They ... You ... And what's missing, if it matters.)"
)
# By whether they asked for employers.
_NOTHING_THERE = {
    False: "Try another word for the work, or fewer skills.",
    True: "We may not follow this employer. They can give you a link to one of its ads.",
}


@tool(name_override="read_jobs", strict_mode=False, timeout=TOOL_SECONDS,
      failure_error_function=_tool_failed)  # fmt: skip
async def read_ads(
    ctx: Context,
    why: Why,
    ids: Annotated[list[int], Field(description=f"Up to {READ_AT_ONCE} job ids", min_length=1)],
) -> str:
    """Read ads closely: what each asks for and what they have for it (+ met, ~ partly, - no)."""
    desk = ctx.context
    wanted = list(dict.fromkeys(ids))[:READ_AT_ONCE]
    ads = "an ad" if len(wanted) == 1 else f"{len(wanted)} ads"
    async with desk.steps.working("read_jobs", f"Reading {ads}", f"Read {ads}", why) as step:
        async with desk.sessions() as session:
            rows = await read_jobs(session, desk.viewer, wanted)
        step.jobs = desk.saw(rows)
        desk.read += [job_id for job_id in step.jobs if job_id not in desk.read]
        if not rows:
            step.found = "Not open any more"
            return "None of these are open jobs. Use ids from search_jobs."
        texts = [describe(row, desk.viewer, desk.parts) for row in rows]
        for number, row in enumerate(rows):
            if stands := desk.stands.get(row.job.id):
                texts[number] += f"\nOn their board: {stands}"
        if left := len(set(ids)) - len(wanted):
            texts.append(f"{left} more not read: at most {READ_AT_ONCE} at once.")
        todo = [STILL_TO_DO[tool] for tool in not_done(desk)]
        now = f"(They asked for more than an answer. Next, {', then '.join(todo)}.)"
        return f"{desk.tells('\n\n'.join(texts))}\n\n{now if todo else _HOW_TO_ANSWER}"


@tool(strict_mode=False, timeout=TOOL_SECONDS, failure_error_function=_tool_failed)
async def skill_gaps(
    ctx: Context,
    why: Why,
    work: Annotated[str | None, Field(description="Kind of work or job title")] = None,
    places: Annotated[Names, Field(description="Empty for their own places")] = [],  # noqa: B006
) -> str:
    """Skills they lack that open jobs ask for most, and what learning each would change."""
    desk = ctx.context
    if desk.viewer.matcher is None:
        return "Their profile is empty, so there's nothing to compare."
    async with desk.steps.working(
        "skill_gaps", "Comparing your skills with the ads", "Compared your skills with the ads", why
    ) as step:
        async with desk.sessions() as session:
            gaps = await find_gaps(session, desk.viewer, work, places)
        if not gaps.jobs:
            step.found = "No jobs to compare with"
            return "No open jobs match. Try another word for the work, or other places."
        strong = (
            "1 of them a strong match"
            if gaps.strong == 1
            else (f"{gaps.strong or 'none'} of them strong matches")
        )
        step.found = f"{_jobs(gaps.jobs)}, {strong} now"
        said = " ".join([*gaps.notes, f"{step.found}."])
        if not gaps.skills:
            return f"{said} No skill stands out."
        lines = [
            best_to_learn(gaps.skills),
            "skill | jobs that ask for it | more strong matches if they knew it",
            *(f"{gap.skill} | {gap.asked_by} | {gap.opens}" for gap in gaps.skills),
        ]
        return desk.tells(f"{said}\n" + "\n".join(lines))


def best_to_learn(gaps: Sequence[Gap]) -> str:
    """The table in words. Models mix up its columns."""
    first = gaps[0]
    most_asked = max(gaps, key=lambda gap: gap.asked_by)
    if not first.opens:
        said = "None of these skills alone would make more jobs a strong match."
    else:
        more = "1 more strong match" if first.opens == 1 else f"{first.opens} more strong matches"
        said = f"{first.skill} would bring the most: {more}."
    asked = f"by {_jobs(most_asked.asked_by)}"
    if most_asked is first:
        return (
            f"{said} It's also asked for most, {asked}."
            if first.opens
            else (f"{said} {first.skill} is asked for most, {asked}.")
        )
    return f"{said} {most_asked.skill} is asked for most, {asked}."


@tool(strict_mode=False, timeout=TOOL_SECONDS, failure_error_function=_tool_failed)
async def read_profile(ctx: Context, why: Why) -> str:
    """The person's whole profile: every job, project, degree and skill, and what they've told
    about themselves."""
    desk = ctx.context
    async with desk.steps.working("read_profile", "Reading your profile", "Read your profile", why):
        if desk.viewer.matcher is None:
            return "Their profile is empty. They can upload a CV on the Documents page."
        async with desk.sessions() as session:
            profile = await session.get_one(Profile, desk.user_id)
        stories = stories_of(profile.stories)
        told = that_fit((line for each in stories for line in each.for_models), ROOM)
        lines = [*profile_lines(desk.viewer.matcher.person, desk.parts), *told]
        # An answer may say what they've told. It knows their CV without this.
        desk.told += map(str, told)
        return "\n".join(map(str, lines))


@tool(strict_mode=False, timeout=TOOL_SECONDS, failure_error_function=_tool_failed)
async def list_applications(ctx: Context, why: Why, stage: Stage | None = None) -> str:
    """Their board: the jobs they saved or applied to, how each stands, and what's next."""
    desk = ctx.context
    where = f"your board, under {STAGES[stage]}" if stage else "your board"
    async with desk.steps.working(
        "list_applications", f"Looking at {where}", f"Looked at {where}", why
    ) as step:
        async with desk.sessions() as session:
            whole = await read_board(session, desk)
            stages = await count_stages(session, desk.user_id)
        there = [each for each in whole if stage in (None, each.application.stage)]
        # Someone who has just applied means a job that's still under Saved.
        others = also_there(desk, [each for each in whole if each not in there])
        if not there:
            step.found = "Nothing there yet"
            return desk.tells("\n".join(filter(None, ["Nothing there.", others])))
        step.jobs = desk.saw(each.row for each in there)
        step.found = (
            _jobs(len(there)) if stage else f"{_jobs(len(there))}: {stages_in_words(stages)}"
        )
        said = [f"{step.found}.", board_table(desk, there), others]
        return desk.tells("\n".join(filter(None, said)))


# These take a minute or more, and see to it themselves that they're done in time.
@tool(strict_mode=False, failure_error_function=_tool_failed)
async def draft_cover_letter(
    ctx: Context,
    why: Why,
    id: int,
    their_words: Annotated[
        str | None,
        Field(description="What they said about this job, copied word for word, if anything"),
    ] = None,
    short: Annotated[YesNo, Field(description="Two paragraphs, not four")] = False,
    tone: Annotated[
        Tone, Field(description="Only if they name one. own is the way they write themselves")
    ] = None,
    again: Annotated[YesNo, Field(description="Another, when there is one already")] = False,
) -> str:
    """Write a cover letter for one job. It waits on their board, for them to edit and approve."""
    return await draft_letter(
        ctx.context, why, id, their_words=their_words, short=short, again=again, tone=tone
    )


@tool(strict_mode=False, failure_error_function=_tool_failed)
async def suggest_cv_changes(ctx: Context, why: Why, id: int, again: YesNo = False) -> str:
    """Suggest changes to their CV for one job. They wait on their board, for a yes to each."""
    return await tailor_cv(ctx.context, why, id, again=again)


@tool(strict_mode=False, failure_error_function=_tool_failed)
async def prepare_interview(
    ctx: Context,
    why: Why,
    id: Annotated[int | None, Field(description="Empty for their next interview")] = None,
    again: Annotated[YesNo, Field(description="Choose new questions")] = False,
) -> str:
    """Put together what an interview is likely to ask, with what on their profile answers it."""
    return await get_ready(ctx.context, why, id, again=again)


class JobToSave(BaseModel):
    id: int
    note: Annotated[str, Field(description="Why this one, in a sentence that starts with You")]


@tool(strict_mode=False, needs_approval=True, timeout=TOOL_SECONDS,
      failure_error_function=_tool_failed)  # fmt: skip
async def save_jobs(ctx: CallContext, why: Why, jobs: list[JobToSave]) -> str:
    """Put jobs on their list. They see the jobs with your notes first and tick which to keep."""
    desk = ctx.context
    step = desk.steps.of_call(ctx.tool_call_id)
    if step is None or step.proposal is None:
        return "Nothing was saved."
    return await save_ticked(desk, step)


@tool(strict_mode=False, needs_approval=True, timeout=TOOL_SECONDS,
      failure_error_function=_tool_failed)  # fmt: skip
async def add_job(
    ctx: CallContext,
    why: Why,
    link: Annotated[int, Field(description="The number of their link")] = 1,
    save: Annotated[YesNo, Field(description="Put it on their board too, if they said so")] = False,
) -> str:
    """Open a link they wrote and add the job behind it. They see the job first."""
    desk = ctx.context
    step = desk.steps.of_call(ctx.tool_call_id)
    if step is None or step.proposal is None:
        return "Nothing was added."
    return await add_found(desk, step) + _their_words(step)


@tool(strict_mode=False, needs_approval=True, timeout=TOOL_SECONDS,
      failure_error_function=_tool_failed)  # fmt: skip
async def change_preferences(
    ctx: CallContext,
    why: Why,
    what: What,
    add: Names = [],  # noqa: B006
    remove: Names = [],  # noqa: B006
) -> str:
    """Change what they look for, or hide an employer. They see the change first."""
    desk = ctx.context
    step = desk.steps.of_call(ctx.tool_call_id)
    if step is None or step.proposal is None:
        return "Nothing was changed."
    async with desk.steps.working(
        "change_preferences", "Changing your preferences", changed_title(step.title), approved=step
    ):
        before = await _strong_matches(desk)
        await change(desk, step.proposal["change"])
        now = await _strong_matches(desk)
        step.found = f"{now} strong {'match' if now == 1 else 'matches'} now, {before} before"
        return desk.tells(f"Done. In their places they have {step.found}.") + _their_words(step)


@tool(strict_mode=False, needs_approval=True, timeout=TOOL_SECONDS,
      failure_error_function=_tool_failed)  # fmt: skip
async def update_application(ctx: CallContext, why: Why, updates: list[Update]) -> str:
    """Write down what happened to applications, or what they do next. They see it first."""
    desk = ctx.context
    step = desk.steps.of_call(ctx.tool_call_id)
    if step is None or step.proposal is None:
        return "Nothing was changed."
    wanted = _ticked(desk, step)
    title = updated_title(desk, [job["id"] for job in wanted])
    async with desk.steps.working(
        "update_application", "Updating your board", title, approved=step
    ):
        await apply_updates(desk, wanted)
        step.jobs = [job["id"] for job in wanted]
        step.found = "\n".join(
            job["note"] if len(wanted) == 1 else f"{desk.seen[job['id']]}: {job['note']}"
            for job in wanted
        )
        done = "\n".join(f"#{job['id']}: {job['note']}" for job in wanted)
        return desk.tells(f"Done.\n{done}") + _left_out(step, wanted) + _their_words(step)


async def save_ticked(desk: Desk, step: Step) -> str:
    """Save the jobs they said yes to. Returns what to tell the agent."""
    kept = _ticked(desk, step)
    async with desk.steps.working(
        "save_jobs", "Saving jobs", f"Saved {_jobs(len(kept))}", approved=step
    ):
        await save(desk, kept, desk.run_id)
        step.jobs = [job["id"] for job in kept]
        said = f"Saved: {', '.join(f'#{job["id"]}' for job in kept)}."
        return said + _left_out(step, kept) + _their_words(step)


def _ticked(desk: Desk, step: Step) -> list[dict[str, Any]]:
    """The jobs in a proposal that the person said yes to."""
    assert step.proposal is not None and step.call_id is not None
    ticked = desk.ticked.get(step.call_id)
    return [job for job in step.proposal["jobs"] if ticked is None or job["id"] in ticked]


def _left_out(step: Step, kept: Sequence[dict[str, Any]]) -> str:
    assert step.proposal is not None
    left = [f"#{job['id']}" for job in step.proposal["jobs"] if job not in kept]
    return f" They didn't want {', '.join(left)}." if left else ""


def _their_words(step: Step) -> str:
    return f' They added: "{step.comment}"' if step.comment else ""


async def _strong_matches(desk: Desk) -> int:
    async with desk.sessions() as session:
        found = await find_jobs(session, desk.viewer, Wanted(at_least="strong"))
    return found.total


async def propose(desk: Desk, name: str, sent: dict[str, Any]) -> Proposal | str:
    """What to ask the person before one of these runs, or what's wrong with the call."""
    try:
        if name == "save_jobs":
            jobs = [JobToSave.model_validate(job) for job in sent["jobs"]]
            return await propose_jobs(desk, [(job.id, job.note) for job in jobs])
        desk.tried.add(name)
        if name == "add_job":
            wanted = _Link.model_validate(sent)
            return await open_link(desk, wanted.link, sent.get("why"), save=wanted.save)
        if name == "update_application":
            return await propose_updates(desk, map(Update.model_validate, sent["updates"]))
        change = _Change.model_validate(sent)
        return propose_change(desk, change.what, change.add, change.remove)
    except ValidationError as exc:
        wrong = exc.errors(include_url=False)[0]
        where = ".".join(map(str, wrong["loc"]))
        return f"That call has something wrong or missing in it. {where}: {wrong['msg']}."
    except (KeyError, TypeError):
        return "That call has something missing. Look at the tool again."


class _Change(BaseModel):
    what: What
    add: Names = []
    remove: Names = []


class _Link(BaseModel):
    link: Annotated[int, BeforeValidator(lambda sent: sent or 1)] = 1
    save: YesNo = False


def _short_schema(schema: Any) -> Any:
    """Without what a model has no use for. These go along with every question."""
    if isinstance(schema, list):
        return [_short_schema(part) for part in schema]
    if not isinstance(schema, dict):
        return schema
    if choices := schema.get("anyOf"):
        # "A text or null": whoever has nothing to say can leave it out.
        [kind] = [choice for choice in choices if choice.get("type") != "null"]
        schema = {**kind, **{key: value for key, value in schema.items() if key != "anyOf"}}
    return {
        key: {name: _short_schema(part) for name, part in value.items()}
        if key == "properties"
        else _short_schema(value)
        for key, value in schema.items()
        if key not in ("title", "default", "additionalProperties")
    }


TOOLS: list[FunctionTool] = [
    search_jobs, read_ads, skill_gaps, read_profile, list_applications, draft_cover_letter,
    suggest_cv_changes, prepare_interview, save_jobs, update_application, change_preferences,
    add_job,
]  # fmt: skip
for each in TOOLS:
    each.params_json_schema = _short_schema(each.params_json_schema)


def tools_for(desk: Desk) -> list[FunctionTool]:
    """Each tool goes along with every question, so the one for links is only there with one, and
    the one for interviews when there's any talk of them."""
    needed = {add_job.name: desk.links, prepare_interview.name: about_interviews(desk)}
    return [tool for tool in TOOLS if needed.get(tool.name, True)]


def _in_words(wanted: Wanted) -> str:
    """ "backend developer jobs in Tampere that don't need Finnish" """
    said = ["more" if wanted.skip else None]
    said.append(
        {"strong": "strong matches among", "possible": "good matches among"}.get(wanted.at_least)
    )
    said.append("remote" if wanted.remote_only else None)
    work = (wanted.work or "").strip()
    said.append(work if work.lower().endswith("jobs") else f"{work} jobs".strip())
    if wanted.employers:
        said.append(f"at {_join(wanted.employers)}")
    if wanted.places:
        everywhere = any(place.lower() in ("anywhere", "any") for place in wanted.places)
        said.append("anywhere" if everywhere else f"in {_join(wanted.places)}")
    if wanted.skills:
        said.append(f"that ask for {_join(wanted.skills)}")
    if wanted.about:
        said.append(f"about {wanted.about}")
    if wanted.without_finnish:
        said.append("that don't need Finnish")
    if wanted.within_days:
        days = wanted.within_days
        said.append("listed today" if days == 1 else f"listed in the last {days} days")
    return " ".join(filter(None, said)) + (", newest first" if wanted.newest_first else "")


def _join(names: Sequence[str]) -> str:
    names = [name.strip() for name in names if name.strip()][:4]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _jobs(count: int) -> str:
    return "1 job" if count == 1 else f"{count} jobs"


def _count(total: int, strong: int, possible: int) -> str:
    said = _jobs(total)
    parts = [f"{strong} strong" if strong else "", f"{possible} possible" if possible else ""]
    kinds = " and ".join(filter(None, parts))
    if not kinds:
        return f"{said}, none of them a good match"
    return f"{said}, {kinds}"
