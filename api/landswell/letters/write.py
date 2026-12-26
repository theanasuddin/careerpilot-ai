"""Writing a letter or an answer: a draft, both checks, and another go at what fails one.

The model writes plain text. One that has to name its lines between the sentences, or fill in
fields, writes sentences and no letter. Rules look up every sentence afterwards and find what it
rests on. Where only a part of a sentence doesn't hold, they cut that part, and every other word
stays. What can't be cut goes back to the model that wrote it, then to another one, and the rules
have the last word. What's left after that is for the person to decide. Every step is told as it
happens, so they can watch.
"""

import re
import time
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.core.steps import Rewrite, Step, Steps, TellSteps
from landswell.letters.claims import Grounds, lost
from landswell.letters.instructions import (
    for_a_fix,
    for_a_letter,
    for_an_answer,
    for_an_answer_aloud,
    letter_shape,
)
from landswell.letters.plan import Plan, plan_for
from landswell.letters.questions import to_tell_first
from landswell.letters.review import RestsOn, Review, Sentence, is_another, review
from landswell.letters.shorter import shorter
from landswell.letters.sides import said_to_them
from landswell.letters.style import (
    ANOTHER_GAP,
    LEADS_NOWHERE,
    NOT_ASKED,
    SAID_TWICE,
)
from landswell.letters.text import halved, sentences_of, words_in
from landswell.llm.grounding import Line
from landswell.llm.plain import has_link, tidy_sentence
from landswell.llm.providers import Model
from landswell.llm.router import (
    ROUTES,
    SOONEST_ANSWER,
    NoModelAvailable,
    Routes,
    ask,
    ask_for_text,
    first_free,
)
from landswell.profile.shapes import StoryTopic
from landswell.voice.tones import Opening
from landswell.voice.voice import Voice

# At most, and at least. A model that thinks first needs most of it for that.
MAX_OUTPUT, MIN_OUTPUT = 4_500, 600
MAX_ANSWER_OUTPUT, MIN_ANSWER_OUTPUT = 4_000, 500
MAX_FIX_OUTPUT, MIN_FIX_OUTPUT = 1_600, 300
# How often the sentences with a problem go back.
ROUNDS = 2
# A draft with fewer words isn't a letter, and another model gets a try.
TOO_SHORT, TOO_SHORT_WHEN_SHORT = 90, 45
# An answer in a form, when the form doesn't say how long it can be, and at most.
ANSWER_WORDS, MOST_ANSWER_WORDS, FEWEST_ANSWER_WORDS = 100, 160, 10
# Spaces and commas included. It leaves some room, because models can't count.
CHARS_A_WORD = 7
LONGEST_ASK = 200
NOTHING_LEFT = "Nothing on your profile answers this yet. What would you say?"
MAX_LINES_NAMED = 4
# Models can take a minute or more on a busy day. After this long, what's there has to do.
MAX_SECONDS = 150.0
# The one that writes best is worth waiting for, when it's only busy for a moment.
PATIENCE = 10.0


class Fix(BaseModel):
    number: int
    # In this order, so the model picks its lines before it writes.
    ad: list[int]
    profile: list[int]
    text: str


class Fixes(BaseModel):
    sentences: list[Fix]


# How an answer begins that is a question back.
_ASKS = re.compile(r"^\W*ASK\b\W*", re.IGNORECASE)
# "Which project are you proudest of?" leaves the work to the person.
_LEAVES_IT = re.compile(
    r"^(?:which|what) (?:\w+ ){0,3}?(?:projects?|(?:pieces? of )?work|achievements?|strengths?)\b",
    re.IGNORECASE,
)
# A listener takes in less than a reader.
WORDS_ALOUD = 120


@dataclass(frozen=True)
class Written:
    body: str
    # The lines each sentence was written from, as far as a model said so.
    named: dict[str, RestsOn]
    made_by: str
    steps: list[Step]
    # What the person would have to say first. There's no body then.
    asks: str | None = None
    # What a letter begins with.
    opens: Opening | None = None


@dataclass(frozen=True)
class Reworded:
    """A sentence in other words, which can be two."""

    sentences: list[str]
    named: dict[str, RestsOn]
    # Those that only what the person just said backs up.
    vouched: list[str]


