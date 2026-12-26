"""What someone has told about themselves: which of it goes with an ad or a question, and who gets
to read it."""

import json
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import replace
from typing import Any, get_args

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import Profile
from landswell.interviews.topics import Asked, likely_questions, outline_of, to_keep
from landswell.letters.claims import Grounds, check_claims
from landswell.letters.ideas import REASONS, fields_of, in_other_words
from landswell.letters.plan import plan_for
from landswell.letters.questions import stories_for, story_asked_for, to_tell_first
from landswell.letters.stories import KINDS, ROOM_IN_A_LETTER, stories_of, that_answer, that_fits
from landswell.letters.write import Writer
from landswell.llm.grounding import Line
from landswell.profile.shapes import MAX_STORIES, MAX_STORY, StoryTopic
from tests.agent_helpers import PIPELINES, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ
from tests.letter_helpers import BUSY, Letters, draft
from tests.tailor_helpers import sides

# "Tulva runs card payments for banks and fintechs in 16 countries."
TILL = "I worked at a till for two summers, and I still know what a queue does when payments fail."
OUR_TILL = {"topic": "path", "text": f"{TILL} That's why I went into software."}
QUARREL = {
    "topic": "conflict",
    "text": "A colleague and I disagreed about who owns a number. We put both on the page for a "
    "week, and then everyone knew.",
}
SLIP = {
    "topic": "mistake",
    "text": "I sent a report with last year's prices to forty shops. I wrote to all of them the "
    "same morning.",
}
CELLO = {"topic": "free_time", "text": "I play the cello in an orchestra of amateurs."}


def told(*stories: dict[str, str], **more: Any) -> Grounds:
    return sides(stories=list(stories), **more).grounds


# What they're about


def test_every_kind_has_its_words() -> None:
    assert set(KINDS) == set(get_args(StoryTopic))
    labels = [kind.label for kind in KINDS.values()]
    assert len(set(labels)) == len(labels)
    # A quarrel isn't a reason to write to somebody.
    assert [topic for topic, kind in KINDS.items() if not kind.a_reason] == [
        "mistake", "conflict", "hard", "feedback", "leaving", "free_time",
    ]  # fmt: skip


def test_a_story_is_read_sentence_by_sentence() -> None:
    [story] = stories_of(
        [
            {"topic": "enjoys", "text": "I like slow pages.\nThey tell you where to look.\n\n"},
            {"topic": "other", "text": " \n "},
        ]
    )
    assert story.topic == "enjoys"
    assert story.lines == (
        Line("I like slow pages.", "Likes about the work"),
        Line("They tell you where to look.", "Likes about the work"),
    )


def test_nobody_gets_a_phone_number() -> None:
    [story] = stories_of([{"topic": "other", "text": "Call me at +358 40 123 4567 any time."}])
    assert "4567" not in " ".join(line.text for line in story.lines)


@pytest.mark.parametrize(
    "private",
    [
        "I'd like to earn 4,200 euros a month.",
        "My notice period is one month.",
        "I need a residence permit for that.",
        "I could start in March.",
        "My salary hasn't changed in three years.",
        "I asked for \u20ac300 more.",
    ],
)
def test_pay_permits_and_the_first_day_stay_away_from_models(private: str) -> None:
    [story] = stories_of([{"topic": "leaving", "text": f"I've learned what I could. {private}"}])
    assert [line.text for line in story.for_models] == ["I've learned what I could."]
    # Unless it's all they said, a model hears about the rest.
    [alone] = stories_of([{"topic": "leaving", "text": private}])
    assert alone.for_models == ()
    assert that_answer([alone], "Why do you want to leave your job?") == ()


@pytest.mark.parametrize(
    "harmless",
    [
        "I started in a small company in 2019.",
        "I like to start with the test.",
        "I wrote the payroll service for 300 people.",
        "We earned the trust of the shops again.",
    ],
)
def test_and_nothing_else_does(harmless: str) -> None:
    [story] = stories_of([{"topic": "proud", "text": harmless}])
    assert story.for_models == story.lines


# Which one goes with a question

