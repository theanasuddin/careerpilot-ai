"""The people that ads name for questions. All of them are made up."""

import pytest

from landswell.reading.blocks import parse_blocks
from landswell.reading.people import Contact, read_people


def people(html: str) -> list[Contact]:
    return read_people(parse_blocks(html))


@pytest.mark.parametrize(
    ("text", "contact"),
    [
        (
            "If you have questions, reach out to our recruiter Neea Turunen "
            "(neea.turunen@example.com).",
            Contact("Neea Turunen", "Recruiter", "neea.turunen@example.com"),
        ),
        (
            "Lisätietoja tehtävästä antaa Team Manager Annika Ignatius, p. 040 123 4567.",
            Contact("Annika Ignatius", "Team Manager", None, "040 123 4567"),
        ),
        (
            "For more information, please contact Otso Virta, Head of Data, tel. +358 40 765 4321.",
            Contact("Otso Virta", "Head of Data", None, "+358 40 765 4321"),
        ),
        (
            "Kysy lisää: Liisa Mäkinen, etunimi.sukunimi@example.com",
            Contact("Liisa Mäkinen", None, "liisa.makinen@example.com"),
        ),
        (
            "Kontakta gärna rekryterande chef Elsa Lind på elsa.lind(at)example.se",
            Contact("Elsa Lind", "Rekryterande chef", "elsa.lind@example.se"),
        ),
    ],
)
def test_people_in_a_sentence(text: str, contact: Contact) -> None:
    assert people(f"<p>{text}</p>") == [contact]


def test_finnish_endings_of_a_name() -> None:
    ad = "<p>Ota yhteyttä Liisa Mäkeen, liisa.maki@example.com tai puh. 050 123 4567.</p>"
    assert people(ad) == [Contact("Liisa Mäki", None, "liisa.maki@example.com", "050 123 4567")]


def test_cards_of_short_lines() -> None:
    ad = (
        "<p>Interested?</p><p>Mikko Salo</p><p>Engineering Manager</p>"
        "<p>+358 44 555 0101</p><p>mikko.salo@example.com</p>"
        "<p>Aino Koski</p><p>Talent Acquisition Partner</p><p>aino.koski@example.com</p>"
    )
    first, second = people(ad)
    assert (first.name, first.email, first.phone) == (
        "Mikko Salo",
        "mikko.salo@example.com",
        "+358 44 555 0101",
    )
    assert first.role == "Engineering Manager"
    assert (second.name, second.email, second.phone) == (
        "Aino Koski",
        "aino.koski@example.com",
        None,
    )


def test_an_address_without_a_name_when_there_is_nobody_else() -> None:
    assert people("<p>Send your application to jobs@example.com.</p>") == [
        Contact(email="jobs@example.com")
    ]
    ad = (
        "<p>Send your application to jobs@example.com.</p>"
        "<p>Questions? Write to Neea Turunen at neea.turunen@example.com.</p>"
    )
    assert [person.name for person in people(ad)] == ["Neea Turunen"]


@pytest.mark.parametrize(
    "text",
    [
        "If you need an accommodation, write to access@example.com.",
        "Read how we handle personal data or write to privacy@example.com.",
        "Recruitment agencies: please don't contact us at jobs@example.com.",
        "We're open from 08.00-16.00 on weekdays.",
        "Our business ID is 1234567-8 and we turned over 12 500 000 last year.",
        "We build with Apache Kafka and Google Cloud.",
    ],
)
def test_addresses_and_numbers_for_something_else(text: str) -> None:
    assert people(f"<p>{text}</p>") == []


def test_four_at_most() -> None:
    names = ["Aino Koski", "Mikko Salo", "Neea Turunen", "Otso Virta", "Elsa Lind"]
    ad = "".join(
        f"<p>Ask {name} at {name.lower().replace(' ', '.')}@example.com about the team.</p>"
        for name in names
    )
    assert [person.name for person in people(ad)] == names[:4]
