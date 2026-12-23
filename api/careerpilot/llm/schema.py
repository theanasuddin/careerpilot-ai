"""JSON schemas in the subset that providers can enforce, and reading what comes back."""

import json
import re
from typing import Any

from pydantic import BaseModel, ValidationError

# Providers reject these or ignore them. Pydantic checks them again on the answer anyway.
_KEPT = {"type", "properties", "items", "enum", "anyOf", "$ref", "description"}
_THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)


def strict_schema(answer: type[BaseModel]) -> dict[str, Any]:
    """The model's JSON schema with every property required and nothing extra allowed.

    Optional fields become "type or null", so a model has to say null rather than leave a
    field out.
    """
    raw = answer.model_json_schema()
    schema = _strict(raw)
    if definitions := raw.get("$defs"):
        schema["$defs"] = {name: _strict(node) for name, node in definitions.items()}
    return schema


def _strict(node: dict[str, Any]) -> dict[str, Any]:
    kept = {key: value for key, value in node.items() if key in _KEPT}
    if "properties" in kept:
        kept["properties"] = {name: _strict(child) for name, child in kept["properties"].items()}
        kept["required"] = list(kept["properties"])
        kept["additionalProperties"] = False
    if "items" in kept:
        kept["items"] = _strict(kept["items"])
    if "anyOf" in kept:
        options = [_strict(option) for option in kept["anyOf"]]
        types = [option.get("type") for option in options]
        if all(set(option) == {"type"} for option in options):
            del kept["anyOf"]
            kept["type"] = types
        else:
            kept["anyOf"] = options
    return kept


def read_text(text: str) -> str:
    """A reply in plain text. Raises ValueError when there's nothing in it."""
    if not (said := _THINKING.sub("", text).strip()):
        raise ValueError("The reply is empty")
    return said


def read_answer[T: BaseModel](text: str, answer: type[T]) -> T:
    """Parse a model's reply. Raises ValueError when it isn't the JSON we asked for."""
    text = _THINKING.sub("", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The reply has no JSON object")
    try:
        return answer.model_validate(json.loads(text[start : end + 1]))
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise ValueError(f"{where}: {first['msg']}") from None