type _Paragraphs = list[list[str]]
# What comes in the place of a sentence, given its number and the text before and after it: other
# sentences, or none. None to keep it.
type _Instead = Callable[[int, Sentence, _Paragraphs, _Paragraphs], list[str] | None]


class Writer:
    """Writes one text for one person, and tells how it goes."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        grounds: Grounds,
        *,
        user_id: uuid.UUID | None = None,
        tell: TellSteps | None = None,
        voice: Voice = Voice(),  # noqa: B008
        routes: Routes = ROUTES,
        seconds: float = MAX_SECONDS,
        system: str | None = None,
    ) -> None:
        """`routes` puts the model first that the person has picked. `system` is another text
        than usual for a letter, to try one out."""
        self.grounds = grounds
        self.named: dict[str, RestsOn] = {}
        self._steps = Steps(tell)
        self._session, self._settings, self._user_id = session, settings, user_id
        self._writers, self._fixers = routes["write_text"], routes["fix_letter"]
        # Why the model they've picked didn't write it, if it didn't.
        self._instead: str | None = None
        self._voice = voice
        self._system = system
        self._plan: Plan | None = None
        self._opens: Opening = "them"
        self._question: str | None = None
        self._ends = time.monotonic() + seconds

    @property
    def steps(self) -> list[Step]:
        return self._steps.so_far

    async def letter(
        self, name: str | None, *, short: bool = False, opens: Opening = "them"
    ) -> Written:
        """Raises NoModelAvailable when there's no draft. After that, there's always a letter."""
        self._opens = opens = self._can_open(opens)
        await self._steps.begin("read", "Reading the ad and your profile")
        await self._steps.done("Read the ad and your profile", self._what_there_is())
        plan = self._plan = plan_for(self.grounds, short=short)
        if plan:
            await self._steps.begin("plan", "Choosing what goes in")
            await self._steps.done("Chose what goes in", plan.in_words)
        await self._steps.begin("draft", "Writing a first draft")
        try:
            paragraphs, made_by = await self._draft(plan, short=short, opens=opens)
        except NoModelAvailable:
            await self._steps.failed("No first draft", "Every model is busy right now.")
            raise
        words = words_in(_joined(paragraphs))
        await self._steps.done("Wrote a first draft", self._said(words), made_by=made_by)
        text = _joined(await self._polished(paragraphs))
        voice = self._voice
        body = "\n\n".join([voice.hello(self.grounds.company), text, voice.bye(name)])
        return Written(body, self._named_in(text), made_by, self.steps, opens=opens)

    async def answer(
        self, question: str, *, max_chars: int | None = None, aloud: bool = False
    ) -> Written:
        """An answer to a question in a form, or in an interview when it's to be said aloud. Or
        what the person would have to say first. Raises NoModelAvailable when there's neither."""
        self._ask_about(question)
        told: list[StoryTopic] = [story.topic for story in self.grounds.told]
        if not self.grounds.own and (tell := to_tell_first(question, told)):
            await self._steps.begin("read", "Reading the question")
            await self._steps.done("Has a question for you", tell)
            return Written("", {}, "", self.steps, asks=tell)
        await self._steps.begin("read", "Reading the question, the ad and your profile")
        there_is = self._what_there_is()
        await self._steps.done("Read the question, the ad and your profile", there_is)
        await self._steps.begin("draft", "Writing an answer")
        try:
            draft, made_by = await self._draft_answer(question, max_chars, aloud=aloud)
        except NoModelAvailable:
            await self._steps.failed("No answer", "Every model is busy right now.")
            raise
        if isinstance(draft, str):
            await self._steps.done("Has a question for you", draft, made_by=made_by)
            return Written("", {}, made_by, self.steps, asks=draft)
        words = words_in(" ".join(draft))
        await self._steps.done("Wrote an answer", self._said(words), made_by=made_by)
        paragraphs = await self._polished([draft])
        kept = await self._cut_to(max_chars, paragraphs[0]) if paragraphs else []
        text = " ".join(kept)
        asks = None if text else NOTHING_LEFT
        return Written(text, self._named_in(text), made_by, self.steps, asks)

    async def again(
        self, found: Review, sentence: str, wish: str | None, *, question: str | None = None
    ) -> Reworded | None:
        """One sentence in other words, the way the person wants it. None when nothing better
        came of it. Raises NoModelAvailable."""
        self._ask_about(question)
        paragraphs = [[each.text for each in line.sentences] for line in found.lines]
        here = next(index for index, each in enumerate(paragraphs) if sentence in each)
        at = paragraphs[here].index(sentence)
        before = [*paragraphs[:here], paragraphs[here][:at]]
        after = [paragraphs[here][at + 1 :], *paragraphs[here + 1 :]]
        number = [each.text for each in found.sentences].index(sentence) + 1
        old = found.sentences[number - 1]
        wrong = problems_of(old)
        if wish:
            wrong.append(f"The person wants this: {wish}")
        elif not wrong:
            wrong.append("Say the same in other words.")
        good_enough = max(_badness(old) - 1, 0)
        without, self.grounds = self.grounds, self.grounds.with_own_words(wish)
        models = self._fixers
        for left in reversed(range(ROUNDS)):
            fixes, made_by = await self._ask_to_fix(found, {number: wrong}, models)
            models = _another_first(models, made_by)
            if not (new := fixes.get(number)):
                return None
            there = self._in_place(before, new, after)
            # Someone who asked for something gets the last try as it is, with its marks.
            if new != [sentence] and (_problems(there) <= good_enough or (wish and not left)):
                break
            wrong.append(f"This was tried already: {' '.join(new)}")
            wrong += [problem for each in there for problem in problems_of(each)]
        else:
            return None
        self.grounds = without
        doubted = {each.text for each in self._in_place(before, new, after) if each.in_doubt}
        vouched = [each.text for each in there if each.text in doubted and not each.in_doubt]
        return Reworded(new, {each: self.named[each] for each in new}, vouched)

    def _said(self, words: int) -> str:
        """How long a draft is, and why it isn't from the model they've picked."""
        return f"{words} words. {self._instead}" if self._instead else f"{words} words"

    def _ask_about(self, question: str | None) -> None:
        self._question = question
        self.grounds = self.grounds.with_question(question)

    def _named_in(self, text: str) -> dict[str, RestsOn]:
        return {sentence: basis for sentence, basis in self.named.items() if sentence in text}

    @property
    def _left(self) -> float:
        """The seconds there are for the next question."""
        return self._ends - time.monotonic()

    def _what_there_is(self) -> str:
        grounds = self.grounds
        said = f"{len(grounds.ad)} lines of the ad and {len(grounds.profile)} of your profile"
        if grounds.own:
            said += ", and what you said about this job"
        elif self._question and grounds.told:
            said += f", and your own words about {grounds.told[0].yours}"
        if missing := len(grounds.missing):
            things = "thing" if missing == 1 else "things"
            said += f". Your profile doesn't show {missing} {things} the ad asks for"
        return said + "."

    # The draft

    def _can_open(self, opens: Opening) -> Opening:
        """A letter can't begin with a reason that nobody gave."""
        return "work" if opens == "reason" and not self.grounds.own else opens

    def _instructions(self, plan: Plan | None, *, short: bool, opens: Opening) -> str:
        shape = letter_shape(
            opens=opens,
            short=short,
            gap=plan is None or plan.gap is not None,
            may_confess=bool(self.grounds.own),
            told=plan is not None and plan.story is not None,
        )
        return (self._system or for_a_letter(self._voice, opens)).replace("{shape}", shape)

    async def who_would_write(self, *, short: bool, opens: Opening = "them") -> Model | None:
        """The model that a letter would come from right now."""
        plan = plan_for(self.grounds, short=short)
        opens = self._can_open(opens)
        prompt = self._instructions(plan, short=short, opens=opens) + self._sources(plan)
        return await first_free(
            self._session,
            self._settings,
            self._writers,
            prompt,
            max_output=MAX_OUTPUT,
            min_output=MIN_OUTPUT,
            user_id=self._user_id,
        )

    async def _draft(
        self, plan: Plan | None, *, short: bool, opens: Opening
    ) -> tuple[_Paragraphs, str]:
        models = self._writers
        best: tuple[_Paragraphs, str] | None = None
        enough = TOO_SHORT_WHEN_SHORT if short else TOO_SHORT
        while models:
            try:
                answer = await ask_for_text(
                    self._session,
                    self._settings,
                    "write_text",
                    system=self._instructions(plan, short=short, opens=opens),
                    user=self._sources(plan),
                    max_output=MAX_OUTPUT,
                    min_output=MIN_OUTPUT,
                    user_id=self._user_id,
                    models=models,
                    temperature=0.6,
                    seconds=self._left,
                    patience=PATIENCE,
                )
            except NoModelAvailable:
                if best is None:
                    raise
                break
            self._instead = self._instead or answer.instead
            paragraphs = self._paragraphs(answer.value)
            words = words_in(_joined(paragraphs))
            if words >= enough:
                return paragraphs, answer.model.label
            if answer.model.is_own:
                self._instead = f"The draft by {answer.model.title} was too short."
            if words and best is None:
                best = paragraphs, answer.model.label
            models = models[models.index(answer.model) + 1 :]
        if best is None:
            raise NoModelAvailable(configured=True)
        return best

    async def _draft_answer(
        self, question: str, max_chars: int | None, *, aloud: bool
    ) -> tuple[list[str] | str, str]:
        """The sentences of an answer, or a question to the person."""
        told = [story.label for story in self.grounds.told]
        system = (
            for_an_answer_aloud(WORDS_ALOUD, told)
            if aloud
            else for_an_answer(self._voice, words_for(max_chars), told)
        )
        models = self._writers
        leaves_it: tuple[str, str] | None = None
        while models:
            answer = await ask_for_text(
                self._session,
                self._settings,
                "write_text",
                system=system,
                user=self._sources(),
                max_output=MAX_ANSWER_OUTPUT,
                min_output=MIN_ANSWER_OUTPUT,
                user_id=self._user_id,
                models=models,
                temperature=0.6,
                seconds=self._left,
                patience=PATIENCE,
            )
            self._instead = self._instead or answer.instead
            asks = _ASKS.sub("", answer.value, count=1)
            if asks == answer.value:
                sentences = [each for found in self._paragraphs(asks) for each in found]
                if sentences:
                    return sentences, answer.model.label
            asks = tidy_sentence(asks)
            if asks.endswith("?") and len(asks) <= LONGEST_ASK and not has_link(asks):
                if leaves_it or not _LEAVES_IT.match(asks):
                    return asks, answer.model.label
                # Another model may choose. If it asks as well, there's a reason.
                leaves_it = asks, answer.model.label
            models = models[models.index(answer.model) + 1 :]
        if leaves_it:
            return leaves_it
        raise NoModelAvailable(configured=True)

    async def _cut_to(self, max_chars: int | None, sentences: list[str]) -> list[str]:
        """Leave out sentences from the end until it fits in the form's box."""
        kept = list(sentences)
        while max_chars and len(kept) > 1 and len(" ".join(kept)) > max_chars:
            kept.pop()
        if cut := len(sentences) - len(kept):
            await self._steps.begin("fix", "Making it fit")
            left_out = f"Left out {'the last one' if cut == 1 else f'the last {cut}'}."
            await self._steps.done(
                f"Cut it to {max_chars:,} characters",
                left_out,
                changes=[Rewrite(was=each, now="", why=[]) for each in sentences[len(kept) :]],
            )
        return kept

    def _sources(self, plan: Plan | None = None) -> str:
        """The lines to write from. A letter has a plan too, which names the gap to talk about."""
        grounds = self.grounds
        parts = [f"QUESTION\n{self._question}"] if self._question else []
        parts += [
            f"AD\n{_numbered(grounds.ad)}",
            f"PROFILE\n{_numbered([*grounds.profile, *grounds.own])}",
        ]
        numbers = [str(grounds.ad.index(line) + 1) for line in grounds.missing]
        if plan:
            parts.append(f"THE PLAN\n{plan}")
        elif numbers:
            parts.append(f"NOT DONE YET\nLines {', '.join(numbers)} of the ad")
        return "\n\n".join(parts)

    def _tidied(self, text: str, ad: Sequence[int], profile: Sequence[int]) -> list[str]:
        """The sentences of what a model gave as one. Keeps in mind which lines they were
        written from."""
        mine = [*self.grounds.profile, *self.grounds.own]
        rests_on = RestsOn(_named(ad, self.grounds.ad), _named(profile, mine))
        sentences = [each for paragraph in self._paragraphs(text) for each in paragraph]
        self.named |= dict.fromkeys(sentences, rests_on)
        return sentences

    def _paragraphs(self, text: str) -> _Paragraphs:
        """The sentences of each paragraph that a model gave, without greetings and goodbyes, and
        with what rules can put right about how they sound."""
        lines = _GREETS.sub("", text, count=1).splitlines()
        theirs = [line.text for line in self.grounds.whole_ad]
        mine = [line.text for line in [*self.grounds.whole_profile, *self.grounds.own]]
        found = [
            [
                half
                for sentence in sentences_of(tidy_sentence(line))
                if not _GOODBYE.match(sentence)
                for half in halved(
                    self._voice.said(said_to_them(sentence, theirs, mine)), self._voice.longest
                )
            ]
            for line in (_NUMBERED.sub("", line) for line in lines)
        ]
        return [sentences for sentences in found if sentences]

    # The checks, and what they lead to

    async def _polished(self, paragraphs: _Paragraphs) -> _Paragraphs:
        found = await self._checked(paragraphs, again=False)
        shortened, changes = _with(found, self._shortened)
        if changes:
            await self._steps.begin("fix", "Taking out what doesn't hold")
            await self._steps.done(
                _what_went(changes), "Every other word is the same.", changes=changes
            )
            paragraphs = shortened
            found = await self._checked(paragraphs, again=True)
        models = self._fixers
        # What a model made of a sentence that wasn't any better.
        tried: dict[str, str] = {}
        for left in reversed(range(ROUNDS)):
            wrong = _to_write_again(found, tried)
            count = len(wrong)
            if not count or self._left < SOONEST_ANSWER:
                break
            await self._steps.begin("fix", f"Writing {_sentences(count)} again")
            try:
                paragraphs, changes, made_by = await self._fixed(
                    found, wrong, models, tried, last=not left
                )
            except NoModelAvailable:
                await self._steps.failed(
                    f"Couldn't write {_sentences(count)} again",
                    "Every model is busy right now, so it's left for you.",
                )
                break
            models = _another_first(models, made_by)
            if not changes:
                await self._steps.done("Tried again", "Nothing better came of it.", made_by=made_by)
                continue
            await self._steps.done(
                f"Wrote {_sentences(len(changes))} again", made_by=made_by, changes=changes
            )
            found = await self._checked(paragraphs, again=True)
        return paragraphs

    async def _checked(self, paragraphs: _Paragraphs, *, again: bool) -> Review:
        await self._steps.begin(
            "check", "Checking them again" if again else "Checking every sentence"
        )
        found = self._review(paragraphs)
        title = "Checked again" if again else f"Checked {_sentences(len(found.sentences))}"
        await self._steps.done(title, in_words(found))
        return found

    def _review(self, paragraphs: _Paragraphs) -> Review:
        return review(
            _joined(paragraphs), self.grounds, named=self.named, plan=self._plan,
            voice=self._voice, opens=self._opens,
        )  # fmt: skip

    def _shortened(
        self, _: int, old: Sentence, before: _Paragraphs, after: _Paragraphs
    ) -> list[str] | None:
        """A sentence without the part that's wrong with it, when nothing sound goes with that."""
        if not _badness(old):
            return None
        for new in shorter(old.text):
            fine = not _problems(self._in_place(before, [new], after))
            if fine and not _loses(old, [*before, [new], *after]):
                return [new]
        alone = not before[-1] and not after[0]
        return [] if not alone and _says_nothing_new(old, [*before, *after]) else None

    async def _fixed(
        self,
        found: Review,
        wrong: Mapping[int, list[str]],
        models: tuple[Model, ...],
        tried: dict[str, str],
        *,
        last: bool,
    ) -> tuple[_Paragraphs, list[Rewrite], str]:
        """Ask for better sentences, and keep those that are."""
        fixes, made_by = await self._ask_to_fix(found, wrong, models)

        def instead(
            number: int, old: Sentence, before: _Paragraphs, after: _Paragraphs
        ) -> list[str] | None:
            if (new := fixes.get(number)) is None:
                return None
            better = self._worth(new, old, before, after, last=last)
            if better is None and new:
                tried[old.text] = " ".join(new)
            return better

        paragraphs, changes = _with(found, instead)
        return paragraphs, changes, made_by

    async def _ask_to_fix(
        self, found: Review, wrong: Mapping[int, Sequence[str]], models: tuple[Model, ...]
    ) -> tuple[dict[int, list[str]], str]:
        """New sentences for those that have something wrong with them, by their numbers. An
        empty list says to leave one out."""
        answer = await ask(
            self._session,
            self._settings,
            "fix_letter",
            system=for_a_fix(self._voice),
            user=f"{self._sources()}\n\n{_to_fix(found.sentences, wrong)}",
            answer=Fixes,
            max_output=MAX_FIX_OUTPUT,
            min_output=MIN_FIX_OUTPUT,
            user_id=self._user_id,
            models=models,
            temperature=0.3,
            seconds=self._left,
            patience=PATIENCE,
        )
        fixes = {
            fix.number: self._tidied(fix.text, fix.ad, fix.profile)
            for fix in answer.value.sentences
            if fix.number in wrong
        }
        return fixes, answer.model.label

    def _worth(
        self,
        new: list[str],
        old: Sentence,
        before: _Paragraphs,
        after: _Paragraphs,
        *,
        last: bool,
    ) -> list[str] | None:
        """What comes in the place of a sentence: the same one put right, or nothing. None to keep
        it."""
        if new == [old.text]:
            return None
        there = self._in_place(before, new, after)
        # A model that runs out of things to say tells the same again.
        there = [each for each in there if not _too_much(each)]
        if not there:
            # Better no sentence than one that isn't true, that comes twice or that says nothing.
            # But the other model gets a try first, when something about it is sound.
            rest = [*before, *after]
            nothing_sound = _says_nothing_new(old, rest) or not _loses(old, rest)
            return [] if (old.in_doubt or _too_much(old)) and (last or nothing_sound) else None
        kept = [each.text for each in there]
        if _problems(there) >= _badness(old) or _loses(old, [*before, kept, *after]):
            return None
        return None if is_another(" ".join(kept), old.text, self.grounds.company) else kept

    def _in_place(
        self, before: _Paragraphs, new: Sequence[str], after: _Paragraphs
    ) -> list[Sentence]:
        """New sentences, checked in the text they'd stand in. Their paragraph begins with the
        last of those before, and ends with the first of those after."""
        text = [*before[:-1], [*before[-1], *new, *after[0]], *after[1:]]
        start = len(self._review([*before]).sentences)
        return self._review(text).sentences[start : start + len(new)]


