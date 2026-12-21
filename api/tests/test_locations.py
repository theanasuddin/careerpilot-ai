import pytest

from careerpilot.sources.locations import country_name, place


@pytest.mark.parametrize(
    ("text", "remote", "countries", "cities", "scope"),
    [
        ("Helsinki, Uusimaa, Finland", False, ["FI"], ["Helsinki"], "europe"),
        ("Espoo | Warsaw", False, ["FI", "PL"], ["Espoo", "Warsaw"], "europe"),
        ("Home based - EMEA", True, [], [], "europe"),
        ("Remote, Global", True, [], [], "global"),
        ("Remote", True, [], [], "global"),
        ("Remote, United States", True, ["US"], [], "outside"),
        ("Houston, TX", False, ["US"], [], "outside"),
        ("New York City | United States", False, ["US"], [], "outside"),
        ("Atlanta, Georgia", False, ["US"], [], "outside"),
        ("Tbilisi, Georgia", False, ["GE"], ["Tbilisi"], "europe"),
        ("Home Based - Americas; Home based - EMEA", True, [], [], "europe"),
        ("København", False, ["DK"], ["Copenhagen"], "europe"),
        ("Bergamo", False, [], [], "unknown"),
        ("New South Wales, Australia", False, ["AU"], [], "outside"),
    ],
)
def test_place(
    text: str, remote: bool, countries: list[str], cities: list[str], scope: str
) -> None:
    placement = place([text])

    assert placement.countries == countries
    assert placement.cities == cities
    assert placement.scope(remote) == scope


def test_structured_country_codes_count_too() -> None:
    placement = place(["Office"], ["se", "XX"])

    assert placement.countries == ["SE"]
    assert placement.scope(remote=False) == "europe"


def test_office_in_europe_wins_over_one_elsewhere() -> None:
    assert place(["San Francisco", "London"]).scope(remote=False) == "europe"


def test_country_names() -> None:
    assert country_name("fi") == "Finland"
    assert country_name("GB") == "United Kingdom"
    assert country_name("BA") == "Bosnia and Herzegovina"
    assert country_name("ZZ") == "ZZ"
