"""The providers we use, how to ask each for JSON or text, and how to get vectors.

They all speak OpenAI's chat format. Two are free and shared by everyone, and they differ in how
they limit that: Groq counts requests and tokens per minute and per day for each model,
Cloudflare gives the account 10,000 "neurons" a day. Vectors come from Cloudflare. The third is
OpenRouter, where people can bring an account of their own (see `landswell.llm.own`).
"""

import base64
import json
import re
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol

import httpx
from pydantic import SecretStr

from landswell.core.config import Settings

Provider = Literal["groq", "cloudflare", "openrouter"]
CallStatus = Literal[
    "ok", "rate_limited", "too_large", "refused", "unavailable", "timeout", "bad_answer"
]

PROVIDER_NAMES: dict[Provider, str] = {
    "groq": "Groq",
    "cloudflare": "Cloudflare",
    "openrouter": "OpenRouter",
}
TIMEOUT = httpx.Timeout(100.0, connect=10.0)
# How long to leave a model alone after it failed to answer.
REST_AFTER_FAILURE = timedelta(minutes=2)


@dataclass(frozen=True)
class Model:
    provider: Provider
    name: str
    # The largest request, prompt and answer together, that the free plan takes at once.
    request_limit: int | None = None
    options: dict[str, Any] = field(default_factory=dict, hash=False)
    # The longest answer it gives within a minute.
    answer_limit: int | None = None
    # The room it takes to think before it answers. With less, there's no use in asking.
    needs: int = 0
    # What the free plan allows in 24 hours, where that's counted for each model.
    questions_a_day: int | None = None
    tokens_a_day: int | None = None
    # How many pictures it looks at in one question.
    pictures: int = 0
    # What people call it: "Qwen 3.8 27B".
    title: str = ""
    # Room to think, on top of the room for the answer.
    thinks: int = 0
    # Whether it takes a temperature. Some of those that think don't.
    warm: bool = True
    # The key to someone's own account, for a model that they pay for themselves.
    key: SecretStr | None = field(default=None, repr=False, compare=False)

    @property
    def is_own(self) -> bool:
        return self.key is not None

    @property
    def short_name(self) -> str:
        """Without the maker: "gpt-oss-120b"."""
        return self.name.rsplit("/", 1)[-1]

    @property
    def label(self) -> str:
        """As shown to people: "gpt-oss-120b on Groq"."""
        return f"{self.short_name} on {PROVIDER_NAMES[self.provider]}"


# Groq's free plan takes 8,000 tokens a minute per model. We leave some room because our
# token count is an estimate.
_GROQ_LIMIT = 7_800
_QUICK_THINKING = {"reasoning_effort": "low"}


def _on_groq(name: str, title: str, options: dict[str, Any], **more: Any) -> Model:
    return Model(
        "groq", name, _GROQ_LIMIT, options, title=title,
        questions_a_day=100, tokens_a_day=200_000, **more,
    )  # fmt: skip


_SILENT_THINKING = {**_QUICK_THINKING, "include_reasoning": False}
_GPT_OSS_120B, _QWEN = "gpt-oss-120b", "Qwen 3.8 27B"
GROQ_GPT_OSS_120B = _on_groq("openai/gpt-oss-120b", _GPT_OSS_120B, _SILENT_THINKING)
GROQ_GPT_OSS_20B = _on_groq("openai/gpt-oss-20b", "gpt-oss-20b", _SILENT_THINKING)
GROQ_QWEN = _on_groq(
    "qwen/qwen3.8-27b", _QWEN, {"reasoning_effort": "none"}, answer_limit=1_000, pictures=3
)
CLOUDFLARE_GPT_OSS_120B = Model(
    "cloudflare", "@cf/openai/gpt-oss-120b", None, _QUICK_THINKING, title=_GPT_OSS_120B
)
# The same model as at Groq. It costs ten times as much of the day's neurons as Gemma.
CLOUDFLARE_QWEN = Model(
    "cloudflare",
    "@cf/qwen/qwen3.8-27b",
    None,
    {"reasoning_effort": "low", "chat_template_kwargs": {"enable_thinking": False}},
    title=_QWEN,
)
# Gemma thinks out loud unless it's told not to, and then runs out of room for the answer.
CLOUDFLARE_GEMMA = Model(
    "cloudflare",
    "@cf/google/gemma-4-26b-a4b-it",
    None,
    {"chat_template_kwargs": {"enable_thinking": False}},
    pictures=12,
    title="Gemma 4 26B",
)
# These write down what someone says. Groq's free plan takes two hours of it a day from each.
GROQ_WHISPER = Model("groq", "whisper-large-v3")
GROQ_WHISPER_TURBO = Model("groq", "whisper-large-v3-turbo")
CLOUDFLARE_WHISPER = Model("cloudflare", "@cf/openai/whisper-large-v3-turbo")
# What a picture costs at most, counted as text. Groq takes that much for a large one.
PICTURE_TOKENS = 2_100


