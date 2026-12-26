"""What a certificate is, what it's called, what nobody should see in it, and what it can add to a
profile. No database and no models."""

import io
import re
import uuid
from datetime import date
from functools import partial
from typing import Any

import pypdfium2 as pdfium
import pytest
from PIL import Image

from landswell.attachments import pages
from landswell.attachments.dates import dates_in, period_in, written_on
from landswell.attachments.facts import Fact, facts_in
from landswell.attachments.kinds import WORDS, Called, file_names, label
from landswell.attachments.levels import level_shown
from landswell.attachments.pages import Spot
from landswell.attachments.reader import is_clear
from landswell.attachments.recognise import misplaced, recognise
from landswell.db.models import Attachment, ProfileItem, ProfileLanguage, ProfileSkill
from landswell.documents.extract import UnreadableFile
from landswell.documents.identity import has_identity_code, private_in, without_codes
from landswell.documents.redact import redact
from landswell.profile.sample import SAMPLE_ITEMS, SAMPLE_LANGUAGES, SAMPLE_SKILLS
from landswell.profile.shapes import MAX_STORIES, ProfileItemIn
from landswell.profile.store import ProfileParts
from tests.attachment_papers import PAPERS, Paper
from tests.files_helpers import pdf_with, photo_of, scan_of, snapshot_of

TODAY = date(2026, 12, 26)


def _mira(**changes: Any) -> ProfileParts:
    """The made-up person of the demo. `changes` are lists of skills, languages or items."""
    items = [
        ProfileItem(id=number * 100 + position, kind=kind, position=position, **item.model_dump())
        for number, (kind, some) in enumerate(SAMPLE_ITEMS.items(), 1)
        for position, item in enumerate(some)
    ]
    skills = [ProfileSkill(slug=name, name=name) for name in SAMPLE_SKILLS]
    languages = [ProfileLanguage(code=each.code, level=each.level) for each in SAMPLE_LANGUAGES]
    own = {"items": items, "skills": skills, "languages": languages} | changes
    return ProfileParts(own["items"], own["skills"], own["languages"])


def _attachment(paper: Paper, parts: ProfileParts | None = None, **changes: Any) -> Attachment:
    text = "\n".join(redact(paper.text.split("\n"))).strip()
    items = (parts or _mira()).items
    found = recognise(text, paper.name, items, TODAY, "Mira Lind")
    values = {
        "kind": found.kind,
        "title": found.title,
        "issuer": found.issuer,
        "issued_on": found.issued_on,
        "language": found.language,
    }
    values |= {"id": uuid.uuid4(), "plain_text": text, "declined": [], "link": None}
    return Attachment(**(values | changes))


def _paper(name: str) -> Paper:
    return next(paper for paper in PAPERS if paper.name == name)


def _facts(paper: Paper, parts: ProfileParts | None = None, **changes: Any) -> dict[str, Fact]:
    parts = parts or _mira()
    found = facts_in(
        _attachment(paper, parts, **changes), parts, TODAY, person="Mira Lind", written="en"
    )
    return {fact.key: fact for fact in found}


# What it is


@pytest.mark.parametrize("paper", PAPERS, ids=lambda paper: paper.name)
def test_papers_are_recognised(paper: Paper) -> None:
    text = "\n".join(redact(paper.text.split("\n")))
    found = recognise(text, paper.name, _mira().items, TODAY, "Mira Lind")

    assert (found.kind, found.title, found.issuer, found.issued_on, found.language) == (
        paper.kind, paper.title, paper.issuer, paper.issued_on, paper.language,
    )  # fmt: skip


