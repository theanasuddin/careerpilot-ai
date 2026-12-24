"""The last day to apply, in the words that real ads use."""

from datetime import date

import pytest

from careerpilot.reading.blocks import parse_blocks
from careerpilot.reading.closing import read_closing

LISTED = date(2026, 12, 16)


def closing(html: str, listed: date = LISTED) -> date | None:
    found = read_closing(parse_blocks(html), listed)
    return found.on if found else None


@pytest.mark.parametrize(
    ("text", "on"),
    [
        ("Applications close on 7 January, though we review them as they come.", (2027, 1, 7)),
        ("Applications close on 20.12.2026.", (2026, 12, 20)),
        ("Application deadline: 27 December 2026", (2026, 12, 27)),
        ("The application period ends on 31st of December.", (2026, 12, 31)),
        ("Send us your application by January 6, 2027, and tell us about you!", (2027, 1, 6)),
        ("Submit your CV through our recruitment system by January 17th.", (2027, 1, 17)),
        ("Apply today and no later than Sunday, January 3 ,2027!", (2027, 1, 3)),
        ("Send your application by January 10th EOD at the latest.", (2027, 1, 10)),
        ("Please apply with your resume on or before January 4, 2027.", (2027, 1, 4)),
        ("Applications are open until Friday 8th January at 12:00 CET.", (2027, 1, 8)),
        ("Last day to apply is 30th of January.", (2027, 1, 30)),
        ("The deadline for applications is 2027-01-15.", (2027, 1, 15)),
        ("By 15 January, send us your CV.", (2027, 1, 15)),
        ("Application period: 7 January to 31 January 2027", (2027, 1, 31)),
        ("Send us a few lines about yourself by the end of January.", (2027, 1, 31)),
        ("Write to us on 11 January at the latest.", (2027, 1, 11)),
        ("We review applications as they come in, but do apply by 15/01/2027.", (2027, 1, 15)),
        # Finnish
        ("Hakuaika päättyy 31.1.2027 ja aloitamme haastattelut 11.1.2027.", (2027, 1, 31)),
        ("Hakuaika 7.1.\u201331.1.2027", (2027, 1, 31)),
        ("Lähetä hakemuksesi mahdollisimman pian, viimeistään 3.1.2027.", (2027, 1, 3)),
        ("Jätä hakemuksesi 10.1. mennessä!", (2027, 1, 10)),
        ("Jätä hakemuksesi viimeistään sunnuntaina 10. tammikuuta 2027.", (2027, 1, 10)),
        ("Hae paikkaa 15.1.2027 klo 16 mennessä.", (2027, 1, 15)),
        ("Hakuaika jatkuu helmikuun loppuun.", (2027, 2, 28)),
        # Swedish, Danish and German
        ("Skicka din ansökan senast den 10 januari 2027.", (2027, 1, 10)),
        ("Sista ansökningsdag är 2027-01-12.", (2027, 1, 12)),
        ("Ansøgningsfrist: 8. januar 2027", (2027, 1, 8)),
        ("Bitte bewerben Sie sich bis zum 31. Januar 2027.", (2027, 1, 31)),
        ("Bewirb dich bitte spätestens am 17. Januar 2027.", (2027, 1, 17)),
        ("Schick uns deinen Lebenslauf bis zum 15. Januar.", (2027, 1, 15)),
    ],
)  # fmt: skip
def test_the_last_day_to_apply(text: str, on: tuple[int, int, int]) -> None:
    assert closing(f"<p>We build ships.</p><p>{text}</p>") == date(*on)


@pytest.mark.parametrize(
    "text",
    [
        "Start: 15th of January or 1st of February 2027",
        "We're looking for a specialist on a fixed-term basis until 31 January 2028.",
        "The interviews are between 4th and 8th of January 2027.",
        "After you've sent your application, you'll hear from us by 15 January.",
        "We review applications and get back to everyone by January 15th.",
        "Joululoman takia aloitamme hakemusten käsittelyn 4.1.2027 alkaen.",
        "Lisätietoja hakemuksesta saa 7.1.2027 jälkeen.",
        "Our next talent day is on December 20th, so apply now.",
        "Apply now, and enjoy 30 days of holiday by the end of 2027.",
        "You know standards such as OAuth 2.0 and SAML 2.0, and apply them.",
        "Apply by 31 February 2027.",
        "Apply as soon as possible, because we review applications on a rolling basis.",
        "",
    ],
)
def test_other_dates(text: str) -> None:
    assert closing(f"<p>{text}</p>") is None


def test_a_heading_with_the_day_under_it() -> None:
    assert closing("<h3>Application deadline</h3><p>27 December 2026</p>") == date(2026, 12, 27)
    assert closing("<h3>Start date</h3><p>27 December 2026</p>") is None


def test_the_ads_own_words() -> None:
    found = read_closing(
        parse_blocks(
            "<p>We build ships. Applications close on 15 January 2027. We read them all.</p>"
        ),
        LISTED,
    )
    assert found is not None
    assert found.text == "Applications close on 15 January 2027."


@pytest.mark.parametrize(
    ("text", "listed", "on"),
    [
        # Without a year it's the next one after the ad came out, or a day or two before that.
        ("Apply by 30 September.", date(2026, 6, 3), date(2026, 9, 30)),
        ("Apply by 14 December.", LISTED, date(2026, 12, 14)),
        ("Apply by 1 December.", LISTED, None),
        # Someone forgot that the year has changed.
        ("Apply no later than 6th of January 2026.", LISTED, date(2027, 1, 6)),
        # Someone put an old ad out again.
        ("Applications are open until 2nd October 2026.", LISTED, None),
        ("Apply by 29 February 2026.", LISTED, None),
    ],
)
def test_the_year(text: str, listed: date, on: date | None) -> None:
    assert closing(f"<p>{text}</p>", listed) == on
