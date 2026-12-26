"""A run from the goal to the answer, with a model that follows a script."""

import json
import uuid
from collections.abc import Callable
from copy import copy
from functools import partial
from typing import Any

import httpx2
import pytest
import respx
from agents.testing import ScriptedModel
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import select

from landswell.agent import run
from landswell.agent.desk import Desk
from landswell.agent.models import ANSWER_NOW, RoutedModel
from landswell.agent.run import OFF_TOPIC, Earlier, Outcome, Reply, pursue
from landswell.agent.steps import Step, Steps
from landswell.core.config import Settings
from landswell.db.models import Application, Preferences
from landswell.llm.router import ROUTES, NoModelAvailable
from tests.agent_helpers import (
    FERRIES,
    GPT,
    SAUNAS,
    Opening,
    World,
    calls,
    chat,
    desk_of,
    refused,
    says,
    set_up,
)
from tests.cv_helpers import GROQ, model_reply
from tests.openrouter_helpers import KEY, SONNET

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

GOAL = "Find backend jobs in Tampere"
SEARCH = {"work": "backend", "places": ["Tampere"], "without_finnish": True}
NO_KEYS = Settings(environment="test", supabase_url="https://test-project.supabase.co")
OWN = (SONNET.as_model(SecretStr(KEY)), *ROUTES["run_agent"])


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id)


@pytest.fixture
async def desk(app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]) -> Desk:
    return await desk_of(app, user_id)


async def follow(desk: Desk, *script: Any, goal: str = GOAL, **values: Any) -> tuple[Outcome, Any]:
    """A run whose model follows the script. The small model that checks goals isn't there."""
    model = ScriptedModel(script)
    desk.settings = NO_KEYS
    outcome = await pursue(desk, goal, model=model, **values)
    model.assert_complete()
    return outcome, model


def heard(model: ScriptedModel) -> list[str]:
    """What the tools told the model, up to its last question."""
    assert model.last_call is not None
    return [
        str(item["output"])  # type: ignore[index]
        for item in model.last_call.input
        if isinstance(item, dict) and item.get("type") == "function_call_output"
    ]