def test_most_papers_need_no_model() -> None:
    unclear = [
        paper.name
        for paper in PAPERS
        if paper.text
        and not is_clear(recognise(paper.text, paper.name, _mira().items, TODAY, "Mira Lind"))
    ]
    # A reference letter never goes to one, whatever is missing from what we found.
    assert set(unclear) <= {"recommendation Otso.pdf"}


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("degree.jpg", "diploma"),
        ("Mira BSc.pdf", "diploma"),
        ("scrum master certificate.pdf", "certificate"),
        ("grades 2024.pdf", "transcript"),
        ("LOR Helena.pdf", "reference"),
        ("master thesis final.pdf", "work_sample"),
        ("IMG_2031.jpg", "other"),
    ],
)
def test_a_scan_is_known_by_its_name(name: str, kind: str) -> None:
    assert recognise("", name, [], TODAY).kind == kind


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("Mira_Lind_AWS_Solutions_Architect_certificate_2025.pdf", "AWS Solutions Architect"),
        ("certificate AZ-900.pdf", "AZ-900"),
        ("ISO_9001_auditor_certificate.pdf", "ISO 9001 auditor"),
        ("New Relic certification.pdf", "New Relic"),
        ("BusTimesMap final v2 (3).pdf", "Bus Times Map"),
        ("Copy of Scrum course.pdf", "Scrum course"),
        ("page1.jpg", None),
        ("sivu 1.jpg", None),
        ("scan0001.pdf", None),
        ("Scanned Document (2).pdf", None),
        ("Skannattu todistus.pdf", None),
        ("Untitled.pdf", None),
        ("Adobe Scan 26 Dec 2026.pdf", None),
        ("Adobe Scan Dec 26, 2026.pdf", None),
        ("CamScanner 12-26-2026 14.30.pdf", None),
        ("IMG-20261226-WA0001.jpg", None),
        ("DOC-20261226-WA0003.pdf", None),
        ("WhatsApp Image 2026-12-26 at 14.30.12.jpeg", None),
        ("Screenshot 2026-12-26 143012.png", None),
        ("8F3A2B1CX7K2.pdf", None),
    ],
)
def test_what_the_name_of_a_file_says(name: str, title: str | None) -> None:
    assert recognise("", name, [], TODAY, "Mira Lind").title == title


@pytest.mark.parametrize(
    ("text", "name", "what"),
    [
        ("Mira Lind\nWork experience\nEducation\nSkills\nLanguages", "Mira.pdf", "cv"),
        ("CURRICULUM VITAE\nMira Lind", "scan.pdf", "cv"),
        ("", "Mira Lind CV 2026.pdf", "cv"),
        ("", "cover letter Hiillos.pdf", "letter"),
        ("PASSPORT\nREPUBLIC OF FINLAND", "IMG_1.pdf", "identity"),
        ("", "passport.jpg", "identity"),
        ("CERTIFICATE OF EMPLOYMENT\nMira Lind has worked here.", "cv attachment.pdf", None),
        ("", "Coursera certificate.pdf", None),
    ],
)
def test_what_belongs_somewhere_else(text: str, name: str, what: str | None) -> None:
    assert misplaced(text, name) == what


# What it's called


def test_names_say_whose_it_is_and_what() -> None:
    job = Called("work_certificate", "Software Developer", "Saunavuoro Oy", "2026-06-02")
    course = Called("certificate", "Bus times on a map", "Kelohonka Academy")

    assert label(job) == "Work certificate, Saunavuoro"
    assert label(job, "fi") == "Työtodistus, Saunavuoro"
    assert label(Called("other")) == "Document"
    assert file_names("Mira Lind", [job, course]) == [
        "Mira-Lind-Work-Certificate-Saunavuoro",
        "Mira-Lind-Certificate-Bus-Times-on-a-Map",
    ]
    assert file_names("Mira Lind", [job], "fi") == ["Mira-Lind-Tyotodistus-Saunavuoro"]


def test_no_two_files_have_the_same_name() -> None:
    first = Called("work_certificate", issuer="Saunavuoro Oy", issued_on="2024-06-02")
    second = Called("work_certificate", issuer="Saunavuoro Oy", issued_on="2026-06-02")
    undated = Called("work_certificate", issuer="Saunavuoro Oy")

    assert file_names("Mira Lind", [first, second, undated, undated]) == [
        "Mira-Lind-Work-Certificate-Saunavuoro",
        "Mira-Lind-Work-Certificate-Saunavuoro-2026",
        "Mira-Lind-Work-Certificate-Saunavuoro-2",
        "Mira-Lind-Work-Certificate-Saunavuoro-3",
    ]


def test_every_kind_has_a_name_in_every_language() -> None:
    for words in WORDS.values():
        assert set(words) == {"en", "fi", "sv", "de"}


# Dates