QUESTIONS: dict[str, tuple[StoryTopic, ...]] = {
    "Tell us about a time you disagreed with a colleague.": ("conflict",),
    "Tell us about a mistake you made.": ("mistake",),
    "What are you most proud of?": ("proud",),
    "What motivates you?": ("enjoys", "next", "path"),
    "What do you enjoy about programming?": ("enjoys", "next", "path"),
    "Why do you want to join us?": ("enjoys", "next", "path"),
    "Tell us about yourself.": ("path", "enjoys", "next"),
    "How did you become a developer?": ("path", "enjoys", "next"),
    "What are your strengths?": ("asked_for", "feedback", "proud"),
    "Why should we hire you?": ("asked_for", "feedback", "proud"),
    "What are you looking for in your next role?": ("next", "enjoys"),
    "What do you do in your free time?": ("free_time",),
    "How many years have you worked with Python?": (),
    "Describe your experience with PostgreSQL.": (),
}


@pytest.mark.parametrize(("question", "topics"), QUESTIONS.items())
def test_what_a_question_is_about(question: str, topics: tuple[StoryTopic, ...]) -> None:
    assert stories_for(question) == topics


def test_a_story_told_once_is_enough() -> None:
    question = "Tell us about a time you disagreed with a colleague."
    assert story_asked_for(question) == "conflict"
    assert to_tell_first(question) == "What was it about, what did you do, and how did it end?"
    assert to_tell_first(question, ["mistake", "proud"]) == to_tell_first(question)
    assert to_tell_first(question, ["conflict"]) is None
    assert story_asked_for("What are you most proud of?") is None


def test_the_stories_that_answer_a_question() -> None:
    stories = stories_of([OUR_TILL, QUARREL, SLIP, CELLO])

    def for_it(question: str) -> list[StoryTopic]:
        return [each.topic for each in that_answer(stories, question)]

    assert for_it("Tell us about a conflict at work.") == ["conflict"]
    assert for_it("How did you get into this field?") == ["path"]
    assert for_it("What do you do outside of work?") == ["free_time"]
    assert for_it("Describe your experience with PostgreSQL.") == []
    # It isn't about any of the topics, and still has a lot to do with one of them.
    assert for_it("What happens at a till when card payments fail?") == ["path"]


def test_no_more_than_a_model_has_room_for() -> None:
    long = [{"topic": "proud", "text": f"The {each}. " + "I built it. " * 80} for each in "abcde"]
    assert len(that_answer(stories_of(long), "What are you proud of?")) == 2
    short = [{"topic": "proud", "text": f"I built {each}."} for each in ("a boat", "a till", "it")]
    many = stories_of([*short, *short])
    assert len(that_answer(many, "What are you proud of?")) == 3


# Which one goes into a letter


def test_a_letter_tells_what_has_to_do_with_the_employer() -> None:
    grounds = told(QUARREL, CELLO, OUR_TILL)
    [story] = grounds.told
    assert story.topic == "path"
    # The model reads it first, and the checks know all of them.
    assert grounds.profile[0] == Line(TILL, "How it began")
    assert not any("cello" in line.text for line in grounds.profile)
    assert any("cello" in line.text for line in grounds.whole_profile)
    assert [line.where for line in grounds.said] == [
        "A disagreement", "A disagreement", "Free time", "How it began", "How it began",
    ]  # fmt: skip


@pytest.mark.parametrize("other", [QUARREL, SLIP, CELLO, {"topic": "proud", "text": "I ski."}])
def test_and_nothing_when_nothing_does(other: dict[str, str]) -> None:
    grounds = told(other)
    assert grounds.told == ()
    assert plan_for(grounds) == plan_for(told())


def test_only_as_much_of_it_as_a_letter_has_room_for() -> None:
    before = "I grew up in a small town with one street and two buses a day. " * 4
    after = "Then I moved away and forgot about it for a while, as you do at that age. " * 6
    [story] = told({"topic": "path", "text": f"{before}{TILL} {after}"}).told
    texts = [line.text for line in story.lines]
    assert texts[0] == TILL
    assert sum(map(len, texts)) <= ROOM_IN_A_LETTER < len(before + TILL + after)