@dataclass(frozen=True)
class Picture:
    # "image/jpeg"
    mime_type: str
    data: bytes = field(repr=False)

    def as_url(self) -> str:
        return f"data:{self.mime_type};base64,{base64.b64encode(self.data).decode()}"


@dataclass(frozen=True)
class Recording:
    # "answer.webm". Groq goes by the ending.
    name: str
    mime_type: str
    data: bytes = field(repr=False)


@dataclass(frozen=True)
class Reply:
    text: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class Passage:
    """A stretch of a recording, and how sure a model is that it heard anyone at all."""

    text: str
    # From 0 to 1.
    silence: float = 0.0
    # Below -1 it's mostly guessing.
    certainty: float = 0.0


@dataclass(frozen=True)
class Heard:
    passages: tuple[Passage, ...]
    # How long the recording is.
    seconds: float = 0.0


class ModelError(Exception):
    """A model gave no usable answer. The message goes to our log, not to people."""

    def __init__(
        self,
        status: CallStatus,
        message: str,
        *,
        retry_at: datetime | None = None,
        not_accepted: bool = False,
    ) -> None:
        super().__init__(message)
        self.status: CallStatus = status
        self.retry_at = retry_at
        # The provider turned the request down before asking the model.
        self.not_accepted = not_accepted


def is_configured(settings: Settings, provider: Provider) -> bool:
    """Whether everyone can ask a provider. At OpenRouter only people have accounts."""
    if provider == "groq":
        return settings.groq_api_key is not None
    if provider == "cloudflare":
        return bool(settings.cloudflare_api_token and settings.cloudflare_account_id)
    return False


def can_ask(settings: Settings, model: Model) -> bool:
    return model.is_own or is_configured(settings, model.provider)


async def complete(
    client: httpx.AsyncClient,
    settings: Settings,
    model: Model,
    *,
    system: str,
    user: str,
    schema: dict[str, Any] | None,
    max_output: int,
    temperature: float = 0,
    pictures: Sequence[Picture] = (),
) -> Reply:
    """One question to one model, to answer in JSON or, without a schema, in plain text.
    Raises ModelError when there's no answer."""
    max_output = min(max_output, model.answer_limit or max_output) + model.thinks
    asked: Any = user
    if pictures:
        shown = [{"type": "image_url", "image_url": {"url": each.as_url()}} for each in pictures]
        asked = [*shown, {"type": "text", "text": user}]
    messages = [{"role": "system", "content": system}, {"role": "user", "content": asked}]
    body: dict[str, Any] = {"model": model.name, "messages": messages, **model.options}
    if model.warm:
        body["temperature"] = temperature
    body["max_completion_tokens" if model.provider == "groq" else "max_tokens"] = max_output
    if schema is None:
        return await _send(client, settings, model, body)
    shape = {"name": "answer", "strict": True, "schema": schema}
    as_json = {"response_format": {"type": "json_schema", "json_schema": shape}}
    if model.provider == "groq":
        return await _send(client, settings, model, body | as_json)
    if model.provider == "openrouter":
        # Of the companies that have the model, only those that can keep to a schema.
        as_json["provider"] = {**body.get("provider", {}), "require_parameters": True}

    # The others don't enforce schemas on every model, so the schema goes in the prompt too,
    # and a request they won't take is sent again without JSON mode.
    messages[0]["content"] += (
        "\n\nAnswer with one JSON object and nothing else. It must match this JSON schema:\n"
        + json.dumps(schema, separators=(",", ":"))
    )
    try:
        return await _send(client, settings, model, body | as_json)
    except ModelError as exc:
        if not exc.not_accepted:
            raise
        return await _send(client, settings, model, body)


@dataclass(frozen=True)
class Embedder:
    """A model that turns text into a vector. Texts about the same thing get close vectors."""

    name: str
    # The field of the request that takes the texts, and what else to send.
    takes: str
    options: dict[str, Any] = field(default_factory=dict, hash=False)
    # How the model wants to be told that a text is a document or a search.
    document: str = "{title}\n{text}"
    search: str = "{text}"

    @property
    def label(self) -> str:
        return f"{self.name.rsplit('/', 1)[-1]} on {PROVIDER_NAMES['cloudflare']}"