@pytest.mark.parametrize(
    ("text", "first", "last"),
    [
        ("from 1 August 2024 to 31 May 2026", "2024-08-01", "2026-05-31"),
        ("1.8.2024\u201331.5.2026", "2024-08-01", "2026-05-31"),
        ("1.8.-31.12.2024", "2024-08-01", "2024-12-31"),
        ("1 August to 31 December 2024", "2024-08-01", "2024-12-31"),
        ("08/2024 - 05/2026", "2024-08", "2026-05"),
        ("vom 1. März 2021 bis zum 31. Juli 2022", "2021-03-01", "2022-07-31"),
        ("från och med 1.6.2020 till och med 31.8.2020", "2020-06-01", "2020-08-31"),
        ("elokuusta 2024 toukokuuhun 2026", "2024-08", "2026-05"),
        ("She has worked with us since August 2024.", "2024-08", None),
        ("Hän on ollut meillä töissä 1.8.2024 alkaen.", "2024-08-01", None),
        ("Joined us on 1 August 2024. Last day: 31 May 2026", "2024-08-01", "2026-05-31"),
        ("August 1st, 2024 until May 31st, 2026", "2024-08-01", "2026-05-31"),
    ],
)
def test_when_someone_worked_there(text: str, first: str, last: str | None) -> None:
    period = period_in(text)

    assert period is not None
    assert (period.first, period.last) == (first, last)


def test_numbers_that_are_no_dates() -> None:
    assert not dates_in("Certificate no. 12.2024.55, version 3.12.4, tel. 040 123 4567")
    assert period_in("The course had 12 lessons and 3 exams.") is None


@pytest.mark.parametrize(
    ("text", "day"),
    [
        ("Valid until 3 March 2028. Issue date: 3 March 2025", "2025-03-03"),
        ("Born 1.5.1997. Tampere 2.6.2026", "2026-06-02"),
        ("Exam on 12.4.2025. The next one is on 14.11.2027.", "2025-04-12"),
        ("Expiration date 03/2028", None),
    ],
)
def test_the_day_it_was_written(text: str, day: str | None) -> None:
    assert written_on(text, TODAY) == day


# What nobody needs to see


@pytest.mark.parametrize(
    "text",
    [
        "Henkilötunnus: 131052-308T",
        "Mira Lind (131052-308T)",
        "010203A123N",  # since 2000
        "s. 131052-308T, Tampere",
        "Personnummer 19811218-9876",
        "811218-9876",
        "Fødselsnummer: 01010750160",
        "Isikukood 37605030299",
        "Passport No: AB1234567",
        "Passport number P 1234567",
        "National ID: 1234567890",
        "Social security number 078-05-1120",
        "Steuer-ID: 86095742719",
    ],
)
def test_identity_codes_are_found(text: str) -> None:
    assert has_identity_code(text)
    assert "[identity code]" in without_codes(text)
    assert not any(character.isdigit() for character in without_codes(text))


@pytest.mark.parametrize(
    "text",
    [
        "Phone 040 123 4567",
        "Course code COMP.SE.110, 5 credits",
        "Student number 150123456",
        "Business ID 1234567-8",
        "1.8.2024-31.5.2026",
        "Certificate ID 8ZQ7KX4T2L",
        "IBAN FI21 1234 5600 0007 85",
        "Grade 131052 of 999999",
    ],
)
def test_other_numbers_are_no_identity_codes(text: str) -> None:
    assert not has_identity_code(text)


def test_birth_dates_are_private_too() -> None:
    text = "Mira Lind, born 3 May 1997, has worked with us since 1.8.2024."

    (found,) = private_in(text)

    assert found.kind == "birth_date"
    assert "3 May 1997" in text[found.start : found.end]


# Pages


SECRET = "131052-308T"
CERTIFICATE = f"Saunavuoro Oy\nCERTIFICATE OF EMPLOYMENT\nMira Lind ({SECRET}) has worked here."


def _text_of(pdf: bytes) -> str:
    return pages.look_through(pdf).text


def test_a_code_is_found_on_its_page() -> None:
    look = pages.look_through(pdf_with("First page", CERTIFICATE))

    (spot,) = look.private
    assert (look.pages, look.signed) == (2, False)
    assert (spot.page, spot.kind) == (1, "identity_code")
    # On the third line, behind the name
    assert 0.15 < spot.left < 0.25
    assert 0.1 < spot.top < spot.bottom < 0.14