async def test_from_a_goal_to_an_answer(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    seen: list[Step] = []

    async def listener(step: Step) -> None:
        seen.append(copy(step))

    desk = await desk_of(app, user_id, listener)
    outcome, model = await follow(
        desk,
        calls("search_jobs", "c1", why="Start with Tampere", **SEARCH),
        calls("read_jobs", "c2", ids=[ids[SAUNAS]]),
        says(f"One of them fits.\n#{ids[SAUNAS]}: They run a booking service. You know Python."),
    )

    assert (outcome.status, outcome.cut_short) == ("done", None)
    assert outcome.answer is not None and outcome.answer.text == "One of them fits."
    [note] = outcome.answer.jobs
    assert (note.job_id, note.by_model) == (ids[SAUNAS], True)
    # Each step is there before its tool begins, and again when it's done.
    assert [(step.kind, step.status) for step in seen] == [
        ("search_jobs", "working"),
        ("search_jobs", "done"),
        ("read_jobs", "working"),
        ("read_jobs", "done"),
    ]
    assert seen[0].title == "Looking for backend jobs in Tampere that don't need Finnish"
    first = model.first_call
    assert "You are Landswell." in first.system_instructions
    assert "Level: senior, 6 years of related work, master's degree" in first.system_instructions
    assert "Test Person" not in first.system_instructions
    assert first.input == [{"role": "user", "content": GOAL}]


# Asking the person


async def ask_to_save(desk: Desk, ids: dict[Opening, int]) -> dict[str, Any]:
    """A run up to the question whether to save two jobs. Returns what it paused with."""
    jobs = [
        {"id": ids[SAUNAS], "note": "You built pipelines in Python."},
        {"id": ids[FERRIES], "note": "You know Docker."},
    ]
    outcome, _ = await follow(
        desk,
        calls("search_jobs", "c0", **SEARCH),
        calls("read_jobs", "c1", ids=[ids[SAUNAS], ids[FERRIES]]),
        calls("save_jobs", "c2", why="For your list", jobs=jobs),
    )
    assert (outcome.status, outcome.answer) == ("waiting", None)
    # It goes to the database and back.
    return json.loads(json.dumps(outcome.paused))


async def saved(app: FastAPI, user_id: uuid.UUID) -> dict[int, str | None]:
    async with app.state.sessionmaker() as session:
        rows = await session.scalars(select(Application).where(Application.user_id == user_id))
        return {row.job_id: row.reason for row in rows}


async def resume(
    app: FastAPI, user_id: uuid.UUID, before: Desk, paused: Any, reply: Reply, *script: Any
) -> tuple[Desk, Outcome, Any]:
    """Later, on another server: only the steps and what the run paused with are left."""
    desk = await desk_of(app, user_id)
    desk.steps.all = [copy(step) for step in before.steps.all]
    outcome, model = await follow(desk, *script, paused=paused, replies=[reply])
    return desk, outcome, model


async def test_saving_waits_for_a_yes(
    app: FastAPI, user_id: uuid.UUID, desk: Desk, ids: dict[Opening, int]
) -> None:
    paused = await ask_to_save(desk, ids)

    step = desk.steps.all[-1]
    assert (step.kind, step.status, step.title) == ("save_jobs", "waiting", "Save 2 jobs")
    assert (step.why, step.jobs) == ("For your list", [ids[SAUNAS], ids[FERRIES]])
    assert not await saved(app, user_id)
    # The desk doesn't go along in the state of the run.
    assert paused["state"]["context"]["context"] == {}

    # They tick one of the two.
    reply = Reply("c2", yes=True, jobs=[ids[FERRIES]])
    desk, outcome, model = await resume(
        app, user_id, desk, paused, reply, says("I saved one of them.")
    )

    assert outcome.status == "done"
    assert await saved(app, user_id) == {ids[FERRIES]: "You know Docker."}
    step = desk.steps.all[-1]
    assert (step.status, step.title, step.jobs) == ("done", "Saved 1 job", [ids[FERRIES]])
    assert heard(model)[-1] == f"Saved: #{ids[FERRIES]}. They didn't want #{ids[SAUNAS]}."


async def test_a_word_with_the_yes_reaches_the_agent(
    app: FastAPI, user_id: uuid.UUID, desk: Desk, ids: dict[Opening, int]
) -> None:
    paused = await ask_to_save(desk, ids)
    desk.steps.all[-1].comment = "And tell me what they pay"
    _, _, model = await resume(
        app, user_id, desk, paused, Reply("c2", yes=True), says("They don't say.")
    )
    assert heard(model)[-1] == (
        f'Saved: #{ids[SAUNAS]}, #{ids[FERRIES]}. They added: "And tell me what they pay"'
    )


@pytest.mark.parametrize(
    ("reply", "told"),
    [
        (Reply("c2", yes=False), "They said no. Don't propose the same thing again."),
        (Reply("c2", yes=False, comment="Only remote ones"),
         'They said no. They said: "Only remote ones" Don\'t propose the same thing again.'),
        # A yes without any job ticked.
        (Reply("c2", yes=True, jobs=[]), "They said no. Don't propose the same thing again."),
    ],
)  # fmt: skip
async def test_a_no_changes_nothing(
    app: FastAPI, user_id: uuid.UUID, desk: Desk, ids: dict[Opening, int], reply: Reply, told: str
) -> None:
    paused = await ask_to_save(desk, ids)
    _, outcome, model = await resume(app, user_id, desk, paused, reply, says("I saved nothing."))

    assert outcome.status == "done"
    assert heard(model)[-1] == told
    assert not await saved(app, user_id)


@pytest.mark.parametrize(
    ("wanted", "after", "title", "found"),
    [
        ({"what": "places", "add": ["Berlin"], "remove": ["Helsinki"]},
         (["Berlin"], []), "Changed what you look for", "2 strong matches now, 2 before"),
        ({"what": "hidden_employers", "add": ["Acme"]},
         (["Helsinki"], ["Acme"]), "Hid jobs at Acme", "1 strong match now, 2 before"),
    ],
)  # fmt: skip
async def test_changing_preferences(
    app: FastAPI, user_id: uuid.UUID, desk: Desk, wanted: Any, after: Any, title: str, found: str
) -> None:
    outcome, _ = await follow(desk, calls("change_preferences", "c1", **wanted), goal="Change it")
    assert outcome.status == "waiting"
    paused = json.loads(json.dumps(outcome.paused))
    desk, outcome, model = await resume(
        app, user_id, desk, paused, Reply("c1", yes=True), says("Done.")
    )

    async with app.state.sessionmaker() as session:
        now = await session.get_one(Preferences, user_id)
        assert (now.locations, now.excluded_companies) == after
    # The scores are up to date with it already.
    step = desk.steps.all[-1]
    assert (step.title, step.status, step.found) == (title, "done", found)
    assert heard(model)[-1] == f"Done. In their places they have {found}."


async def test_the_person_never_sees_a_proposal_that_makes_no_sense(
    desk: Desk, ids: dict[Opening, int]
) -> None:
    outcome, model = await follow(
        desk,
        calls("change_preferences", "c1", what="places", add=["Helsinki"]),
        says("That's how it is already."),
    )
    assert outcome.status == "done"
    assert not desk.steps.all
    assert heard(model) == ["That changes nothing. Their places now: Helsinki."]


# When the model takes a shortcut


async def test_a_job_it_has_not_read_sends_it_back_once(
    desk: Desk, ids: dict[Opening, int]
) -> None:
    line = f"One fits.\n#{ids[SAUNAS]}: You know Python."
    outcome, model = await follow(
        desk, calls("search_jobs", "c1", **SEARCH), says(line), says(f"{line} And Docker.")
    )

    asked = model.last_call.input[-1]
    assert asked["content"] == (
        f"(Not yet. First read the ads you haven't read yet (#{ids[SAUNAS]}). "
        "Then write the whole answer again.)"
    )
    # The second answer counts, even though it still hasn't read the ad.
    assert outcome.answer is not None
    assert outcome.answer.jobs[0].text == "You know Python. And Docker."


@respx.mock
async def test_it_saves_the_jobs_when_they_asked_for_that(
    desk: Desk, settings: Settings, ids: dict[Opening, int]
) -> None:
    respx.post(GROQ).mock(return_value=model_reply({"about_work": True, "wants": ["jobs_saved"]}))
    jobs = [{"id": ids[SAUNAS], "note": "You know Python."}]
    model = ScriptedModel(
        [
            calls("search_jobs", "c1", **SEARCH),
            calls("read_jobs", "c2", ids=[ids[SAUNAS]]),
            says("Here they are."),
            calls("save_jobs", "c3", jobs=jobs),
        ]
    )
    outcome = await pursue(desk, "Shortlist one job", model=model)

    assert outcome.status == "waiting"
    assert "call save_jobs with the jobs you chose" in str(model.last_call)


@respx.mock
async def test_a_save_that_came_too_early_is_still_to_be_done(
    desk: Desk, settings: Settings, ids: dict[Opening, int]
) -> None:
    respx.post(GROQ).mock(return_value=model_reply({"about_work": True, "wants": ["jobs_saved"]}))
    jobs = [{"id": ids[SAUNAS], "note": "You know Python."}]
    model = ScriptedModel(
        [
            calls("search_jobs", "c1", **SEARCH),
            calls("save_jobs", "c2", jobs=jobs),
            calls("read_jobs", "c3", ids=[ids[SAUNAS]]),
            says("Here it is."),
            says("Here it is."),
        ]
    )
    outcome = await pursue(desk, "Shortlist one job", model=model)

    _, refused, read = heard(model)[:3]
    assert refused.startswith("First read #") and refused.endswith("Then call save_jobs again.")
    assert read.endswith("Next, call save_jobs with the jobs you chose.)")
    assert "because they asked for that" in str(model.last_call)
    assert outcome.answer is not None
    assert outcome.answer.text.endswith("I haven't saved anything.")


@respx.mock
@pytest.mark.parametrize(
    ("reply", "told", "text"),
    [
        (Reply("ours", yes=True), None, "This one fits. It's on your board now."),
        (Reply("ours", yes=False), None, "This one fits."),
        (Reply("ours", yes=True, comment="What do they pay?"),
         '(Saved: #{}. They added: "What do they pay?")', "They don't say."),
        (Reply("ours", yes=False, comment="Only remote ones"),
         "(They said no. They said: \"Only remote ones\" Don't propose the same thing again.)",
         "They don't say."),
    ],
)  # fmt: skip
async def test_we_ask_when_it_never_gets_to_saving(
    app: FastAPI, user_id: uuid.UUID, desk: Desk, ids: dict[Opening, int], reply: Reply,
    told: str | None, text: str,
) -> None:  # fmt: skip
    respx.post(GROQ).mock(return_value=model_reply({"about_work": True, "wants": ["jobs_saved"]}))
    here = says(f"This one fits. Shall I save it?\n#{ids[SAUNAS]}: You know Python.")
    looks = calls("search_jobs", "c1", **SEARCH), calls("read_jobs", "c2", ids=[ids[SAUNAS]])
    waiting = await pursue(desk, "Shortlist one job", model=ScriptedModel([*looks, here, here]))

    step = desk.steps.all[-1]
    assert (waiting.status, step.status, step.title) == ("waiting", "waiting", "Save 1 job")
    assert step.proposal == {"jobs": [{"id": ids[SAUNAS], "note": "You know Python."}]}
    assert not await saved(app, user_id)

    step.comment = reply.comment
    paused = json.loads(json.dumps(waiting.paused))
    script = [says("They don't say.")] if told else []
    later, outcome, model = await resume(app, user_id, desk, paused, reply, *script)

    assert outcome.status == "done" and outcome.answer is not None
    assert outcome.answer.text == text
    # Without a comment there's nothing left to ask a model.
    if told:
        assert model.last_call.input[-1]["content"] == told.format(ids[SAUNAS])
    assert await saved(app, user_id) == ({ids[SAUNAS]: "You know Python."} if reply.yes else {})
    assert later.steps.all[-1].title == ("Saved 1 job" if reply.yes else "Save 1 job")


@respx.mock
async def test_what_it_was_asked_and_did_not_do_is_in_the_answer(
    desk: Desk, settings: Settings, ids: dict[Opening, int]
) -> None:
    respx.post(GROQ).mock(return_value=model_reply({"about_work": True, "wants": ["letter"]}))
    model = ScriptedModel(
        [calls("search_jobs", "c1", **SEARCH), says("Here it is."), says("I like this one.")]
    )
    outcome = await pursue(desk, "Write a letter for the best one", model=model)

    assert "call draft_cover_letter, and don't write a letter yourself" in str(model.last_call)
    assert outcome.answer is not None
    assert outcome.answer.text == "I like this one. I haven't written a letter."


@respx.mock
async def test_a_goal_that_has_nothing_to_do_with_work(desk: Desk, settings: Settings) -> None:
    route = respx.post(GROQ).mock(return_value=model_reply({"about_work": False, "wants": []}))
    earlier = Earlier(GOAL, "None fit.")
    model = ScriptedModel([says("Boil the potatoes first.")])
    outcome = await pursue(desk, "A salmon soup recipe", earlier=earlier, model=model)

    assert outcome.answer is not None
    assert (outcome.status, outcome.answer.text) == ("done", OFF_TOPIC)
    question = json.loads(route.calls.last.request.content)["messages"][1]["content"]
    assert question == f"EARLIER QUESTION\n{GOAL}\n\nMESSAGE\nA salmon soup recipe"


async def test_a_question_about_the_answer_before(desk: Desk, ids: dict[Opening, int]) -> None:
    answer = f"One fits.\n#{ids[SAUNAS]} Backend Engineer at Borealis: You know SQL."
    desk.earlier = frozenset([ids[SAUNAS]])
    outcome, model = await follow(
        desk, says("It's remote."), goal="Why?", earlier=Earlier(GOAL, answer)
    )

    assert [item["role"] for item in model.first_call.input] == ["user", "assistant", "user"]
    assert outcome.answer is not None and outcome.answer.text == "It's remote."


# Real models, with stand-ins for the providers


type Providers = Callable[..., World]


@pytest.fixture
def providers(monkeypatch: pytest.MonkeyPatch) -> Providers:
    def set_up(**replies: Any) -> World:
        world = World(**replies)
        client = httpx2.AsyncClient(transport=httpx2.MockTransport(world))
        monkeypatch.setattr(run, "RoutedModel", partial(RoutedModel, http_client=client))
        # The small model says yes to every goal.
        monkeypatch.setattr(run, "ask", _no_model)
        return world

    return set_up


async def _no_model(*_: Any, **__: Any) -> Any:
    raise NoModelAvailable(configured=False)


async def test_every_step_knows_what_it_cost(
    desk: Desk, settings: Settings, providers: Providers
) -> None:
    sent = json.dumps({"why": "Look", **SEARCH})
    providers(gpt=[
        chat(tool="search_jobs", sent=sent, tokens=(1_000, 0, 50)),
        chat("None of them fit.", tokens=(1_500, 1_000, 20)),
    ])  # fmt: skip
    outcome = await pursue(desk, GOAL)

    assert outcome.answer is not None and outcome.answer.text == "None of them fit."
    [step] = desk.steps.all
    assert step.asked is not None
    assert (step.asked.input_tokens, step.asked.model) == (1_000, "gpt-oss-120b on Groq")
    assert (len(desk.steps.answers), desk.steps.tokens) == (2, 2_570)


async def test_someone_stops_it(desk: Desk, settings: Settings, providers: Providers) -> None:
    world = providers(gpt=[chat(tool="search_jobs", sent=json.dumps({"why": "Look"} | SEARCH))])

    async def stop_asked() -> bool:
        return bool(desk.steps.all)

    outcome = await pursue(desk, GOAL, stop_asked=stop_asked)

    assert (outcome.status, outcome.answer) == ("stopped", None)
    assert len(world.asked) == 1


async def test_waiting_for_a_free_model_is_a_step(
    desk: Desk, settings: Settings, providers: Providers
) -> None:
    busy = refused(429, "Slow down", retry_after="3")
    providers(gpt=[busy, chat("None fit.")], qwen=[busy], cloudflare=[refused(500, "Down")])
    pauses: list[float] = []

    async def pause(seconds: float) -> None:
        pauses.append(seconds)

    outcome = await pursue(desk, GOAL, pause=pause)

    # The clock didn't move, so it waited as long as it may and gave up.
    assert outcome.cut_short in (None, "models_busy", "time")
    step = desk.steps.all[0]
    assert (step.kind, step.title) == ("wait", "Waited for a free model")
    assert sum(pauses) > 3 and max(pauses) <= 2


async def test_when_every_model_is_busy_the_rules_answer(
    desk: Desk, settings: Settings, ids: dict[Opening, int], providers: Providers
) -> None:
    busy = refused(429, "Slow down", retry_after="900")
    providers(
        gpt=[chat(tool="search_jobs", sent=json.dumps({"why": "Look"} | SEARCH)), busy],
        qwen=[busy], cloudflare=[busy],
    )  # fmt: skip
    outcome = await pursue(desk, GOAL)

    assert (outcome.status, outcome.cut_short) == ("done", "models_busy")
    assert outcome.retry_at is not None and outcome.answer is not None
    assert outcome.answer.text == (
        "The free models are all busy, so the agent had to stop early. "
        "These are the best jobs it had found by then."
    )
    assert outcome.answer.jobs[0].job_id == ids[SAUNAS]
    assert "You meet 2 of its 3 skill requirements" in outcome.answer.jobs[0].text


async def test_without_models_or_time(
    desk: Desk, settings: Settings, providers: Providers, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk.settings = NO_KEYS
    missing = await pursue(desk, GOAL)
    assert missing.cut_short == "models_missing" and missing.answer is not None
    assert missing.answer.text.startswith("No language model is set up here")

    desk.settings = settings
    providers(gpt=[chat()])
    monkeypatch.setattr(run, "RUN_SECONDS", 0.0)
    late = await pursue(desk, GOAL)
    assert late.cut_short == "time" and late.answer is not None
    assert late.answer.text == "The agent ran out of time before it was done."


async def test_a_model_that_never_gets_to_an_answer(
    desk: Desk, settings: Settings, providers: Providers
) -> None:
    looks = [
        chat(tool="search_jobs", sent=json.dumps({"why": "Look", "work": work}))
        for work in ("backend", "data", "cloud", "python", "java", "sales", "go", "design")
    ]
    world = providers(gpt=[*looks, chat("None of them fit.")])
    outcome = await pursue(desk, GOAL)

    assert (outcome.status, outcome.cut_short) == ("done", None)
    assert len(world.asked) == run.MAX_QUESTIONS
    # The last question comes without tools.
    assert world.asked[-1]["messages"][-1]["content"] == ANSWER_NOW
    assert world.asked[-1]["tool_choice"] == "none"
    assert "tool_choice" not in world.asked[-2]


async def test_their_own_model_may_take_longer(
    desk: Desk, settings: Settings, providers: Providers
) -> None:
    works = ("backend", "data", "cloud", "python", "java", "sales", "go", "design", "testing",
             "security", "mobile", "games", "embedded", "support", "platform")  # fmt: skip
    looks = [
        chat(tool="search_jobs", sent=json.dumps({"why": "Look", "work": work}),
             tokens=(4_000, 0, 60))
        for work in works
    ]  # fmt: skip
    world = providers(own=[*looks, chat("None of them fit.")])

    outcome = await pursue(desk, GOAL, models=OWN)

    assert (outcome.status, outcome.cut_short) == ("done", None)
    assert set(world.models) == {SONNET.name} and len(world.asked) == run.OWN_QUESTIONS
    assert world.asked[-1]["messages"][-1]["content"] == ANSWER_NOW


async def test_a_free_model_goes_on_where_theirs_stopped(
    desk: Desk, settings: Settings, providers: Providers
) -> None:
    look = chat(tool="search_jobs", sent=json.dumps({"why": "Look"} | SEARCH))
    world = providers(own=[look, refused(402, "Out of credits")], gpt=[chat("None of them fit.")])

    outcome = await pursue(desk, GOAL, models=OWN)

    assert outcome.answer is not None and outcome.answer.text == "None of them fit."
    assert world.models == [SONNET.name, SONNET.name, GPT]
    search, went_on = desk.steps.all
    assert search.asked is not None and search.asked.model == "claude-sonnet-5.6 on OpenRouter"
    assert (went_on.kind, went_on.title, went_on.status) == (
        "wait", "Went on with a free model", "done",
    )  # fmt: skip
    assert went_on.found == (
        "Claude Sonnet 5.6 didn't answer: there's no credit left in your OpenRouter account."
    )


async def test_the_questions_before_a_pause_count_too(
    app: FastAPI, user_id: uuid.UUID, desk: Desk, settings: Settings, ids: dict[Opening, int],
    providers: Providers,
) -> None:  # fmt: skip
    def look(work: str) -> httpx2.Response:
        return chat(tool="search_jobs", sent=json.dumps({"why": "Look", "work": work}))

    looks = map(look, ("backend", "data", "cloud", "python", "java", "sales"))
    read = {"why": "Before I save it", "ids": [ids[SAUNAS]]}
    save = {"why": "For your list", "jobs": [{"id": ids[SAUNAS], "note": "You know Python."}]}
    reads = [chat(tool=name, sent=json.dumps(sent)) for name, sent in
             (("read_jobs", read), ("save_jobs", save))]  # fmt: skip
    providers(gpt=[*looks, *reads])
    waiting = await pursue(desk, GOAL)
    assert (waiting.status, desk.steps.questions) == ("waiting", 8)

    paused = json.loads(json.dumps(waiting.paused))
    [call_id] = [step.call_id for step in desk.steps.all if step.call_id]
    later = await desk_of(app, user_id)
    later.steps = Steps(
        earlier=[copy(step) for step in desk.steps.all],
        questions=paused["questions"], tokens=desk.steps.tokens,
    )  # fmt: skip
    # Whoever says something gets a few more, though not a whole run again.
    world = providers(gpt=[*map(look, ("design", "testing", "security")), chat("I saved one.")])
    outcome = await pursue(later, GOAL, paused=paused, replies=[Reply(call_id or "", yes=True)])

    assert (outcome.status, outcome.cut_short) == ("done", None)
    assert outcome.answer is not None and outcome.answer.text == "I saved one."
    assert world.asked[-1]["messages"][-1]["content"] == ANSWER_NOW
    assert (len(world.asked), later.steps.questions) == (run.AFTER_A_REPLY, 12)
