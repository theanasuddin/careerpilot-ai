"""Getting text and links out of CV files."""

import io
import zipfile

import pytest

from careerpilot.documents.extract import Link, UnreadableFile, clean_text, extract
from careerpilot.documents.redact import find_links, find_phone, redact
from tests.cv_helpers import cv

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
FILLER = "Built things that people use every day. " * 6


def docx(body: str, *, links: dict[str, str] | None = None, **parts: str) -> bytes:
    """The smallest Word file with this body."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "word/document.xml",
            f"<w:document {W} {R} {MC}><w:body>{body}"
            f"<w:p><w:r><w:t>{FILLER}</w:t></w:r></w:p></w:body></w:document>",
        )
        relationships = "".join(
            f'<Relationship Id="{key}" TargetMode="External" Target="{url}" Type="hyperlink"/>'
            for key, url in (links or {}).items()
        )
        archive.writestr(
            "word/_rels/document.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{relationships}</Relationships>",
        )
        for name, content in parts.items():
            archive.writestr(f"word/{name}.xml", content)
    return buffer.getvalue()


def paragraph(text: str) -> str:
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def test_a_pdf_with_two_columns_keeps_each_column_together() -> None:
    result = extract(cv("two_columns.pdf"))

    assert result.kind == "pdf"
    lines = result.text.split("\n")
    assert lines[:3] == ["CONTACT", "Berlin, Germany", "+49 151 2345 6789"]
    assert lines.index("Jude Okafor") > lines.index("Igbo (native)")
    assert "Data Engineer, Stromwerk GmbH Jan 2022 \u2013 Present" in lines


def test_links_come_with_the_words_they_sit_on() -> None:
    links = extract(cv("two_columns.pdf")).links

    assert Link("Pollenwatch", "https://github.com/jokafor/pollenwatch") in links
    assert Link("jokafor.dev", "https://jokafor.dev/") in links


def test_a_word_file_with_tables_a_header_and_links() -> None:
    result = extract(cv("word_tables.docx"))

    assert result.kind == "docx"
    lines = result.text.split("\n")
    assert lines[0].startswith("Helsinki, Finland | +358 40 555 0123")
    assert "Senior Backend Engineer, Nordpay Oy, Helsinki" in lines
    assert Link("GitHub", "https://github.com/maija-example") in result.links


def test_word_lists_text_boxes_and_tracked_changes() -> None:
    body = (
        '<w:p><w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr>'
        "<w:r><w:t>Ran the billing service</w:t></w:r></w:p>"
        "<w:p><w:r><mc:AlternateContent>"
        f"<mc:Choice><w:txbxContent>{paragraph('In a box')}</w:txbxContent></mc:Choice>"
        f"<mc:Fallback><w:txbxContent>{paragraph('In a box')}</w:txbxContent></mc:Fallback>"
        "</mc:AlternateContent></w:r></w:p>"
        f"<w:p><w:del><w:r><w:delText>Old words</w:delText></w:r></w:del>"
        "<w:r><w:t>One</w:t><w:tab/><w:t>two</w:t><w:br/><w:t>three</w:t></w:r></w:p>"
        '<w:p><w:hyperlink r:id="r1"><w:r><w:t>My page</w:t></w:r></w:hyperlink></w:p>'
    )
    result = extract(docx(body, links={"r1": "https://example.com/me"}))

    lines = result.text.split("\n")
    assert "\u2022 Ran the billing service" in lines
    assert lines.count("In a box") == 1
    assert "Old words" not in result.text
    assert lines[lines.index("One two") + 1] == "three"
    assert result.links == [Link("My page", "https://example.com/me")]


def test_word_styles_that_make_lists() -> None:
    def style(name: str, properties: str = "", parent: str = "") -> str:
        based_on = f'<w:basedOn w:val="{parent}"/>' if parent else ""
        return f'<w:style w:styleId="{name}">{based_on}<w:pPr>{properties}</w:pPr></w:style>'

    def styled(name: str, text: str, properties: str = "") -> str:
        return (
            f'<w:p><w:pPr><w:pStyle w:val="{name}"/>{properties}</w:pPr>'
            f"<w:r><w:t>{text}</w:t></w:r></w:p>"
        )

    numbers = '<w:numPr><w:numId w:val="{}"/></w:numPr>'
    styles = (
        f"<w:styles {W}>"
        + style("ListBullet", numbers.format(4))
        + style("Mine", parent="ListBullet")
        + style("Plain", numbers.format(0), parent="ListBullet")
        + style("Heading1", numbers.format(2) + '<w:outlineLvl w:val="0"/>')
        + style("Loop", parent="Loop")
        + "</w:styles>"
    )
    body = (
        styled("ListBullet", "First")
        + styled("Mine", "Second")
        + styled("ListBullet", "Not in the list", numbers.format(0))
        + styled("Plain", "Plain")
        + styled("Heading1", "Heading")
        + styled("Loop", "Loop")
        + styled("Unknown", "Unknown")
    )

    lines = extract(docx(body, styles=styles)).text.split("\n")

    assert lines[:7] == [
        "\u2022 First",
        "\u2022 Second",
        "Not in the list",
        "Plain",
        "Heading",
        "Loop",
        "Unknown",
    ]


@pytest.mark.parametrize(
    ("data", "words"),
    [
        (cv("scan.pdf"), "scan or a picture"),
        (cv("locked.pdf"), "locked with a password"),
        (b"%PDF-1.7 but nothing else", "couldn't open this PDF"),
        (b"\xd0\xcf\x11\xe0 old Word", "older Word format"),
        (b"{\\rtf1 hello}", "older Word format"),
        (b"PK\x03\x04 broken", "damaged"),
        (b"just text", "PDF and Word"),
        (b"", "PDF and Word"),
        (docx("")[:-30], "damaged"),
    ],
)
def test_files_we_cannot_read_say_why(data: bytes, words: str) -> None:
    with pytest.raises(UnreadableFile, match=words):
        extract(data)


def test_a_word_file_with_an_entity_bomb_is_refused() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "word/document.xml",
            '<!DOCTYPE d [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><d>&b;</d>',
        )
    with pytest.raises(UnreadableFile):
        extract(buffer.getvalue())


def test_a_word_file_that_unpacks_to_too_much_is_refused() -> None:
    body = paragraph("a" * 21_000_000)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", f"<w:document {W}>{body}</w:document>")
    assert len(buffer.getvalue()) < 100_000
    with pytest.raises(UnreadableFile, match="too large"):
        extract(buffer.getvalue())


def test_text_is_tidied() -> None:
    messy = "E X P E R I E N C E\r\n\uf0b7  Of\ufb01ce\u00a0work\n\n\n\u25aa Second\n\n\uf0e0 icon"
    assert clean_text(messy) == "EXPERIENCE\n\u2022 Office work\n\n\u2022 Second\n\nicon"


def test_a_bullet_on_a_line_of_its_own_belongs_to_the_next_line() -> None:
    text = "\u2022\nRan the shop\n\u25cf\n\u25cf Trained staff\n\u2022"
    assert clean_text(text) == "\u2022 Ran the shop\n\u2022 Trained staff"


def test_page_numbers_are_left_out() -> None:
    kept = ["Ran the shop", "03/2020", "3/21", "Page 7 of the handbook"]
    text = "\n".join([kept[0], "Page 1 of 3", *kept[1:3], "2 / 3", "Sivu 3", kept[3]])
    assert clean_text(text).split("\n") == kept


@pytest.mark.parametrize(
    ("text", "tex", "expected"),
    [
        # TeX splits words on its own; other programs only break at real hyphens.
        ("engi\ufffeneering", True, "engineering"),
        ("data\ufffedriven", True, "data-driven"),
        ("data\ufffedriven", False, "data-driven"),
        ("fact\ufffeory and factory", False, "factory and factory"),
        ("re\ufffecord, then re-cord", True, "re-cord, then re-cord"),
    ],
)
def test_words_split_at_the_end_of_a_line(text: str, tex: bool, expected: str) -> None:
    assert clean_text(text, made_with_tex=tex) == expected


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Tampere | +358 44 123 4567 | a.b@example.com", "Tampere | [phone] | [email]"),
        ("Tel. 09 1234 567", "Tel. [phone]"),
        ("phone: 358 40 1234567", "phone: [phone]"),
        ("0401234567", "[phone]"),
        ("linkedin.com/in/someone | github.com/someone", "[link] | [link]"),
        ("See https://example.com/a?b=c, then call", "See [link], then call"),
        ("Born 14.3.1991 in Oulu", "[birth date] in Oulu"),
        ("Date of birth: March 14, 1991", "[birth date]"),
        ("s. 2.11.1995", "[birth date]"),
        ("131052-308T", "[identity code]"),
        # None of these are contact details.
        ("03/2021 \u2013 08/2023", "03/2021 \u2013 08/2023"),
        ("05 2020-08 2021 Nokia", "05 2020-08 2021 Nokia"),
        ("01.02.2020 - 03.04.2021", "01.02.2020 - 03.04.2021"),
        ("72M+ records, 1 000 000 rows", "72M+ records, 1 000 000 rows"),
        ("ASP.NET, Socket.io and Booking.com", "ASP.NET, Socket.io and Booking.com"),
    ],
)
def test_contact_details_are_taken_out(line: str, expected: str) -> None:
    assert redact([line]) == [expected]


def test_taking_out_details_keeps_the_line_numbers() -> None:
    lines = ["Date of birth", "14 March 1991", "Helsinki"]
    assert redact(lines) == ["[birth date]", "", "Helsinki"]
    assert redact([]) == []


def test_a_home_page_counts_only_in_the_header() -> None:
    lines = ["Jude Okafor", "jokafor.dev", *["Work"] * 10, "monday.com"]
    assert find_links(lines) == [(1, "jokafor.dev")]


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (["Jude Okafor", "Berlin | +49 151 2345 6789 | jude@example.com"], "+49 151 2345 6789"),
        (["Jude Okafor", "Puh: 040 123 4567"], "040 123 4567"),
        (["Jude Okafor", "Phone: 358 40 1234567"], "358 40 1234567"),
        # At the side of a CV with two columns, after everything else.
        (["Jude Okafor", *["Work"] * 20, "+49 151 2345 6789"], "+49 151 2345 6789"),
        # Two people to ask.
        (["Jude Okafor", *["Work"] * 20, "Ada +358 40 123 4567", "Bo +358 50 765 4321"], None),
        (["Jude Okafor", "2021 - 2023"], None),
        ([], None),
    ],
)
def test_the_number_of_the_person(lines: list[str], expected: str | None) -> None:
    assert find_phone(lines) == expected