def _with(found: Review, instead: _Instead) -> tuple[_Paragraphs, list[Rewrite]]:
    """The text with something else in the place of some sentences, and what changed."""
    old_ones = [[sentence.text for sentence in line.sentences] for line in found.lines]
    paragraphs: _Paragraphs = []
    changes: list[Rewrite] = []
    number = 0
    for here, line in enumerate(found.lines):
        if line.kind != "text":
            paragraphs.append(old_ones[here])
            continue
        done: list[str] = []
        for index, old in enumerate(line.sentences):
            number += 1
            after = [old_ones[here][index + 1 :], *old_ones[here + 1 :]]
            new = instead(number, old, [*paragraphs, done], after)
            if new is None:
                done.append(old.text)
                continue
            changes.append({"was": old.text, "now": " ".join(new), "why": problems_of(old)})
            done += new
        if done:
            paragraphs.append(done)
    return paragraphs, changes


def _too_much(sentence: Sentence) -> bool:
    """Whether a text is better off without it."""
    needless = (SAID_TWICE, ANOTHER_GAP, NOT_ASKED, LEADS_NOWHERE)
    return any(habit in sentence.habits for habit in needless)


def _says_nothing_new(sentence: Sentence, rest: _Paragraphs) -> bool:
    """The same, looking at what would go with it. A second gap has names in it that nobody
    needs, and what's said twice can have a number that's new."""
    if SAID_TWICE in sentence.habits:
        return not _loses(sentence, rest)
    return _too_much(sentence)


