"""The numbers that say how well a ranking agrees with someone's ratings."""

import pytest

from careerpilot.matching.measure import Rating, measure

LETTERS: dict[str, Rating] = {"s": "strong", "p": "possible", "n": "none"}


def ranked(ratings: str) -> list[tuple[float, Rating]]:
    """Jobs in this order, each with a lower score than the one before."""
    return [(100 - place, LETTERS[letter]) for place, letter in enumerate(ratings)]


def test_a_perfect_order() -> None:
    found = measure(ranked("ssssssppppppnnnnnn"))

    assert (found.top_strong, found.top_possible) == (6, 10)
    assert found.ndcg == pytest.approx(1)
    assert found.right_order == 1


def test_the_worst_order() -> None:
    found = measure(ranked("nnnnnnnnnnnnppppppssssss"))

    assert (found.top_strong, found.top_possible) == (0, 0)
    assert found.ndcg == 0
    assert found.right_order == 0


def test_the_first_places_count_more() -> None:
    first, third = measure(ranked("snnn")), measure(ranked("nnsn"))

    assert first.ndcg == 1
    assert third.ndcg == pytest.approx(0.5)
    assert (first.right_order, third.right_order) == (1, pytest.approx(1 / 3))


def test_ties_are_half_right() -> None:
    assert measure([(80, "strong"), (80, "none")]).right_order == 0.5


def test_without_a_difference_there_is_nothing_to_measure() -> None:
    found = measure(ranked("nn"))

    assert (found.ndcg, found.right_order) == (0, 0)
