"""A signature that someone drew, as shapes of ink. They're sharp at any size, and take only a few
kilobytes."""

from collections.abc import Iterator
from itertools import batched
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# The sheet that people draw on is so many steps wide, and so many centimetres on paper. So a small
# signature stays small, and the pen is as thick as a pen.
STEPS, SHEET = 4000, 6.0
# But it never takes more room than this, in centimetres.
WIDEST, HIGHEST = 5.5, 1.5
# A long name with many flourishes has a third of this.
MOST_NUMBERS = 12_000

type _Steps = Annotated[int, Field(ge=0, le=STEPS)]


class Ink(BaseModel):
    """Every shape goes round one stroke of the pen: x, y, x, y and so on, from the top left."""

    model_config = ConfigDict(frozen=True)

    width: Annotated[int, Field(ge=1, le=STEPS)]
    height: Annotated[int, Field(ge=1, le=STEPS)]
    shapes: Annotated[tuple[tuple[_Steps, ...], ...], Field(min_length=1, max_length=300)]

    @model_validator(mode="after")
    def _is_drawn(self) -> Self:
        if sum(map(len, self.shapes)) > MOST_NUMBERS:
            raise ValueError("That's too much ink for a signature")
        for shape in self.shapes:
            if len(shape) % 2 or len(shape) < 6:
                raise ValueError("A shape needs at least three points")
            if max(shape[::2]) > self.width or max(shape[1::2]) > self.height:
                raise ValueError("Some of the ink is beside the paper")
        return self

    @property
    def step(self) -> float:
        """How much a step is on paper, in centimetres."""
        return min(SHEET / STEPS, WIDEST / self.width, HIGHEST / self.height)

    @property
    def size(self) -> tuple[float, float]:
        """How wide and how high it is on paper, in centimetres."""
        return self.width * self.step, self.height * self.step

    def corners(self) -> Iterator[list[tuple[int, int]]]:
        """Of each shape, as x and y."""
        for shape in self.shapes:
            yield [(x, y) for x, y in batched(shape, 2, strict=True)]
