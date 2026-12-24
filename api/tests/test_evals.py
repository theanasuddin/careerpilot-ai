"""The report about the evals. CI runs the evals themselves, with `python -m evals --check`."""

from dataclasses import replace

import pytest

from evals.ads import read_ads
from evals.report import Measure, Share, about_ads, filled_in, too_low


def test_almost_all_is_not_all() -> None:
    assert str(Share(347, 348)) == "347 of 348 (99%)"
    assert str(Share(348, 348)) == "348 of 348 (100%)"


def test_a_number_under_its_limit_is_named() -> None:
    fine = Measure("Fine", Share(97, 100), first=Share(1, 2), least=97)
    low = Measure("Low", Share(966, 1000), first=Share(1, 2), least=97)
    assert too_low([fine, low]) == ["Low: 966 of 1000 (96%), and it should be at least 97%."]


def test_what_the_rules_get_wrong_is_in_the_report() -> None:
    ad = next(ad for ad in read_ads() if not ad.wrong() and ad.expected["years"])
    [years] = ad.expected["years"]
    other = replace(ad, expected={**ad.expected, "years": frozenset(["99"])})
    said = f'- `{ad.name}`, years of experience: the rules leave out "99" and add "{years}".'
    assert said in about_ads([other])
    assert "Still wrong" not in about_ads([ad])


def test_the_numbers_go_between_their_marks() -> None:
    page = "Before.\n\n<!-- evals: ads -->\nold\n<!-- end -->\n\nAfter.\n"
    filled = filled_in(page, {"ads": "new", "letters": "not here"})
    assert filled == "Before.\n\n<!-- evals: ads -->\n\nnew\n\n<!-- end -->\n\nAfter.\n"
    assert filled_in(filled, {"ads": "new"}) == filled
    with pytest.raises(ValueError, match="no place"):
        filled_in("Nothing here", {"ads": "new"})
