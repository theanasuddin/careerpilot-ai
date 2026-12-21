import pytest

from careerpilot.sources.text import (
    employment_type_from,
    fold,
    guess_language,
    html_to_text,
    is_open_application,
    normalize_language,
    sanitize_html,
    unescape_html,
    work_mode_from,
)


def test_sanitize_keeps_structure_and_drops_everything_else() -> None:
    raw = (
        '<h1 class="x">About</h1><p style="color:red" onclick="x()">Hi <b>there</b></p>'
        '<script>alert(1)</script><img src="x.png"><p> </p>'
        '<a href="javascript:alert(1)">bad</a> <a href="https://example.com" target="_blank">ok</a>'
    )

    cleaned = sanitize_html(raw)

    assert cleaned.startswith("<h2>About</h2><p>Hi <b>there</b></p>")
    assert "script" not in cleaned
    assert "img" not in cleaned
    assert "onclick" not in cleaned and "style" not in cleaned
    assert "<p> </p>" not in cleaned
    assert "javascript" not in cleaned
    assert '<a href="https://example.com" rel="noopener noreferrer nofollow">ok</a>' in cleaned


def test_sanitize_trims_line_breaks_at_the_edges_of_blocks() -> None:
    cleaned = sanitize_html("<p><br>As our customers grow<br /> </p><li>&nbsp;Go<br></li>")

    assert cleaned == "<p>As our customers grow</p><li>Go</li>"


def test_html_to_text_keeps_paragraphs_and_list_items() -> None:
    text = html_to_text("<p>We build&nbsp;things.</p><ul><li>Python</li><li>SQL</li></ul>")

    assert text == "We build things.\n\n- Python\n\n- SQL"


def test_greenhouse_content_is_unescaped_once() -> None:
    assert unescape_html("&lt;p&gt;Fish &amp;amp; chips&lt;/p&gt;") == "<p>Fish &amp; chips</p>"


def test_fold_handles_nordic_and_polish_letters() -> None:
    assert fold("København, Łódź & Malmö") == "kobenhavn lodz malmo"
    assert fold("  Jyväskylä!! ") == "jyvaskyla"


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (("Thesis worker: Data pipelines",), "thesis"),
        (("Summer trainee 2027",), "internship"),
        (("Kesätyöntekijä",), "internship"),
        (("Senior Engineer", "Part-time"), "part_time"),
        (("Määräaikainen projektipäällikkö",), "contract"),
        (("Backend Engineer", "Full time"), "full_time"),
        (("Backend Engineer",), None),
    ],
)
def test_employment_type(texts: tuple[str, ...], expected: str | None) -> None:
    assert employment_type_from(*texts) == expected


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (("Remote - Finland",), "remote"),
        (("Helsinki (Hybrid)",), "hybrid"),
        (("Home based - EMEA",), "remote"),
        (("Espoo",), None),
    ],
)
def test_work_mode(texts: tuple[str, ...], expected: str | None) -> None:
    assert work_mode_from(*texts) == expected


def test_open_applications_are_recognised() -> None:
    assert is_open_application("Open application")
    assert is_open_application("Avoin hakemus - Tampere")
    assert is_open_application("Join our Talent Pool")
    assert not is_open_application("Applied Scientist, Search")


def test_guess_language() -> None:
    english = "We are looking for an engineer who will work with our team and you will " * 3
    finnish = "Etsimme kehittäjää, joka on innostunut ja jolla on kokemusta. Meillä työ on " * 3
    assert guess_language(english) == "en"
    assert guess_language(finnish) == "fi"
    assert guess_language("Too short") is None


def test_scandinavian_languages_are_told_apart() -> None:
    swedish = "Vi söker dig som är nyfiken och vill arbeta inom data. Du kommer också att " * 3
    danish = "Vil du være en del af vores team? Vi har ikke travlt, og hvor du arbejder med " * 3
    norwegian = "Vil du bli en del av vårt team? Vi ser etter deg som ikke er redd for og hva " * 3
    assert guess_language(swedish) == "sv"
    assert guess_language(danish) == "da"
    assert guess_language(norwegian) == "no"


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("sv", "sv"),
        ("SE", "sv"),
        ("sv-SE", "sv"),
        ("en_GB", "en"),
        ("fi", "fi"),
        ("nb", "no"),
        ("dk", "da"),
        ("", None),
        (None, None),
        ("english", None),
    ],
)
def test_normalize_language(code: str | None, expected: str | None) -> None:
    assert normalize_language(code) == expected


def test_a_leading_metadata_object_is_replaced_by_its_intro() -> None:
    raw = (
        '<p>{"lang": "fi","role": ["Project management"],"country": ["Finland"],'
        ' "image": "https://example.com/a.jpg","intro": "Oletko projektipäällikkö & tiimipelaaja?"}'
        "<br><br></p><h3>Tehtävä</h3><p>Johdat pilviprojekteja.</p>"
    )
    assert sanitize_html(raw) == (
        "<p>Oletko projektipäällikkö &amp; tiimipelaaja?</p>"
        "<h3>Tehtävä</h3><p>Johdat pilviprojekteja.</p>"
    )


def test_a_metadata_object_without_intro_is_dropped() -> None:
    raw = '<p>{"lang": "en", "role": ["AI"]}</p><p>We build AI systems.</p>'
    assert sanitize_html(raw) == "<p>We build AI systems.</p>"


@pytest.mark.parametrize(
    "opening",
    [
        '<p>&nbsp;</p>\n<p>{"lang": "fi", "intro": "Tule meille!"}</p>',
        '<p lang="fi" style="margin: 0in"><span style="font-size: 10pt">'
        '{"lang": "fi", "intro": "Tule meille!"}</span></p>',
        '<p><strong><span data-contrast="none">{"lang": "fi",<br>'
        '"intro": "Tule\nmeille!"}</span></strong></p>',
    ],
)
def test_metadata_objects_are_found_however_the_editor_wrapped_them(opening: str) -> None:
    raw = opening + "<p>Rakennat pilvipalveluita.</p>"
    assert sanitize_html(raw) == "<p>Tule meille!</p><p>Rakennat pilvipalveluita.</p>"


def test_an_ad_that_starts_with_braces_but_not_json_is_left_alone() -> None:
    raw = "<p>{Curly} braces are part of our team name.</p>"
    assert sanitize_html(raw) == raw
