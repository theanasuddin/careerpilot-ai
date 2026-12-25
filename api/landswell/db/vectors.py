"""pgvector's `halfvec` for SQLAlchemy.

Two bytes a number instead of four, so 1,400 ads take 2 MB. The pgvector package would do
the same, but it brings NumPy along, which is large for a serverless function.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import ColumnElement, Dialect, Float, SQLColumnExpression
from sqlalchemy.types import UserDefinedType

Vector = Sequence[float]


class HalfVector(UserDefinedType[Vector]):
    cache_ok = True
    # Tells Postgres what the text we send is.
    render_bind_cast = True

    def get_col_spec(self, **_: Any) -> str:
        return "halfvec"

    def bind_processor(self, dialect: Dialect) -> Any:
        return _to_text

    def result_processor(self, dialect: Dialect, coltype: object) -> Any:
        return _from_text


def _to_text(value: Vector | None) -> str | None:
    return None if value is None else f"[{','.join(f'{number:.6g}' for number in value)}]"


def _from_text(value: str | None) -> Vector | None:
    return None if value is None else [float(number) for number in value[1:-1].split(",")]


def similarity(
    one: SQLColumnExpression[Any], other: SQLColumnExpression[Any]
) -> ColumnElement[float]:
    """Cosine similarity: 1 for the same direction, 0 for nothing in common."""
    return 1 - one.op("<=>", return_type=Float())(other)