@pytest.mark.parametrize("turned", [0, 90, 180, 270])
def test_nothing_is_left_under_a_bar(turned: int) -> None:
    second = "This is the second page, and it says nothing private."
    pdf = pdf_with(CERTIFICATE, second, turned=turned)
    spots = pages.look_through(pdf).private

    copy = pages.covered(pdf, spots)

    assert len(spots) == 1
    assert SECRET in _text_of(pdf)
    # The page with the bar is a picture now, and whoever reads it finds all but the code. The
    # other one still has its words.
    left = pages.look_through(copy)
    assert (left.is_scan, left.only_pictures, left.private) == (True, False, ())
    assert not set(re.findall(r"\d{3,}", left.text))
    assert "CERTIFICATE OF EMPLOYMENT" in left.text
    assert left.text.endswith(second)
    with pdfium.PdfDocument(copy) as document:
        shown = document[0].render(scale=2).to_pil().convert("L")
    wide, high = shown.size
    spot = spots[0]
    middle = ((spot.left + spot.right) / 2 * wide, (spot.top + spot.bottom) / 2 * high)
    assert shown.getpixel((int(middle[0]), int(middle[1]))) == 0


def test_a_picture_of_a_page_has_its_bars() -> None:
    pdf = pdf_with(CERTIFICATE)
    bar = Spot(page=0, left=0.4, top=0.4, right=0.6, bottom=0.5)

    shown = Image.open(io.BytesIO(pages.picture(pdf, 0, 600, [bar]))).convert("L")
    bare = Image.open(io.BytesIO(pages.picture(pdf, 0, 600))).convert("L")

    assert shown.width == 600
    assert shown.getpixel((300, int(shown.height * 0.45))) == 0
    assert bare.getpixel((300, int(bare.height * 0.45))) == 255
    with pytest.raises(IndexError):
        pages.picture(pdf, 1, 600)


def test_whether_a_bar_covers_a_place() -> None:
    spot = Spot(page=0, left=0.2, top=0.2, right=0.3, bottom=0.22)

    assert pages.is_under(spot, [Spot(page=0, left=0.19, top=0.2, right=0.31, bottom=0.23)])
    assert not pages.is_under(spot, [Spot(page=1, left=0.19, top=0.2, right=0.31, bottom=0.23)])
    assert not pages.is_under(spot, [Spot(page=0, left=0.25, top=0.2, right=0.31, bottom=0.23)])


def test_photos_become_pages() -> None:
    page = pdf_with(CERTIFICATE)
    straight, sideways = photo_of(page), photo_of(page, turned=True)

    pdf = pages.from_photos([straight, sideways])

    look = pages.look_through(pdf)
    assert (look.pages, look.is_scan, look.only_pictures) == (2, True, True)
    assert look.text == f"{CERTIFICATE}\n{CERTIFICATE}"
    assert [spot.page for spot in look.private] == [0, 1]
    with pdfium.PdfDocument(pdf) as document:
        first, second = (document[number].get_size() for number in range(2))
    # The phone held it sideways, and nobody has to turn their head.
    assert first == pytest.approx(second, abs=2)
    assert first[0] < first[1]
    # Where it was taken, and with what, is nobody's business.
    assert b"Kelohonka Phone" in straight
    assert b"Kelohonka Phone" not in pdf
    assert b"Exif" not in pdf


@pytest.mark.parametrize("lies", [90, 180, 270])
def test_a_photo_that_lies_on_its_side(lies: int) -> None:
    lying = pages.from_photos([snapshot_of(pdf_with(CERTIFICATE), lies=lies)])

    look = pages.look_through(lying)
    straight = pages.upright(lying, look.turns)

    assert look.turns == (lies,)
    again = pages.look_through(straight)
    assert again.turns == (0,)
    # The places are those on the page that stands upright.
    (there,), (here,) = look.private, again.private
    assert (there.left, there.top) == pytest.approx((here.left, here.top), abs=0.01)
    assert SECRET not in _text_of(pages.covered(straight, look.private))


def test_a_scan_behind_pages_with_words() -> None:
    words, scan = (
        pdf_with("Bus times on a map, and how it was made"),
        scan_of(pdf_with(CERTIFICATE)),
    )
    with pdfium.PdfDocument(words) as both, pdfium.PdfDocument(scan) as second:
        both.import_pages(second)
        file = io.BytesIO()
        both.save(file)

    look = pages.look_through(file.getvalue())

    assert look.text == f"Bus times on a map, and how it was made\n{CERTIFICATE}"
    assert (look.is_scan, look.only_pictures) == (True, False)
    assert [(spot.page, spot.kind) for spot in look.private] == [(1, "identity_code")]