def _loses(old: Sentence, paragraphs: _Paragraphs) -> bool:
    """Whether a number, a tool or a name of a sentence is gone from the text, although nobody
    doubted it."""
    doubted = " ".join(old.doubts)
    return any(what not in doubted for what in lost(old.text, _joined(paragraphs)))


def _another_first(models: tuple[Model, ...], asked: str) -> tuple[Model, ...]:
    """Whoever couldn't do it goes to the end of the line, wherever it runs. The one that the
    person has picked stays the first."""
    name = asked.split(" on ")[0]
    return tuple(sorted(models, key=lambda model: model.short_name == name and not model.is_own))


# A model that greets and says goodbye although it was asked not to.
_GREETS = re.compile(r"^\s*(?:dear|hi|hello)\b[^,.:!?\n]{0,60}(?:[,.:!]|$)", re.IGNORECASE)
_NUMBERED = re.compile(r"^\s*(?:\d[.)]|[-*\u2022])\s+")
_GOODBYE = re.compile(
    r"^(?:(?:kind|best|warm|many) (?:regards|wishes)\b|(?:yours )?sincerely\b|"
    r"yours (?:truly|faithfully)\b)",
    re.IGNORECASE,
)


def words_for(max_chars: int | None) -> int:
    """How long an answer to ask for, so that it fits."""
    if max_chars is None:
        return ANSWER_WORDS
    # Round numbers look like a wish, and 71 looks like a riddle.
    words = max_chars // CHARS_A_WORD // 5 * 5
    return min(max(words, FEWEST_ANSWER_WORDS), MOST_ANSWER_WORDS)