def test_a_field_is_named_more_than_once() -> None:
    nurse = stories_of([{"topic": "path", "text": "I was a nurse on a ward before I wrote code."}])
    wards = [Line("We write software for hospitals."), Line("It has to work at night, too.")]
    assert that_fits(nurse, wards) is None
    wards.append(Line("Our customers are clinics and hospitals in four countries."))
    assert that_fits(nurse, wards) == nurse[0]
    # What everyone offers their staff isn't what they're about.
    benefits = [Line("Health insurance from the first day"), Line("Health checks every year")]
    assert fields_of(line.text for line in benefits) == []


def test_reasons_in_other_words() -> None:
    ad = "You'll talk to our customers every week"
    assert in_other_words(ad, "I like to see people use what I've built.", REASONS) == 1
    assert in_other_words(ad, "I like a quiet afternoon with a hard bug.", REASONS) == 0


def test_the_plan_with_a_story() -> None:
    plan, without = plan_for(told(OUR_TILL)), plan_for(told())
    assert plan and without and plan.story
    assert f"\nTOLD: {TILL} That's why I went into software. (How it began)" in str(plan)
    assert plan.in_words.endswith("It uses your own words about how you got into this work.")
    # Something else makes room for it.
    assert (plan.closest, len(plan.more), len(without.more)) == (without.closest, 1, 2)
    # What they've said about this very job is the better reason, and a short letter has no room.
    grounds = told(OUR_TILL)
    with_a_reason = plan_for(grounds.with_own_words("I pay with your terminal every day."))
    short = plan_for(grounds, short=True)
    assert with_a_reason and with_a_reason.story is None and short and short.story is None


def test_no_gap_when_they_told_about_it() -> None:
    kafka = {"topic": "proud", "text": "At home I run Kafka for the sensors in our cellar."}
    plan, without = plan_for(told(kafka)), plan_for(told())
    assert without and without.gap and without.gap.names == ("Apache Kafka",)
    assert plan and plan.gap is None


# Whether it's true


def test_what_they_told_is_true() -> None:
    sentence = "I worked at a till for two summers."
    assert check_claims(sentence, told(OUR_TILL)).doubts == ()
    assert check_claims(sentence, told()).doubts
    # Also when a model never got to read it.
    assert check_claims("I play the cello in an orchestra.", told(CELLO)).doubts == ()
    # Two summers are two.
    assert check_claims("I worked at a till for five summers.", told(OUR_TILL)).doubts


def test_a_question_brings_other_stories() -> None:
    grounds = told(OUR_TILL, QUARREL)
    asked = grounds.with_question("Tell us about a disagreement with a colleague.")
    assert [story.topic for story in asked.told] == ["conflict"]
    labels = {line.where for line in asked.profile}
    assert "A disagreement" in labels and "How it began" not in labels
    # What's there besides them stays as it was.
    rest = [line for line in grounds.profile if line.where != "How it began"]
    assert list(asked.profile[2:]) == rest
    assert grounds.with_question(None) is grounds


def test_what_they_say_and_keep_is_told_once() -> None:
    question = "Tell us about a disagreement with a colleague."
    grounds = told(QUARREL).with_own_words(QUARREL["text"])
    assert grounds.with_question(question).told == ()
    other = told(QUARREL).with_own_words("We disagreed about a number.")
    assert other.with_question(question).told


# What the models get


@pytest.fixture
def groq() -> Iterator[respx.Route]:
    with respx.mock:
        respx.post(CLOUDFLARE).mock(return_value=BUSY)
        yield respx.post(GROQ)


