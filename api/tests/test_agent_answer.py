"""Holding the agent's answer to what its tools and the profile say."""

import uuid
from datetime import timedelta

import pytest
from fastapi import FastAPI

from landswell.agent.answer import (
    NOTHING_LEFT,
    Answer,
    JobNote,
    best_so_far,
    check_answer,
    now_saved,
    without_saving,
)
from landswell.agent.desk import Desk, SeenJob
from landswell.llm.plain import has_link, tidy_line, without_marks
from tests.agent_helpers import (
    BERLIN,
    FERRIES,
    OLD,
    PIPELINES,
    SAUNAS,
    Opening,
    call,
    desk_of,
    last_day,
    set_up,
)

GOAL = "Find backend jobs in Tampere"


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(db: None, app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id)


@pytest.fixture
async def desk(app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]) -> Desk:
    """After a search in Tampere, and a look at the ads it brought up."""
    desk = await desk_of(app, user_id)
    await call(desk, "search_jobs", work="backend", places=["Tampere"], without_finnish=True)
    await call(desk, "read_jobs", ids=[ids[SAUNAS], ids[FERRIES]])
    return desk


@pytest.mark.db
async def test_an_answer_as_models_write_it(desk: Desk, ids: dict[Opening, int]) -> None:
    saunas, ferries = ids[SAUNAS], ids[FERRIES]
    said = (
        "**Two** of these fit you \u2014 one is remote.\n\n"
        f"- **#{saunas}**: Backend Engineer at Borealis: They keep a booking service running. "
        "You built pipelines in Python and Spark. Kubernetes isn\u2019t on your profile.\n"
        f"* #{ferries} \u2013 They want Python, SQL and Docker. You wrote dbt models.\n"
        "#999999: They want magic.\n\n"
        "The rest need Finnish."
    )

    answer = await check_answer(desk, said, GOAL)

    assert answer.text == "Two of these fit you, one is remote.\n\nThe rest need Finnish."
    assert [(note.job_id, note.text, note.by_model) for note in answer.jobs] == [
        (saunas, "They keep a booking service running. You built pipelines in Python and Spark. "
         "Kubernetes isn't on your profile.", True),
        (ferries, "They want Python, SQL and Docker. You wrote dbt models.", True),
    ]  # fmt: skip
    # A job that never came up can't be recommended.
    assert answer.dropped == ("#999999: They want magic.",)
    assert answer.said == said


@pytest.mark.db
@pytest.mark.parametrize(
    ("sentence", "kept"),
    [
        ("You built pipelines in Python and Spark.", "You built pipelines in Python and Spark."),
        # Without the praise it's a fact.
        ("You have strong Python and SQL skills.", "You have Python and SQL skills."),
        ("They want strong Python skills.", "They want strong Python skills."),
        ("They ask for Kubernetes, which you haven't used.",
         "They ask for Kubernetes, which you haven't used."),
        # The ad's skill, given to the person.
        ("You have used Kubernetes.", None),
        # Neither side says so.
        ("They want Rust.", None),
        ("You have 12 years of experience.", None),
        ("You know Python, but you lack Docker.", None),
        ("You can apply at https://example.com/jobs.", None),
        # The first is on the profile, and the other from the example in our instructions.
        ("You built pipelines in Python at Some Company.",
         "You built pipelines in Python at Some Company."),
        ("You wrote REST APIs in Python at Example Oy for two years.", None),
        # Says nothing about either side.
        ("A great match!", None),
    ],
)  # fmt: skip
async def test_what_may_be_said_about_a_job(
    desk: Desk, ids: dict[Opening, int], sentence: str, kept: str | None
) -> None:
    answer = await check_answer(desk, f"One fits.\n#{ids[SAUNAS]}: {sentence}", GOAL)

    [note] = answer.jobs
    if kept is None:
        assert not note.by_model
        # Our own rules say how well it fits instead.
        assert note.text.startswith("You meet 2 of its 3 skill requirements")
    else:
        assert (note.text, note.by_model) == (kept, True)


