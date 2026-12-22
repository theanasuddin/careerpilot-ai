"""Work that takes a while, for the request that started it."""

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Self

import anyio

type Tell = Callable[[], None]


class Live:
    """A piece of work, and word of every change in it.

    Whoever leaves this block waits until the work is over. A serverless function stops with
    its last request, and someone who closes the page still wants the result later.
    """

    def __init__(self, on: uuid.UUID, work: Callable[[Tell], Awaitable[None]]) -> None:
        # The ID of what it works on.
        self.id = on
        self._work = work
        self._changed = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> Self:
        async def run() -> None:
            await self._work(self._changed.set)

        self._task = asyncio.create_task(run())
        self._task.add_done_callback(lambda _: self._changed.set())
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self._task is not None
        with anyio.CancelScope(shield=True):
            await self._task

    async def changes(self) -> AsyncIterator[None]:
        """Once now, and then whenever something changed, up to the last change."""
        assert self._task is not None
        while True:
            over = self._task.done()
            self._changed.clear()
            yield
            if over:
                return
            await self._changed.wait()
