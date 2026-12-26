"""The agent's model: the first of a few free ones that can take the next question, or the one
that the person has picked.

A run asks several times, and every question repeats all that was said before. A free plan
takes about 8,000 tokens a minute, so a run often starts on one model and ends on another.
They all speak OpenAI's chat format, so the next one carries on where the last one stopped.
"""

import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Any

import httpx2
from agents import Model as SdkModel
from agents import ModelResponse, ModelSettings, OpenAIChatCompletionsModel
from agents.exceptions import ModelBehaviorError, ModelTimeoutError
from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.agent.deadline import Deadline
from landswell.agent.steps import ModelAnswer
from landswell.core.config import Settings
from landswell.llm.providers import (
    REST_AFTER_FAILURE,
    Model,
    ModelError,
    Provider,
    can_ask,
    chat_url,
    key_for,
    refusal,
)
from landswell.llm.router import (
    ROUTES,
    NoModelAvailable,
    call_made,
    estimate_tokens,
    models_at_rest,
)
from landswell.llm.trouble import in_words, trouble_with

log = logging.getLogger(__name__)

# Room for a model to think a little and then call a tool or write the answer.
MAX_OUTPUT, MIN_OUTPUT = 1_800, 700
ANSWER_SECONDS = 60.0
# When every model is busy, wait this long for the first to come back, but no longer.
MAX_WAIT = 30.0
_EACH_MESSAGE = 6
ANSWER_NOW = (
    "(You can't look anything else up. Write the answer now, with what you have, in the form "
    "you were asked for.)"
)


async def _just_wait(seconds: float) -> None:
    await asyncio.sleep(seconds)


async def _go_on() -> bool:
    return False


async def _never_mind(_: str) -> None:
    return None