@pytest.mark.db
@pytest.mark.parametrize(
    ("sentence", "kept"),
    [
        ("They want Go, which isn't on your profile.", True),
        ("You know Python, but not Go.", True),
        ("You've written services in Go.", False),
        ("You know Python and Go.", False),
    ],
)
async def test_a_skill_with_an_everyday_name(
    db: None, app: FastAPI, user_id: uuid.UUID, sentence: str, kept: bool
) -> None:
    [(_, job_id)] = (await set_up(app, user_id, Opening("Developer", ("Python or Go",)))).items()
    desk = await desk_of(app, user_id)
    await call(desk, "read_jobs", ids=[job_id])
    [note] = (await check_answer(desk, f"One fits.\n#{job_id}: {sentence}", GOAL)).jobs
    assert note.by_model is kept


@pytest.mark.db
@pytest.mark.parametrize(
    ("line", "kept"),
    [
        # With the title in front of it, although nobody asked for that.
        ("Backend Engineer at Borealis \u2013 you know Python and Docker; missing Kubernetes.",
         "You know Python and Docker; missing Kubernetes."),
        ("Backend Engineer, Borealis, remote. You know Python and Docker.",
         "You know Python and Docker."),
        ("The ad was listed 3 days ago, and you know Python.",
         "The ad was listed 3 days ago, and you know Python."),
        ("The ad was listed 9 days ago, and you know Python.", None),
        # What it means for them is theirs to say.
        ("You built pipelines in Python and Spark, matching the platform focus.",
         "You built pipelines in Python and Spark."),
        ("You know Docker, which fits their infrastructure work.", "You know Docker."),
        # What comes after "missing" has to be missing.
        ("You know Docker; missing Python.", None),
        ("You know Python. No missing skills.", "You know Python."),
        ("You know Python. No major gaps noted.", "You know Python."),
        ("You know Python. You meet all requirements.", "You know Python."),
    ],
)  # fmt: skip
async def test_a_line_about_a_job_the_way_models_write_it(
    desk: Desk, ids: dict[Opening, int], line: str, kept: str | None
) -> None:
    [note] = (await check_answer(desk, f"One fits.\n#{ids[SAUNAS]}: {line}", GOAL)).jobs
    assert (note.text if note.by_model else None) == kept


@pytest.mark.db
async def test_nothing_missing_when_nothing_is(desk: Desk, ids: dict[Opening, int]) -> None:
    said = "You know Python and Docker. No missing skills."
    [note] = (await check_answer(desk, f"One fits.\n#{ids[FERRIES]}: {said}", GOAL)).jobs
    assert (note.text, note.by_model) == (said, True)


@pytest.mark.db
@pytest.mark.parametrize(
    ("said", "jobs", "text"),
    [
        ("The best new role this week is at Borealis.", (SAUNAS, OLD),
         "The best new role this week is at Borealis."),
        # That one has been there for months, and they asked for new ones.
        ("The best new role is at Cargo.", (OLD,),
         "The best role is at Cargo. It was listed 6 months ago."),
        ("Only older ads came up.", (OLD,), "Only older ads came up."),
        ("There are no new jobs like that.", (OLD,),
         "There are no new jobs like that."),
        # One of these is a strong match, and the other only a possible one.
        ("Two strong backend roles are open.", (SAUNAS, FERRIES), "Two backend roles are open."),
        ("These strong matches are both open.", (SAUNAS,), "These strong matches are both open."),
        ("The search has 1 strong and 2 possible matches.", (SAUNAS, FERRIES),
         "The search has 1 strong and 2 possible matches."),
        # Our own count, for one that's wrong.
        ("Here are two backend roles, all strong matches for you.", (SAUNAS, FERRIES),
         "Here are two backend roles. 1 is a strong match and 1 is a possible match."),
        ("Both are weak matches for you.", (SAUNAS, FERRIES),
         "1 is a strong match and 1 is a possible match."),
        ("Both are strong or possible matches.", (SAUNAS, FERRIES),
         "Both are strong or possible matches."),
        ("Here is a recent backend role that doesn't need Finnish.", (OLD,),
         "These fit you best of what I found. It was listed 6 months ago."),
        ("Here are recent backend roles that don't need Finnish.", (OLD,),
         "Here are backend roles that don't need Finnish. It was listed 6 months ago."),
    ],
)  # fmt: skip
async def test_how_new_and_how_strong_they_are(
    desk: Desk, ids: dict[Opening, int], said: str, jobs: tuple[Opening, ...], text: str
) -> None:
    lines = [f"#{ids[job]}: You know Python." for job in jobs]
    answer = await check_answer(desk, "\n".join([said, *lines]), "Find new backend jobs")
    assert answer.text == text


