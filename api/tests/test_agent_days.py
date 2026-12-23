"""The day someone applied, in their own words."""

from datetime import date

import pytest

from careerpilot.agent.days import applied_when

WEDNESDAY = date(2026, 12, 23)


@pytest.mark.parametrize(
    ("said", "day"),
    [
        ("I applied to the container images job yesterday", (12, 22)),
        ("Yesterday I finally applied to Wolt.", (12, 22)),
        ("I submitted it this morning", (12, 23)),
        ("I've applied to Netlight a week ago", (12, 16)),
        ("I applied to Wolt and Supabase two days ago and have an interview on Monday", (12, 21)),
        ("I applied on Monday", (12, 21)),
        # Said on a Wednesday, that's last week's.
        ("I applied on Wednesday", (12, 16)),
        ("I sent my application to Oura on 12 December", (12, 12)),
        ("I applied 3.12.", (12, 3)),
        ("I have an interview on Friday. I applied yesterday.", (12, 22)),
        ("On Tuesday they called. I applied today.", (12, 23)),
        ("I applied to Wolt", None),
        # Two days, so it's not for us to say which is which.
        ("I applied to Wolt last Friday, and to Oura today", None),
        ("They want to see me on 5 January", None),
        ("Which jobs were listed this week?", None),
    ],
)
def test_the_day_they_applied(said: str, day: tuple[int, int] | None) -> None:
    assert applied_when([said], WEDNESDAY) == (day and date(2026, *day))


def test_the_year_goes_without_saying() -> None:
    assert applied_when(["I applied on 12 December"], date(2027, 1, 4)) == date(2026, 12, 12)
    # What they said first counts, and a later word only when the first has no day in it.
    said = ["I applied to Wolt", "Oh, I applied on 3 December"]
    assert applied_when(said, WEDNESDAY) == date(2026, 12, 3)