def _joined(paragraphs: _Paragraphs) -> str:
    return "\n\n".join(" ".join(sentences) for sentences in paragraphs)


def _sentences(count: int) -> str:
    return f"{count} sentence{'' if count == 1 else 's'}"


def _numbered(lines: Iterable[Line]) -> str:
    return "\n".join(f"{number}. {line}" for number, line in enumerate(lines, 1))


def _named(numbers: Sequence[int], lines: Sequence[Line]) -> tuple[Line, ...]:
    known = dict.fromkeys(number for number in numbers if 1 <= number <= len(lines))
    return tuple(lines[number - 1] for number in known)[:MAX_LINES_NAMED]


def _to_fix(sentences: Sequence[Sentence], wrong: Mapping[int, Sequence[str]]) -> str:
    text = [f"{number}. {sentence.text}" for number, sentence in enumerate(sentences, 1)]
    to_fix = [
        "\n".join([f"{number}. {sentences[number - 1].text}", *(f"- {why}" for why in reasons)])
        for number, reasons in wrong.items()
    ]
    return "\n".join(["THE TEXT", *text, "", "SENTENCES TO FIX", *to_fix])


def _what_went(changes: Sequence[Rewrite]) -> str:
    """ "Shortened 2 sentences and left out 1"."""
    shorter = sum(bool(change["now"]) for change in changes)
    gone = len(changes) - shorter
    if not shorter:
        return f"Left out {_sentences(gone)}"
    return f"Shortened {_sentences(shorter)}" + (f" and left out {gone}" if gone else "")