@pytest.fixture
async def session(db: None, app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


def _heard(route: respx.Route) -> tuple[str, str]:
    """The instructions and the rest of the last question."""
    system, user = json.loads(route.calls.last.request.content)["messages"]
    return system["content"], user["content"]


PIPELINES_AT_KUURA = "At Kuura I run forty Airflow pipelines every night for the sales reports."
LONG = "When a number looks wrong, a check I wrote in Python stops the pipeline. " * 7


@pytest.mark.db
async def test_a_letter_gets_the_story_in_its_plan(
    session: AsyncSession, settings: Settings, groq: respx.Route
) -> None:
    groq.mock(return_value=draft([PIPELINES_AT_KUURA], [LONG], [TILL]))
    written = await Writer(session, settings, told(OUR_TILL)).letter("Mira Lind")
    system, user = _heard(groq)
    assert "3. TOLD, in one or two sentences that stay close to their words." in system
    assert f"PROFILE\n1. How it began: {TILL}\n" in user and "\nTOLD: " in user
    assert TILL in written.body
    assert written.steps[1].found and "your own words" in written.steps[1].found

    await Writer(session, settings, told(QUARREL)).letter("Mira Lind")
    system, user = _heard(groq)
    assert "TOLD" not in system + user and "disagree" not in user


@pytest.mark.db
async def test_an_answer_gets_the_stories_that_it_needs(
    session: AsyncSession, settings: Settings, groq: respx.Route
) -> None:
    question = "Tell us about a time you disagreed with a colleague."
    said = "A colleague and I disagreed about who owns a number."
    groq.mock(return_value=draft([said]))
    # Nobody has to be asked about it first.
    written = await Writer(session, settings, told(OUR_TILL, QUARREL)).answer(question)
    assert (written.body, written.asks) == (said, None)
    assert written.steps[0].found and written.steps[0].found.endswith(
        "and your own words about a disagreement at work. Your profile doesn't show 1 thing the "
        "ad asks for."
    )
    system, user = _heard(groq)
    assert 'Lines that begin with "A disagreement:" are what they\'ve told' in system
    assert "A disagreement: We put both on the page" in user
    assert "How it began" not in user

    aloud = await Writer(session, settings, told(QUARREL)).answer(question, aloud=True)
    assert aloud.body == said and '"A disagreement:"' in _heard(groq)[0]

    asked = groq.call_count
    written = await Writer(session, settings, told(OUR_TILL)).answer(question)
    assert written.asks and groq.call_count == asked


# In the interview


def _outline(topic: str, *stories: dict[str, str], about: str = "") -> list[tuple[str, str]]:
    both = sides(stories=list(stories))
    asked = next(
        each for each in likely_questions(both)
        if each.topic == topic and (not about or each.about == about)
    )  # fmt: skip
    return [(point.label, point.text) for point in outline_of(asked, both) if point.kind == "yours"]


def test_their_stories_help_in_an_interview() -> None:
    assert _outline("opening", OUR_TILL) == [
        ("In your own words, about how you got into this work", OUR_TILL["text"])
    ]
    likes = {"topic": "enjoys", "text": "I like it when a report opens before the coffee is done."}
    assert _outline("motive", OUR_TILL, likes) == [
        ("In your own words, about what you like about your work", likes["text"])
    ]
    assert _outline("motive", QUARREL) == []


@pytest.mark.parametrize(
    ("about", "story"), [("disagree", QUARREL), ("mistake", SLIP), ("quality", SLIP)]
)
def test_a_story_for_the_question_about_one(about: str, story: dict[str, str]) -> None:
    both = sides(stories=[CELLO, story])
    asked = Asked("story", "Tell us about it.", about)
    yours, ended = outline_of(asked, both)
    assert (yours.kind, yours.text) == ("yours", story["text"])
    assert ended.label == "How it ended"
    # Without one they have to think of it.
    kinds = [point.kind for point in outline_of(asked, sides(stories=[CELLO]))]
    assert "yours" not in kinds and kinds[-3:] == ["you", "you", "you"]


def test_other_stories_help_when_they_come_close() -> None:
    lunch = "I explain databases to people who sell shoes. I draw a warehouse, and it works."
    both = sides(stories=[{"topic": "asked_for", "text": lunch}])
    asked = Asked("story", "When did you last explain something technical to people?", "explain")
    assert outline_of(asked, both)[0].text == lunch


def test_what_an_answer_could_be_kept_as() -> None:
    def kept(asked: Asked, *stories: dict[str, str]) -> StoryTopic | None:
        return to_keep(asked, told(*stories))

    # A model may have put it in other words.
    quarrel = Asked("story", "When did you and a colleague see things differently?", "disagree")
    assert kept(quarrel) == "conflict"
    assert kept(quarrel, QUARREL) is None
    assert kept(quarrel, SLIP) == "conflict"
    assert kept(Asked("own", "What do you do in your free time?")) == "free_time"
    assert kept(Asked("skill", "How well do you know Python?", "python")) is None


def test_a_story_for_a_question_of_their_own() -> None:
    both = sides(stories=[CELLO, SLIP, OUR_TILL])
    asked = Asked("own", "Tell us about a project that went wrong.")
    assert [point.text for point in outline_of(asked, both)] == [SLIP["text"]]


# In the app


@pytest.mark.db
@pytest.mark.usefixtures("db")
class TestStories:
    async def test_they_are_kept_in_order(
        self, client: httpx.AsyncClient, make_token: TokenFactory, app: FastAPI
    ) -> None:
        user_id = uuid.uuid4()
        headers = auth(make_token(user_id))
        assert (await client.get("/profile", headers=headers)).json()["stories"] == []
        async with app.state.sessionmaker() as session:
            changed = select(Profile.updated_at).where(Profile.user_id == user_id)
            before = await session.scalar(changed)
        body = {"stories": [SLIP, {"topic": "proud", "text": "  I built it.\n\nAlone.  "}]}
        saved = await client.put("/profile/stories", json=body, headers=headers)
        assert saved.status_code == 200, saved.text
        assert saved.json()["stories"] == [
            SLIP,
            {"topic": "proud", "text": "I built it.\n\nAlone."},
        ]
        # No score depends on them.
        async with app.state.sessionmaker() as session:
            assert await session.scalar(changed) == before
        gone = await client.put("/profile/stories", json={"stories": []}, headers=headers)
        assert gone.json()["stories"] == []

    @pytest.mark.parametrize(
        "stories",
        [
            [{"topic": "proud", "text": "  "}],
            [{"topic": "salary", "text": "4,000"}],
            [{"topic": "proud", "text": "x" * (MAX_STORY + 1)}],
            [{"topic": "proud", "text": "x"}] * (MAX_STORIES + 1),
        ],
    )
    async def test_what_cannot_be_kept(
        self, client: httpx.AsyncClient, make_token: TokenFactory, stories: list[dict[str, str]]
    ) -> None:
        headers = auth(make_token(uuid.uuid4()))
        response = await client.put("/profile/stories", json={"stories": stories}, headers=headers)
        assert response.status_code == 422

    async def test_a_question_says_which_story_it_is_about(
        self, client: httpx.AsyncClient, make_token: TokenFactory, app: FastAPI
    ) -> None:
        user_id = uuid.uuid4()
        ids = await set_up(app, user_id, PIPELINES)
        letters = Letters(client, auth(make_token(user_id=user_id)))
        letters.application = (await letters.done("PUT", f"/jobs/{ids[PIPELINES]}/saved"))["id"]
        path = f"/applications/{letters.application}/answers"

        async def ask(question: str) -> tuple[str | None, bool]:
            answer = await letters.done("POST", path, question=question)
            return answer["story"], answer["asks"] is not None

        assert await ask("Tell us about a mistake you made.") == ("mistake", True)
        assert await ask("What do you like about Spark?") == (None, False)
        # Only they can say this, so there's nothing to keep for a model.
        assert await ask("What are your salary expectations?") == (None, False)
        async with app.state.sessionmaker() as session:
            await session.execute(update(Profile).values(stories=[SLIP]))
            await session.commit()
        texts = await letters.texts()
        assert [(each["story"], each["asks"]) for each in texts["answers"]] == [(None, None)] * 3


def test_a_label_only_goes_out_with_its_story() -> None:
    """Long lines get shorter on the way to a model, so the ad's story is told by its label."""
    grounds = told({"topic": "path", "text": f"{TILL} " + "It was a long summer. " * 60}, SLIP)
    asked = grounds.with_question("Tell us about a mistake.")
    assert not any(line.where == "How it began" for line in asked.profile)
    assert replace(asked, told=()).profile == asked.profile