EMBEDDINGGEMMA = Embedder(
    "@cf/google/embeddinggemma-2",
    "input",
    document="title: {title} | text: {text}",
    search="task: search result | query: {text}",
)
BGE_M3 = Embedder("@cf/baai/bge-m3", "text", {"truncate_inputs": True})


@dataclass(frozen=True)
class Embeddings:
    vectors: list[list[float]]
    input_tokens: int


async def embed(
    client: httpx.AsyncClient, settings: Settings, model: Embedder, texts: list[str]
) -> Embeddings:
    """A vector for each text, in the same order. Raises ModelError when there are none."""
    url = f"{_cloudflare(settings)}/ai/run/{model.name}"
    payload = await _post(
        client, settings, "cloudflare", url, {model.takes: texts, **model.options}
    )
    try:
        # Cloudflare's own envelope. Inside it, some models follow OpenAI's format.
        result = payload.get("result") or payload
        rows = [row["embedding"] if isinstance(row, dict) else row for row in result["data"]]
        vectors = [[float(number) for number in row] for row in rows]
        tokens = int((result.get("usage") or {}).get("prompt_tokens") or 0)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ModelError("bad_answer", "The response has no vectors") from exc
    if len(vectors) != len(texts) or not all(any(vector) for vector in vectors):
        raise ModelError("bad_answer", f"{len(vectors)} vectors for {len(texts)} texts")
    return Embeddings(vectors, tokens)


async def transcribe(
    client: httpx.AsyncClient,
    settings: Settings,
    model: Model,
    recording: Recording,
    *,
    language: str,
    hint: str,
) -> Heard:
    """What someone says in a recording. The `hint` has the names that may come up, in a sentence
    of the kind they'd say. Raises ModelError when there's no answer."""
    if model.provider == "groq":
        payload = await _post(
            client, settings, "groq", f"{settings.groq_url}/audio/transcriptions",
            data={
                "model": model.name, "language": language, "prompt": hint, "temperature": "0",
                "response_format": "verbose_json",
            },
            files={"file": (recording.name, recording.data, recording.mime_type)},
        )  # fmt: skip
        found, about = payload, payload
    else:
        body = {
            "audio": base64.b64encode(recording.data).decode(),
            "language": language,
            "initial_prompt": hint,
            "vad_filter": True,
        }
        url = f"{_cloudflare(settings)}/ai/run/{model.name}"
        payload = await _post(client, settings, "cloudflare", url, body)
        found = payload.get("result") or payload
        about = found.get("transcription_info") or {}
    try:
        passages = tuple(
            Passage(
                str(each["text"]).strip(),
                float(each.get("no_speech_prob") or 0),
                float(each.get("avg_logprob") or 0),
            )
            for each in found.get("segments") or [{"text": found["text"]}]
        )
        return Heard(passages, float(about.get("duration") or 0))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ModelError("bad_answer", "The response has no text") from exc


def _cloudflare(settings: Settings) -> str:
    return f"{settings.cloudflare_url}/accounts/{settings.cloudflare_account_id}"


def key_for(settings: Settings, provider: Provider, own: SecretStr | None = None) -> str:
    """`own` is the key to someone's own account."""
    key = own or (settings.groq_api_key if provider == "groq" else settings.cloudflare_api_token)
    assert key is not None
    return key.get_secret_value()


def chat_url(settings: Settings, provider: Provider) -> str:
    """Where a provider speaks OpenAI's chat format."""
    if provider == "openrouter":
        return settings.openrouter_url
    return settings.groq_url if provider == "groq" else f"{_cloudflare(settings)}/ai/v1"


async def _send(
    client: httpx.AsyncClient, settings: Settings, model: Model, body: dict[str, Any]
) -> Reply:
    url = f"{chat_url(settings, model.provider)}/chat/completions"
    payload = await _post(client, settings, model.provider, url, body, own=model.key)
    try:
        choice = payload["choices"][0]
        content = choice["message"].get("content") or ""
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ModelError("bad_answer", "The response has no message") from exc
    if choice.get("finish_reason") == "length":
        raise ModelError("bad_answer", "The answer was cut off")
    if choice.get("finish_reason") == "error":
        raise ModelError("unavailable", "It broke off", retry_at=_after_a_failure())
    usage = payload.get("usage") or {}
    return Reply(
        text=content if isinstance(content, str) else json.dumps(content),
        input_tokens=int(usage.get("prompt_tokens") or 0),
        output_tokens=int(usage.get("completion_tokens") or 0),
    )


