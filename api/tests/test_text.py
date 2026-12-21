import pytest

from careerpilot.sources.text import (
    employment_type_from,
    fold,
    guess_language,
    html_to_text,
    is_open_application,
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