@pytest.mark.db
@pytest.mark.parametrize(
    ("goal", "jobs", "text"),
    [
        # Listed three and five days ago.
        ("What's new this week?", (SAUNAS, FERRIES), "These two fit."),
        ("Which of today's jobs fit me?", (SAUNAS, FERRIES),
         "These two fit. None of these came up today: the latest was listed 3 days ago."),
        ("Which of this week's new jobs fit me?", (OLD,),
         "These two fit. It didn't come up this week: it was listed 6 months ago."),
    ],
)  # fmt: skip
async def test_since_when_they_asked_for_new_ones(
    desk: Desk, ids: dict[Opening, int], goal: str, jobs: tuple[Opening, ...], text: str
) -> None:
    lines = [f"#{ids[job]}: You know Python." for job in jobs]
    assert (await check_answer(desk, "\n".join(["These two fit.", *lines]), goal)).text == text


@pytest.mark.db
async def test_a_number_in_a_list_is_no_job(desk: Desk) -> None:
    answer = await check_answer(desk, "Learn this first.\n#1: Docker, or Kubernetes.", GOAL)
    assert (answer.text, answer.jobs) == ("Learn this first.\nDocker, or Kubernetes.", ())


@pytest.mark.db
async def test_the_job_someone_means(desk: Desk, ids: dict[Opening, int]) -> None:
    among = [ids[SAUNAS], ids[FERRIES], ids[OLD]]
    assert desk.meant("I applied to the Borealis job yesterday", among) == [ids[SAUNAS]]
    assert desk.meant("The senior job at Cargo", among) == [ids[OLD]]
    # Two that it could be, and three that all are.
    assert desk.meant("The backend job", among[1:]) == among[1:]
    assert desk.meant("The backend job", among) == []
    assert desk.meant("I had an interview today", among) == []
    assert desk.meant("Anything", []) == []