def test_photos_that_are_none() -> None:
    with pytest.raises(UnreadableFile):
        pages.from_photos([b"\xff\xd8\xff" + b"0" * 100])


def test_too_many_pages() -> None:
    with pytest.raises(UnreadableFile, match="31 pages"):
        pages.look_through(pdf_with(*["page"] * 31))


# Levels


@pytest.mark.parametrize(
    ("text", "level"),
    [
        ("IELTS Overall Band Score 8.0\nCEFR Level C1", "c1"),
        ("IELTS\nOverall Band Score 6.5", "b2"),
        ("TOEFL iBT Total Score 101", "c1"),
        ("TOEFL iBT\nTotal score: 4.5", "b2"),
        ("Duolingo English Test\nOverall score 125", "b2"),
        ("YKI\nKielitaidon yleisarvio: 3", "b1"),
        ("YKI\nTekstin ymmärtäminen 4\nPuheen ymmärtäminen 3\nPuhuminen 4", "b1"),
        ("Goethe-Zertifikat B2", "b2"),
        ("Reading B2\nListening C1\nWriting B2\nSpeaking B2\nOverall level B2", "b2"),
        ("Reading C1, writing B2", "b2"),
        ("The scale goes from A1, A2, B1 and B2 to C1 and C2. Level: B1", "b1"),
        ("Finnish course, 5 credits", None),
        ("IELTS\nOverall Band Score 3.0", None),
        ("Paper format A4, room B12", None),
    ],
)
def test_language_levels(text: str, level: str | None) -> None:
    shown = level_shown(text)

    assert (shown.level if shown else None) == level


# What it can add to a profile


def test_a_certificate_of_employment() -> None:
    facts = _facts(_paper("work-en.pdf"))

    dates = facts["dates:2024-08:2026-05"]
    assert dates.says == "It says August 2024 to May 2026."
    assert dates.now == "Your profile says since August 2024."
    assert dates.line == (
        "from 1 August 2024 to 31 May 2026. The employment was permanent and full-time."
    )
    assert dates.values == {"start_date": "2024-08", "end_date": "2026-05", "is_current": False}
    (quote,) = [fact for key, fact in facts.items() if key.startswith("quote:")]
    assert quote.story and quote.story.topic == "feedback"
    said = "She takes responsibility for what she builds and explains it well."
    assert quote.story.text == f'Work certificate, Saunavuoro Oy: "{said}"'
    assert quote.says == f"They wrote: \u201c{said}\u201d"
    # Python, FastAPI and Docker are on her profile already.
    assert [fact.says for fact in facts.values() if fact.kind == "skill"] == ["Kubernetes"]


def test_what_others_wrote_is_kept_once() -> None:
    parts = _mira()
    paper = _attachment(_paper("work-en.pdf"), parts)
    offers = partial(facts_in, paper, parts, TODAY, person="Mira Lind", written="en")
    quote = next(fact.story for fact in offers() if fact.story)
    told = [quote.model_dump()]
    assert not any(fact.story for fact in offers(stories=told))
    # No more than there's room for.
    others = [{"topic": "proud", "text": f"I built {each}."} for each in range(MAX_STORIES)]
    assert not any(fact.story for fact in offers(stories=others))


def test_what_someone_did_not_want_is_not_offered_again() -> None:
    declined = ["dates:2024-08:2026-05", "skill:kubernetes"]

    facts = _facts(_paper("work-en.pdf"), declined=declined)

    assert [key.partition(":")[0] for key in facts] == ["quote"]


def test_a_certificate_from_the_middle_of_a_job() -> None:
    paper = Paper(
        "interim.pdf",
        "Saunavuoro Oy\nCertificate of employment\nMira Lind has worked at Saunavuoro Oy as a "
        "Senior Software Developer since 1 August 2024.\nTampere, 2 June 2026",
        "work_certificate", None, None, None,
    )  # fmt: skip

    facts = _facts(paper)

    # The start is the same, and that she's still there is no news.
    assert list(facts) == ["title:senior software developer"]
    assert facts["title:senior software developer"].now == "Your profile says Software Developer."