class RoutedModel(SdkModel):
    """Asks our models in turn, for the Agents SDK."""

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        settings: Settings,
        *,
        user_id: uuid.UUID | None,
        deadline: Deadline,
        before: Callable[[], Awaitable[bool]] = _go_on,
        on_answer: Callable[[ModelAnswer], None] = lambda _: None,
        wait: Callable[[float], Awaitable[None]] = _just_wait,
        on_silence: Callable[[str], Awaitable[None]] = _never_mind,
        models: tuple[Model, ...] | None = None,
        http_client: httpx2.AsyncClient | None = None,
    ) -> None:
        self._sessions = sessions
        self._settings = settings
        self._user_id = user_id
        self._deadline = deadline
        # Called before each question. Says whether it's the last one, which gets no tools.
        self._before = before
        self._on_answer = on_answer
        self._wait = wait
        # Hears why the model that the person has picked doesn't answer. It isn't asked again in
        # this run then.
        self._on_silence = on_silence
        self._models = [
            model for model in models or ROUTES["run_agent"] if can_ask(settings, model)
        ]
        self._http = http_client
        self._clients: dict[Provider, AsyncOpenAI] = {}
        # How many tokens a question really had for each that we guessed.
        self._ratio = 1.0

    @property
    def asks_own(self) -> bool:
        """Whether the person's own account answers. Then nobody else goes short."""
        return any(model.is_own for model in self._models)

    async def close(self) -> None:
        for client in self._clients.values():
            await client.close()
        self._clients.clear()

    async def get_response(
        self,
        system_instructions: str | None,
        input: Any,
        model_settings: ModelSettings,
        tools: list[Any],
        output_schema: Any,
        handoffs: list[Any],
        tracing: Any,
        *,
        previous_response_id: str | None = None,
        conversation_id: str | None = None,
        prompt: Any = None,
    ) -> ModelResponse:
        if not self._models:
            raise NoModelAvailable(configured=False)
        last = await self._before()
        if last:
            before = input if isinstance(input, list) else [{"role": "user", "content": input}]
            input = [*before, {"role": "user", "content": ANSWER_NOW}]
        guess = _size(system_instructions, input, tools)
        question = (system_instructions, input, tools, tracing, last)
        failed: set[Model] = set()
        while True:
            async with self._sessions() as session:
                resting = await models_at_rest(session, self._user_id)
            back: list[datetime] = []
            for model in list(self._models):
                if not self._deadline.left:
                    raise TimeoutError
                room = min(MAX_OUTPUT, model.answer_limit or MAX_OUTPUT)
                if model.request_limit is not None:
                    room = min(room, model.request_limit - round(guess * self._ratio))
                if model in failed or room < MIN_OUTPUT:
                    continue
                if until := resting.get((model.provider, model.name)):
                    if model.is_own:
                        await self._without(model, in_words(model.title, "busy"))
                        continue
                    back.append(until)
                    continue
                try:
                    return await self._ask(model, room, guess, *question)
                except ModelError as exc:
                    if model.is_own and (exc.status != "bad_answer" or exc.not_accepted):
                        why = trouble_with(exc.status, str(exc))
                        await self._without(model, in_words(model.title, why))
                    elif exc.status == "rate_limited" and exc.retry_at:
                        back.append(exc.retry_at)
                    else:
                        # What went wrong once would go wrong again.
                        failed.add(model)
            soonest = min(back, default=None)
            wait = (soonest - datetime.now(UTC)).total_seconds() + 0.5 if soonest else 0.0
            if soonest is None or wait > min(MAX_WAIT, self._deadline.left):
                raise NoModelAvailable(configured=True, retry_at=soonest)
            await self._wait(max(wait, 0.5))

    async def _without(self, model: Model, why: str) -> None:
        """Go on with the others, and say so."""
        self._models.remove(model)
        await self._on_silence(why)

    def stream_response(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        raise NotImplementedError("A run shows its steps, not the words as they come")

    async def _ask(
        self,
        model: Model,
        room: int,
        guess: int,
        system_instructions: str | None,
        input: Any,
        tools: list[Any],
        tracing: Any,
        last: bool,
    ) -> ModelResponse:
        """One question to one model, with a row in the log of model calls."""
        started = time.monotonic()
        response: ModelResponse | None = None
        failure: ModelError | None = None
        if model.provider == "cloudflare":
            input = _with_text(input)
        try:
            response = await self._chat(model).get_response(
                system_instructions, input, self._options(model, room, last), tools, None, [],
                tracing,
            )  # fmt: skip
            _with_own_ids(response, input)
            names = set() if last else {tool.name for tool in tools}
            if response.usage.output_tokens >= room + model.thinks:
                failure = ModelError("bad_answer", "The answer was cut off")
            elif wrong := _wrong_with(response, names):
                failure = ModelError("bad_answer", wrong)
        except APIStatusError as exc:
            failure = refusal(model.provider, exc.response)
        except (APITimeoutError, ModelTimeoutError):
            rest = datetime.now(UTC) + REST_AFTER_FAILURE
            failure = ModelError("timeout", "No answer in time", retry_at=rest)
        except (APIConnectionError, httpx2.HTTPError) as exc:
            rest = datetime.now(UTC) + REST_AFTER_FAILURE
            failure = ModelError("unavailable", type(exc).__name__, retry_at=rest)
        except ModelBehaviorError as exc:
            failure = ModelError("bad_answer", exc.message)
        usage = response.usage if response else None
        async with self._sessions() as session:
            session.add(
                call_made(
                    "run_agent",
                    model,
                    started,
                    user_id=self._user_id,
                    failure=failure,
                    input_tokens=usage.input_tokens if usage else 0,
                    output_tokens=usage.output_tokens if usage else 0,
                )
            )
            await session.commit()
        if failure is not None:
            log.warning("run_agent: %s gave no answer (%s)", model.label, failure.status)
            raise failure
        assert response is not None and usage is not None
        if usage.input_tokens:
            self._ratio = min(max(usage.input_tokens / guess, 0.5), 1.2)
        self._on_answer(
            ModelAnswer(
                model=model.label,
                input_tokens=usage.input_tokens,
                cached_tokens=usage.input_tokens_details.cached_tokens or 0,
                output_tokens=usage.output_tokens,
                milliseconds=round((time.monotonic() - started) * 1000),
            )
        )
        return response

    def _chat(self, model: Model) -> OpenAIChatCompletionsModel:
        client = self._clients.get(model.provider)
        if client is None:
            client = self._clients[model.provider] = AsyncOpenAI(
                base_url=chat_url(self._settings, model.provider),
                api_key=key_for(self._settings, model.provider, model.key),
                max_retries=0,
                http_client=self._http,
            )
        return OpenAIChatCompletionsModel(model.name, client)

    def _options(self, model: Model, room: int, last: bool) -> ModelSettings:
        limit = "max_completion_tokens" if model.provider == "groq" else "max_tokens"
        return ModelSettings(
            temperature=0 if model.warm else None,
            # The tools stay in the question, so the provider still knows how it begins.
            tool_choice="none" if last else None,
            parallel_tool_calls=False,
            timeout=max(min(ANSWER_SECONDS, self._deadline.left), 1.0),
            extra_body={**model.options, limit: room + model.thinks},
        )


def _with_text(input: Any) -> Any:
    """Cloudflare wants a text in every message, also in one that only calls a tool."""
    if not isinstance(input, list):
        return input
    messages: list[Any] = []
    for item in input:
        if item.get("type") == "function_call":
            empty = {"type": "output_text", "text": "", "annotations": []}
            messages.append(
                {
                    "type": "message",
                    "id": f"text_{item['call_id']}",
                    "role": "assistant",
                    "status": "completed",
                    "content": [empty],
                }
            )
        messages.append(item)
    return messages


def _with_own_ids(response: ModelResponse, input: Any) -> None:
    """Some models call every call "call_0". The SDK goes by these IDs, so each needs its own."""
    used = {item.get("call_id") for item in input} if isinstance(input, list) else set()
    for item in response.output:
        if isinstance(item, ResponseFunctionToolCall):
            if item.call_id in used:
                item.call_id = f"call_{uuid.uuid4().hex[:16]}"
            used.add(item.call_id)


def _size(system: str | None, input: Any, tools: Sequence[Any]) -> int:
    """About how many tokens a question has, on the high side."""
    texts = [system or ""]
    for tool in tools:
        texts += [tool.name, tool.description, json.dumps(tool.params_json_schema)]
    messages = input if isinstance(input, list) else [{"content": input}]
    for message in messages:
        for part in ("content", "arguments", "output"):
            if value := message.get(part):
                texts.append(value if isinstance(value, str) else json.dumps(value))
    return estimate_tokens("".join(texts)) + _EACH_MESSAGE * (len(messages) + len(tools))


def _wrong_with(response: ModelResponse, tools: set[str]) -> str | None:
    """What makes an answer useless, so that another model gets the question."""
    calls = [item for item in response.output if isinstance(item, ResponseFunctionToolCall)]
    for call in calls:
        if call.name not in tools:
            return f"It called {call.name[:60]!r}, which isn't one of the tools"
        try:
            sent = json.loads(call.arguments or "{}")
        except ValueError:
            sent = None
        if not isinstance(sent, dict):
            return f"It called {call.name} with something that isn't a JSON object"
    said = "".join(
        getattr(part, "text", "")
        for item in response.output
        if isinstance(item, ResponseOutputMessage)
        for part in item.content
    )
    return None if calls or said.strip() else "It said nothing"