async def _post(
    client: httpx.AsyncClient,
    settings: Settings,
    provider: Provider,
    url: str,
    body: dict[str, Any] | None = None,
    own: SecretStr | None = None,
    **form: Any,
) -> dict[str, Any]:
    """`form` has the `data` and the `files` of a request that isn't in JSON."""
    rest = _after_a_failure()
    headers = {"Authorization": f"Bearer {key_for(settings, provider, own)}"}
    try:
        response = await client.post(url, json=body, headers=headers, **form)
    except httpx.TimeoutException as exc:
        raise ModelError("timeout", "No answer in time", retry_at=rest) from exc
    except httpx.HTTPError as exc:
        raise ModelError("unavailable", type(exc).__name__, retry_at=rest) from exc
    if response.status_code != 200:
        raise refusal(provider, response)
    try:
        payload = response.json()
    except ValueError as exc:
        raise ModelError("bad_answer", "The response isn't JSON") from exc
    if not isinstance(payload, dict):
        raise ModelError("bad_answer", "The response isn't an object")
    if provider == "openrouter" and isinstance(error := payload.get("error"), dict):
        # What went wrong after it had begun to answer comes with a 200.
        raise _refused(provider, _number(error.get("code")), response)
    return payload


def _after_a_failure() -> datetime:
    return datetime.now(UTC) + REST_AFTER_FAILURE


def _number(code: object) -> int:
    return code if isinstance(code, int) else 0


class Response(Protocol):
    """An HTTP response, from httpx or from the client that OpenAI's library uses."""

    @property
    def status_code(self) -> int: ...
    @property
    def headers(self) -> Mapping[str, str]: ...
    @property
    def text(self) -> str: ...
    def json(self) -> Any: ...


def refusal(provider: Provider, response: Response) -> ModelError:
    """Why a provider didn't answer, and when to ask it again."""
    return _refused(provider, response.status_code, response)


def _refused(provider: Provider, status: int, response: Response) -> ModelError:
    detail = f"{status}: {_error_text(response)}"[:500]
    now = datetime.now(UTC)
    if status == 413 or (status == 429 and "request too large" in detail.lower()):
        # It wouldn't fit in a minute later either.
        return ModelError("too_large", detail)
    if status == 429:
        return ModelError("rate_limited", detail, retry_at=_retry_at(provider, response, now))
    if provider == "openrouter" and status in (401, 402, 403, 404):
        # No credit, a key they've deleted, or nobody who has the model and keeps nothing. They
        # may put it right any moment, and asking costs nothing. Without a schema, someone else
        # may have the model.
        return ModelError("refused", detail, not_accepted=status == 404)
    if status in (401, 403, 404, 410):
        # A wrong key, a model that was retired or one the plan doesn't cover. Asking again
        # soon won't help, so leave it for an hour.
        return ModelError("refused", detail, retry_at=now + timedelta(hours=1))
    if status in (400, 422):
        return ModelError("bad_answer", detail, not_accepted=True)
    return ModelError("unavailable", detail, retry_at=now + REST_AFTER_FAILURE)


def _error_text(response: Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:200]
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        # Groq adds "failed_generation", which can hold parts of a CV. Leave it out.
        return " ".join(str(error[key]) for key in ("code", "message") if error.get(key))
    errors = payload.get("errors") if isinstance(payload, dict) else None
    if isinstance(errors, list) and errors and isinstance(errors[0], dict):
        return " ".join(str(errors[0][key]) for key in ("code", "message") if errors[0].get(key))
    return "no details"


# What Cloudflare says when the day's allowance is used up. The code is 3036 in its docs and 4006
# in its answers.
_USED_UP = re.compile(r"^(?:3036|4006)\b|daily free allocation", re.I)


def _retry_at(provider: Provider, response: Response, now: datetime) -> datetime:
    if provider == "cloudflare" and _USED_UP.search(_error_text(response)):
        # The daily allowance starts again at midnight UTC.
        return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        seconds = float(response.headers.get("retry-after", ""))
    except ValueError:
        seconds = 60.0
        with suppress(ValueError):
            # OpenRouter says when, in milliseconds since 1970.
            free_at = float(response.headers.get("x-ratelimit-reset", ""))
            seconds = free_at / 1000 - now.timestamp()
    return now + timedelta(seconds=min(max(seconds, 1.0), 86_400.0))