def test_a_job_that_is_missing() -> None:
    facts = _facts(_paper("experience letter final (2).pdf"))

    job = facts["item"]
    assert (job.new, job.yes) == ("experience", "Add it")
    assert job.values == {
        "title": "Associate Software Engineer",
        "organization": "Dhanshiri Technologies Ltd.",
        "start_date": "2019-02",
        "end_date": "2021-06",
    }
    assert job.line == (
        "Associate Software Engineer, Dhanshiri Technologies Ltd., February 2019 to June 2021"
    )


def test_a_title_in_another_language() -> None:
    paper = _paper("intyg.pdf")

    fresh, checked = _facts(paper), _facts(paper, checked_at=TODAY)

    assert fresh["item"].now is not None
    assert "in Swedish" in fresh["item"].now
    assert checked["item"].now is None


def test_diplomas() -> None:
    assert [fact.point for fact in _facts(_paper("degree.pdf")).values()] == [
        "Graduated with distinction"
    ]
    studying = _mira()
    degree = next(item for item in studying.items if item.title == "MSc Computer Science")
    degree.end_date, degree.is_current = None, True

    facts = _facts(_paper("degree.pdf"), studying)

    assert facts["dates::2024-06"].now == "Your profile says that you're still studying."
    assert facts["dates::2024-06"].values == {"end_date": "2024-06", "is_current": False}


@pytest.mark.parametrize(
    ("words", "point"),
    [
        ("a CGPA of 3.71 in the scale of 4.00", "Average grade 3.71 out of 4"),
        ("a CGPA of 2.71 in the scale of 4.00", None),
        ("120 ECTS, weighted average 4.32", "Average grade 4.32 out of 5"),
        ("Gesamtnote: 1,6", "Final grade 1.6 on the German scale"),
        ("Gesamtnote: 3,2", None),
        ("GPA 3.9", None),  # Out of what?
    ],
)
def test_only_good_grades_are_offered(words: str, point: str | None) -> None:
    text = f"Tampere University\nTranscript of records\nMSc Computer Science\n{words}"
    paper = Paper("transcript.pdf", text, "transcript", None, None, None)

    points = [fact.point for key, fact in _facts(paper).items() if key.startswith("grade")]

    assert points == ([point] if point else [])


def test_certificates_that_are_missing_or_say_less() -> None:
    paper = _paper("Coursera 8ZQ7KX.pdf")
    link = "https://coursera.org/verify/8ZQ7KX"

    new = _facts(paper, link=link)["item"]

    assert new.new == "certificate"
    assert new.values == {
        "title": "Building Reliable Data Pipelines",
        "organization": "Kelohonka Academy",
        "end_date": "2025-11",
        "url": link,
    }
    short = ProfileItemIn(title="Building reliable data pipelines", organization="Coursera")
    item = ProfileItem(id=7, kind="certificate", position=0, **short.model_dump())
    parts = _mira(items=[*_mira().items, item])

    more = _facts(paper, parts, link=link)["details:end_date:url"]

    assert more.says == "The date is November 2025 and there's a link to check it."
    assert (more.entry, more.yes) == (7, "Add them")


def test_language_levels_only_go_up() -> None:
    better = _facts(_paper("yki todistus.pdf"))["level:fi:b1"]

    assert (better.says, better.now) == ("It shows Finnish at B1.", "Your profile says A2.")
    assert better.line == "Kielitaidon yleisarvio: 3"
    # C1 is on her profile already.
    assert not _facts(_paper("TRF.pdf"))
    new = _facts(_paper("TRF.pdf"), _mira(languages=[]))["level:en:c1"]
    assert (new.now, new.yes) == ("English isn't on your profile.", "Add English, C1")


def test_a_thesis_belongs_to_its_degree() -> None:
    # Her profile says what it was about, so there's nothing to add.
    assert not _facts(_paper("Thesis.pdf"))
    parts = _mira()
    degree = next(item for item in parts.items if item.title == "MSc Computer Science")
    degree.highlights = []

    facts = _facts(_paper("Thesis.pdf"), parts)

    assert [fact.point for fact in facts.values()] == [
        "Thesis: Finding errors in sensor data with Python"
    ]


def test_a_scan_tells_what_its_owner_says() -> None:
    paper = Paper("IMG_1.pdf", "", "other", None, None, None)

    facts = _facts(
        paper, kind="diploma", title="BSc Physics", issuer="Kelohonka University",
        issued_on="2019-05-31", checked_at=TODAY,
    )  # fmt: skip

    assert facts["item"].line == "BSc Physics, Kelohonka University, May 2019"
    assert not _facts(paper)