@pytest.mark.db
async def test_what_may_be_said_about_the_last_day_to_apply(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    day = await last_day(app, ids[SAUNAS], 12)
    desk = await desk_of(app, user_id)
    await call(desk, "read_jobs", ids=[ids[SAUNAS]])

    for on, kept in ((day, True), (day + timedelta(days=1), False)):
        said = f"You know Python and Docker. Apply by {on:%-d %B}."
        [note] = (await check_answer(desk, f"One fits.\n#{ids[SAUNAS]}: {said}", GOAL)).jobs
        assert note.text == (said if kept else "You know Python and Docker.")


@pytest.mark.db
@pytest.mark.parametrize(
    ("sentence", "kept"),
    [
        ("I found 3 jobs, and 2 of them are in Tampere.", True),
        ("You know Python and Docker.", True),
        # Advice may name a skill they don't have, when an ad asks for it.
        ("You could learn Kubernetes next.", True),
        ("You know Kubernetes.", False),
        ("Kubernetes isn't on your profile.", True),
        ("Docker isn't on your profile.", False),
        ("I found 17 jobs in Tampere.", False),
        ("Learn Terraform next.", False),
        ("Write to jobs@example.com today.", False),
        ("You built pipelines at Some Company.", True),
        ("You built pipelines at Example Oy.", False),
        ("The first one, #{saunas}, is remote.", "The first one, Backend Engineer at Borealis, "
         "is remote."),
        ("One is #{saunas} at Borealis.", "One is Backend Engineer at Borealis."),
        ("The best is #{berlin}.", False),
    ],
)  # fmt: skip
async def test_what_may_be_said_around_the_jobs(
    desk: Desk, ids: dict[Opening, int], sentence: str, kept: bool | str
) -> None:
    sentence = sentence.format(saunas=ids[SAUNAS], berlin=ids[BERLIN])
    answer = await check_answer(desk, sentence, GOAL)

    if kept is False:
        assert (answer.text, answer.dropped) == (NOTHING_LEFT, (sentence,))
    else:
        assert answer.text == (sentence if kept is True else kept)


@pytest.mark.db
async def test_jobs_named_in_passing_get_a_card(desk: Desk, ids: dict[Opening, int]) -> None:
    said = (
        "Ask at Borealis about the Backend Engineer role first, then #{ferries}. "
        "The other Backend Engineer job isn't close."
    )
    answer = await check_answer(desk, said.format(ferries=ids[FERRIES]), GOAL)
    assert [note.job_id for note in answer.jobs] == [ids[SAUNAS], ids[FERRIES]]
    assert not any(note.by_model for note in answer.jobs)

    # It has a line for the jobs it means.
    lines = f"Not like Backend Engineer at Borealis.\n#{ids[FERRIES]}: You know Docker."
    assert [note.job_id for note in (await check_answer(desk, lines, GOAL)).jobs] == [ids[FERRIES]]


@pytest.mark.db
async def test_the_jobs_that_a_text_names(desk: Desk) -> None:
    jobs = (
        ("Data Engineer", "Oura"),
        ("Data Engineer", "Wolt"),
        ("Senior Data Engineer", "Oura"),
        ("\u6570\u636e", "\u5fae"),
        ("Senior Data Engineer", "Oura"),
    )
    desk.seen = {number: SeenJob(*job, score=80) for number, job in enumerate(jobs, 1)}
    # The same title and employer twice, and one of the two is on their board.
    desk.stands = {5: "saved"}
    for text, named in {
        "Data Engineer at Wolt, and Senior Data Engineer at Oura": [2, 5],
        "Oura's Senior Data Engineer job, or Wolt, where they want a data engineer": [5, 2],
        "The Data Engineer role (Helsinki, hybrid) at Oura": [1],
        "Data Engineer jobs are rare. I looked in the whole country, and also at Wolt.": [],
        "Data Engineer": [],
        "Wolt": [],
        "": [],
    }.items():
        assert desk.named_in(text) == named, text


@pytest.mark.db
async def test_an_early_end_shows_the_best_there_is(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    desk = await desk_of(app, user_id)
    assert (await best_so_far(desk, "Too busy.")).text == "Too busy."

    await call(desk, "search_jobs", places=["anywhere"])
    answer = await best_so_far(desk, "Too busy.", most=2)

    assert answer.text == "Too busy. These are the best jobs it had found by then."
    assert [note.job_id for note in answer.jobs] == [ids[PIPELINES], ids[BERLIN]]
    assert not any(note.by_model for note in answer.jobs)


# When we asked whether to save its jobs


def test_what_it_says_about_saving_goes() -> None:
    said = "Two fit. I haven't saved them. Shall I?\n#12: You saved a week with Go.\nSave both?"
    assert without_saving(said) == "Two fit.\n#12: You saved a week with Go.\n"


@pytest.mark.parametrize(
    ("saved", "named", "also"),
    [
        (0, 2, ""),
        (1, 1, " It's on your board now."),
        (2, 2, " They're on your board now."),
        (1, 2, " The one you picked is on your board now."),
        (2, 3, " The 2 you picked are on your board now."),
    ],
)
def test_an_answer_from_before_the_yes_says_what_was_saved(
    saved: int, named: int, also: str
) -> None:
    jobs = tuple(JobNote(job_id, "You know Go.") for job_id in range(named))
    after = now_saved(Answer("Here you are.", jobs), saved)
    assert after == Answer(f"Here you are.{also}", jobs)
    # Not twice.
    assert now_saved(after, saved) == after


# Plain words


@pytest.mark.parametrize(
    ("written", "plain"),
    [
        ("**Two** `new` jobs", "Two new jobs"),
        ("Remote \u2014 from Finland", "Remote, from Finland"),
        ("3\u20135 years", "3-5 years"),
        ("Ask them \u2013 it\u2019s open", "Ask them, it's open"),
        ("back\u2011end\u00a0work", "back-end work"),
        ("A API and a MSc, a map", "An API and an MSc, a map"),
        ("Apply by January 3, 2027.", "Apply by 3 January 2027."),
        ("Open until Dec. 31st, and from Sept 5 on", "Open until 31 Dec, and from 5 Sept on"),
        ("In May 2 people joined", "In May 2 people joined"),
        ("All of them by March 2024", "All of them by March 2024"),
        ("On call from May 1 2 days a week", "On call from May 1 2 days a week"),
    ],
)
def test_marks_and_dashes_go(written: str, plain: str) -> None:
    assert without_marks(written) == plain


def test_links_and_long_lines() -> None:
    assert has_link("See www.example.com") and has_link("a@b.fi") and has_link("[here](/jobs)")
    assert not has_link("Node.js and CI/CD at 10 a.m.")
    assert tidy_line("Looking for\n  backend work in Tampere", 22) == "Looking for backend\u2026"
