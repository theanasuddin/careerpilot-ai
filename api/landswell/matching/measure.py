"""How well a way of ranking jobs agrees with someone's own ratings.

Three numbers, because each hides something the others show. The top ten is what people look
at. NDCG also cares about the order in it. The share of pairs in the right order looks at the
whole list, and is 50% for a coin toss.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Literal

Rating = Literal["strong", "possible", "none"]

TOP = 10
_WORTH: Mapping[Rating, int] = {"strong": 3, "possible": 1, "none": 0}


@dataclass(frozen=True)
class Quality:
    # Of its ten best, how many they'd apply to, and how many they'd at least consider.
    top_strong: int
    top_possible: int
    ndcg: float
    right_order: float


def measure(ranked: Sequence[tuple[float, Rating]]) -> Quality:
    """`ranked` holds the score and the rating of each job, best first. The scores are there
    to see ties."""
    ratings: list[Rating] = [rating for _, rating in ranked]
    top = ratings[:TOP]
    return Quality(
        top_strong=top.count("strong"),
        top_possible=top.count("strong") + top.count("possible"),
        ndcg=_ndcg(ratings),
        right_order=_right_order(ranked),
    )


def _ndcg(ratings: Sequence[Rating]) -> float:
    """What the top ten is worth, with more for the first places, next to the best top ten
    these ratings allow."""
    best = _gain(sorted(ratings, key=lambda rating: _WORTH[rating], reverse=True))
    return _gain(ratings) / best if best else 0.0


def _gain(ratings: Sequence[Rating]) -> float:
    return sum(
        _WORTH[rating] / math.log2(place + 1) for place, rating in enumerate(ratings[:TOP], 1)
    )


def _right_order(ranked: Sequence[tuple[float, Rating]]) -> float:
    """Of all pairs of jobs they rated differently, the share where the better one is higher
    up. A tie counts for half."""
    right, pairs = 0.0, 0
    for (one, one_rating), (other, other_rating) in combinations(ranked, 2):
        if one_rating == other_rating:
            continue
        pairs += 1
        if one == other:
            right += 0.5
        elif (one > other) == (_WORTH[one_rating] > _WORTH[other_rating]):
            right += 1
    return right / pairs if pairs else 0.0
