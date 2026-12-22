"""The steps of a run, as the person watches them.

Each tool says what it's about to do before it does it, and what came of it after. The words
come from the tool, not from the model, so they say what really happened.
"""

import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Literal

from careerpilot.llm.plain import has_link, tidy_line

# "approved" lasts only until the tool gets to work.
StepStatus = Literal["working", "waiting", "approved", "done", "declined", "failed"]


@dataclass(frozen=True)
class ModelAnswer:
    """What one question to a model took."""

    model: str
    input_tokens: int
    # How many of those the provider had already seen, and didn't count again.
    cached_tokens: int
    output_tokens: int
    milliseconds: int


@dataclass
class Step:
    position: int
    # The tool's name, or "wait" when every model is busy.
    kind: str
    # "Looking for backend jobs in Tampere", and "Looked for ..." once it's done.
    title: str
    # The agent's own reason, in a few words.
    why: str | None = None
    # "14 jobs, 3 of them strong matches"
    found: str | None = None
    jobs: list[int] = field(default_factory=list)
    status: StepStatus = "working"
    # What it cost to decide on this step, and how long the tool took.
    asked: ModelAnswer | None = None
    milliseconds: int = 0
    # What a step that needs a yes would do, and the SDK's name for the call.
    proposal: dict[str, Any] | None = None
    call_id: str | None = None
    # What the person said with their yes or no.
    comment: str | None = None


type Listener = Callable[[Step], Awaitable[None]]


async def _nobody(_: Step) -> None:
    return None


class Steps:
    """What a run has done so far. `listener` hears of every new step and every change."""

    def __init__(
        self,
        listener: Listener = _nobody,
        *,
        earlier: Iterable[Step] = (),
        questions: int = 0,
        tokens: int = 0,
    ) -> None:
        # A run that waited for the person goes on with the steps it had, and with what it
        # had asked and used by then.
        self.all: list[Step] = list(earlier)
        self._before = questions, tokens
        self.answers: list[ModelAnswer] = []
        self._listener = listener
        self._not_shown: ModelAnswer | None = None

    def answered(self, answer: ModelAnswer) -> None:
        """A model decided on the next step."""
        self.answers.append(answer)
        self._not_shown = answer

    @property
    def questions(self) -> int:
        """How many questions to a model the whole run took so far."""
        return self._before[0] + len(self.answers)

    @property
    def tokens(self) -> int:
        used = sum(answer.input_tokens + answer.output_tokens for answer in self.answers)
        return self._before[1] + used

    def of_call(self, call_id: str) -> Step | None:
        return next((step for step in self.all if step.call_id == call_id), None)

    async def add(self, kind: str, title: str, why: str | None = None, **values: Any) -> Step:
        why = tidy_line(why or "", 140)
        step = Step(
            len(self.all) + 1, kind, title, why=why if why and not has_link(why) else None,
            asked=self._not_shown, **values,
        )  # fmt: skip
        # Two tools called at once came from one answer. Count it once.
        self._not_shown = None
        self.all.append(step)
        await self._listener(step)
        return step

    async def changed(self, step: Step) -> None:
        await self._listener(step)

    @asynccontextmanager
    async def working(
        self,
        kind: str,
        doing: str,
        done: str,
        why: str | None = None,
        *,
        approved: Step | None = None,
    ) -> AsyncIterator[Step]:
        """A step that takes a moment. The body fills in what came of it, and may say itself
        that it failed. A step the person has `approved` is there already."""
        if approved is None:
            step = await self.add(kind, doing, why)
        else:
            step = approved
            step.status, step.title = "working", doing
            await self.changed(step)
        started = time.monotonic()
        try:
            yield step
        except BaseException:
            step.status = "failed"
            raise
        else:
            if step.status == "working":
                step.status, step.title = "done", done
        finally:
            step.milliseconds = round((time.monotonic() - started) * 1000)
            await self.changed(step)
