import pytest

from careerpilot.sources.locations import country_name, place, place_job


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
        ("Vit\u00f3ria", True, ["BR"], [], "outside"),
        ("Vitoria-Gasteiz", False, ["ES"], ["Vitoria-Gasteiz"], "europe"),
        # Remote from where? A name we don't know isn't the whole world.
        ("Remote - Atlantis", True, [], [], "unknown"),
        ("Remote (LMFT, LPCC)", True, [], [], "unknown"),
        ("Home based, fully remote", True, [], [], "global"),
    ],
)
def test_place(
    text: str, remote: bool, countries: list[str], cities: list[str], scope: str
) -> None:
    placement = place([text])

    assert placement.countries == countries
    assert placement.cities == cities
    assert placement.scope(remote) == scope


@pytest.mark.parametrize(
    ("locations", "title", "scope"),
    [
        (["Remote"], "Technical Support Engineer (APAC)", "outside"),
        (["Remote"], "DevOps Manager (Brazil, 12-month fixed term)", "outside"),
        ([], "Solutions Engineer - Nordics", "europe"),
        (["Remote"], "Solutions Architect", "global"),
        # The board's own place comes first, and a "global" job isn't a place.
        (["Helsinki"], "Support Engineer (APAC)", "europe"),
        (["Atlantis"], "Payroll Manager, Global", "unknown"),
        # Only what comes after a break: this one isn't in Turkey.
        (["Remote"], "Turkey Hunter", "global"),
    ],
)
def test_a_title_can_say_where(locations: list[str], title: str, scope: str) -> None:
    assert place_job(locations, [], title).scope(remote=True) == scope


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
