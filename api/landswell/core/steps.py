"""Telling the steps of a piece of work as they happen, in words for the person who watches."""

import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal, TypedDict

# A "reader" was a second model that said what it made of a letter. A few letters from 26 December
# 2026 still have that step.
StepKind = Literal["read", "plan", "draft", "check", "reader", "fix"]


class Rewrite(TypedDict):
    """Something that was written again. `now` is empty when it was left out."""

    was: str
    now: str
    why: list[str]


@dataclass
class Step:
    kind: StepKind
    # "Checking every sentence", and "Checked 12 sentences" once it's done.
    title: str
    status: Literal["working", "done", "failed"] = "working"
    # What came of it: "2 say more than your profile does".
    found: str | None = None
    changes: list[Rewrite] = field(default_factory=list)
    made_by: str | None = None
    milliseconds: int = 0


type TellSteps = Callable[[Sequence[Step]], Awaitable[None]]


class Steps:
    """The steps so far. `tell` gets all of them after every change."""

    def __init__(self, tell: TellSteps | None = None) -> None:
        self.so_far: list[Step] = []
        self._tell = tell
        self._began = time.monotonic()

    async def begin(self, kind: StepKind, title: str) -> None:
        self._began = time.monotonic()
        self.so_far.append(Step(kind, title))
        await self._say()

    async def done(
        self,
        title: str,
        found: str | None = None,
        *,
        made_by: str | None = None,
        changes: Sequence[Rewrite] = (),
    ) -> None:
        self.so_far[-1].changes = list(changes)
        await self._over("done", title, found, made_by)

    async def failed(self, title: str, found: str) -> None:
        await self._over("failed", title, found, None)

    async def _over(
        self, status: Literal["done", "failed"], title: str, found: str | None, made_by: str | None
    ) -> None:
        step = self.so_far[-1]
        step.status, step.title, step.found, step.made_by = status, title, found, made_by
        step.milliseconds = round((time.monotonic() - self._began) * 1000)
        await self._say()

    async def _say(self) -> None:
        if self._tell:
            await self._tell(self.so_far)
