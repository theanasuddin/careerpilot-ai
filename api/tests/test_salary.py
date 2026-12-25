"""What ads say they pay, in the ways that real ones say it."""

import pytest

from landswell.reading.blocks import parse_blocks
from landswell.reading.salary import read_salary, salary_from


def salary(html: str, countries: tuple[str, ...] = ("FI",)) -> str | None:
    found = read_salary(parse_blocks(html), countries)
    return str(found) if found else None


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("The salary range is €5,500 to €6,500 per month.", "€5,500 to €6,500 a month"),
        ("Salary: 4 200 - 5 500 €/month", "€4,200 to €5,500 a month"),
        ("The monthly salary is between 4.500 and 5.500 euros gross.", "€4,500 to €5,500 a month"),
        ("Compensation: EUR 60,000-75,000 per year", "€60,000 to €75,000 a year"),
        ("The pay range for this role is 60k-75k EUR annually.", "€60,000 to €75,000 a year"),
        ("Base salary up to €85,000 a year, plus options", "up to €85,000 a year"),
        ("Our salaries start from €4,000 per month.", "from €4,000 a month"),
        ("Hourly rate: €18.50 per hour", "€18.50 an hour"),
        # Finnish
        ("Tehtävän palkkahaarukka on 4 000\u20134 500 €/kk.", "€4,000 to €4,500 a month"),
        ("Palkka n. 3800-4200 euroa kuukaudessa.", "€3,800 to €4,200 a month"),
        ("Kuukausipalkka on 4600\u20135600 euron välillä.", "€4,600 to €5,600 a month"),
        ("Palkkahaitari on 4600-5300e.", "€4,600 to €5,300 a month"),
        # Others
        ("Lön: 45 000 - 55 000 kr per månad", None),
        ("Gehalt: 65.000 bis 80.000 € pro Jahr", "€65,000 to €80,000 a year"),
        ("The salary for this role is £55,000 to £70,000 per annum.", "£55,000 to £70,000 a year"),
    ],
)
def test_salaries(text: str, said: str | None) -> None:
    if said is None:
        found = read_salary(parse_blocks(f"<p>{text}</p>"), ["SE"])
        assert found is not None
        assert (found.low, found.high, found.currency, found.per) == (45000, 55000, "SEK", "month")
    else:
        assert salary(f"<p>{text}</p>") == said


@pytest.mark.parametrize(
    "text",
    [
        "We raised €12 million in our last round.",
        "You get a learning budget of €2,000 a year.",
        "We pay you a €1,500 bonus when you refer a friend.",
        "Our customers save up to €4,000 a month.",
        "Lunch benefit of 14 € per day and a phone",
        "We process 5 000 payments per day.",
        "Our salary tool is used by 4 500 people a month.",
        "Send your salary request and 2 references by 15.1.2027.",
        "Founded in 2019, we now have 250 employees in 12 countries.",
    ],
)
def test_other_money_is_no_salary(text: str) -> None:
    assert salary(f"<p>{text}</p>") is None


def test_heading_about_pay_goes_with_the_line_under_it() -> None:
    assert salary("<h3>Compensation</h3><p>€62,000 - €78,000 a year</p>") == (
        "€62,000 to €78,000 a year"
    )


def test_the_salary_of_the_jobs_own_country_counts() -> None:
    ad = (
        "<p>Salary in Germany: €70,000 to €85,000 per year.</p>"
        "<p>Salary in Finland: €60,000 to €72,000 per year.</p>"
    )
    assert salary(ad, ("FI",)) == "€60,000 to €72,000 a year"
    assert salary(ad, ("DE",)) == "€70,000 to €85,000 a year"
    # With none for the country, the first is better than nothing.
    assert salary(ad, ("PT",)) == "€70,000 to €85,000 a year"


def test_what_someone_types_into_the_field() -> None:
    assert str(salary_from("4500-5200")) == "€4,500 to €5,200 a month"
    assert str(salary_from("€60k")) == "€60,000 a year"
    assert str(salary_from("45 000", ["SE"])) == "45,000 SEK a month"
    assert str(salary_from("from 3500 a month")) == "from €3,500 a month"
    assert salary_from("competitive") is None
    assert salary_from("") is None