def _to_write_again(found: Review, tried: Mapping[str, str]) -> dict[int, list[str]]:
    """The sentences that something is wrong with, by their numbers."""
    wrong: dict[int, list[str]] = {}
    for number, sentence in enumerate(found.sentences, 1):
        if _badness(sentence):
            wrong[number] = problems_of(sentence)
            if before := tried.get(sentence.text):
                wrong[number].append(f"This was tried already, and it's no better: {before}")
    return wrong


def problems_of(sentence: Sentence) -> list[str]:
    """What's wrong with a sentence, a line for each thing the person hasn't settled."""
    said = list(sentence.doubts) if sentence.in_doubt else []
    if sentence.could_be_plainer:
        said += [str(habit) for habit in sentence.habits]
    return said


def _badness(sentence: Sentence) -> int:
    """A claim that isn't true is worse than a phrase that's worn out."""
    return 3 * len(sentence.doubts) * sentence.in_doubt + len(sentence.habits) * (not sentence.kept)


def _problems(sentences: Iterable[Sentence]) -> int:
    return sum(map(_badness, sentences))


def in_words(found: Review) -> str:
    """ "2 say more than your profile or the ad, and 1 sounds like a machine." """
    doubt, plainer = found.in_doubt, found.could_be_plainer
    said: list[str] = []
    if doubt:
        said.append(f"{doubt} {'says' if doubt == 1 else 'say'} more than your profile or the ad")
    if plainer:
        said.append(f"{plainer} {'sounds' if plainer == 1 else 'sound'} like a machine")
    return f"{', and '.join(said)}." if said else "All of them hold up."
