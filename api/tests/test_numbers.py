"""Numbers in digits and in words."""

import pytest

from careerpilot.reading.numbers import changes_in, digits_of, numbers_in, written_in_digits


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("from 2 s to 300 ms", {"2", "300"}),
        ("three hundred milliseconds", {"300"}),
        ("two hundred and fifty users", {"250"}),
        ("One hundred and five pages", {"105"}),
        ("a hundred students and a dozen teachers", {"100", "12"}),
        ("twenty-five services, thirty two teams", {"25", "32"}),
        ("12,000 rows, 12 000 rows, 12k rows and twelve thousand rows", {"12000"}),
        ("1,000,000 rows, or a million", {"1000000"}),
        ("2.5 million, 2,5 million, 2.5M and two and a half million", {"2500000"}),
        ("half a million rows", {"500000"}),
        ("one thousand two hundred and fifty lines", {"1250"}),
        ("two hundred thousand rows", {"200000"}),
        ("in 2024, 300 people in 16 countries", {"2024", "300", "16"}),
        # A version isn't a sum, and 3.10 isn't 3.1.
        ("Python 3.12.1 and 3.10", {"3.12.1", "3.10"}),
        # Nobody counted these.
        ("one of them, and a few hundred or several thousand more", set()),
        ("a million", {"1000000"}),
        ("hundreds of users, tensorflow and onenote", set()),
    ],
)
def test_the_same_number_however_it_is_written(text: str, numbers: set[str]) -> None:
    assert numbers_in(text) == numbers


def test_digits_stay_the_way_they_stand() -> None:
    text = "Cut 12,000 rows to 3 million bytes in 0.5 s, for two teams."
    assert written_in_digits(text) == ["12,000", "3 million", "0.5"]
    assert [digits_of(number) for number in written_in_digits(text)] == ["12000", "3000000", "0.5"]


@pytest.mark.parametrize(
    ("text", "times"),
    [
        ("Cut the search from 2 s to 300 ms with a better index", [6.7]),
        ("It went from five hours to two.", [2.5]),
        ("from two weeks to one hour", [336]),
        ("from about 90 minutes to under 5", [18]),
        ("from an hour to 10 minutes, and from 12 servers to 3", [6, 4]),
        ("Raised it from 40% to 90%", [2.2]),
        ("from 200ms to 20ms", [10]),
        ("from Monday to Friday, and from 0 to 100", []),
    ],
)
def test_how_much_something_changed(text: str, times: list[float]) -> None:
    assert changes_in(text) == pytest.approx(times, abs=0.06)
