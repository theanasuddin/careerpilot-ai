"""Ads that people paste: the bare text, and with what a site has above and below it."""

from string import ascii_lowercase, ascii_uppercase

import pytest

from landswell.ads.employer import clean_name, employer_in, owner_of
from landswell.ads.facts import clean_title, facts_in
from landswell.ads.kind import lists_jobs
from landswell.ads.look import NoAd, ad_in_text
from landswell.ads.plain import text_to_html
from landswell.ads.someone import names_someone
from landswell.ads.terms import employment_type_in, work_mode_in
from landswell.ads.tidy import tidy_html
from landswell.reading.blocks import parse_blocks
from landswell.sources.text import html_to_text
from tests.ads_helpers import AD, COMPANY, TITLE, TODAY

TEXT = html_to_text(tidy_html(AD))

LINKEDIN = f"""
{COMPANY} logo
{COMPANY}
Share
Show more options
{TITLE}
Tampere, Pirkanmaa, Finland · 2 weeks ago · Over 100 people clicked apply
Promoted by hirer · Actively reviewing applicants

Matches your job preferences, workplace type is Hybrid.
Hybrid
Full-time

Easy Apply

Save

About the job
{TEXT}
Set alert for similar jobs
Junior Developer, Tampere, Finland
Set alert
"""
DUUNITORI = f"""
{TITLE}
{COMPANY}
Tampere
Julkaistu 3 päivää sitten
Hae työpaikkaa
Tallenna
{TEXT}
"""
LABELS = f"""
Tehtävänimike: {TITLE}
Työnantaja: {COMPANY}
Sijainti: Tampere
Työsuhteen tyyppi
Vakituinen
Hakuaika päättyy: 17.1.2027 klo 16.00

{TEXT}
"""
ONE_LINE = f"{TITLE} at {COMPANY}, Tampere\n\n{TEXT}"


@pytest.mark.parametrize("text", [LINKEDIN, DUUNITORI, LABELS, ONE_LINE, TEXT])
def test_facts_from_what_people_copy(text: str) -> None:
    look = ad_in_text(text, TODAY)
    ad = look.ad
    assert (ad.title, ad.company) == (TITLE, COMPANY) or text == TEXT
    assert ad.company == COMPANY
    assert ad.title is not None and ad.title.lower() == TITLE.lower()
    assert ad.location is not None and ad.location.startswith("Tampere")
    assert (ad.work_mode, str(ad.closes_on)) == ("hybrid", "2027-01-17")
    assert str(ad.salary) == "€4,500 to €5,800 a month"
    assert ad.language == "en"
    assert not look.closed


@pytest.mark.parametrize("text", [LINKEDIN, DUUNITORI, ONE_LINE])
def test_only_the_ad_is_kept(text: str) -> None:
    """The title and the place stand above it in the app."""
    said = html_to_text(ad_in_text(text, TODAY).ad.html)
    assert said.startswith("Kaarnavene Labs builds software")
    assert said.endswith("+358 40 123 4567.")


@pytest.mark.parametrize(
    ("line", "employer"),
    [
        ("Kaarnavene Labs Oy, Tampere", "Kaarnavene Labs Oy"),
        # It comes up again in the ad, and so do departments and the title.
        ("Kaarnavene, Tampere, Finland", "Kaarnavene"),
        ("Customer Success, Tampere", None),
        ("Backend Platform Developer, Tampere", None),
        ("Hiillos, Tampere", None),
    ],
)
def test_the_employer_beside_the_place(line: str, employer: str | None) -> None:
    text = (
        "Come and build the booking system of Kaarnavene with Customer Success. As a Backend "
        "Platform Developer you work on what small harbours need. " * 2
    )
    ad = ad_in_text(f"Backend Platform Developer\n{line}\n\n{text}", TODAY).ad
    assert (ad.title, ad.company) == ("Backend Platform Developer", employer)
    assert ad.location is not None and ad.location.startswith("Tampere")


def test_an_address_confirms_the_employer() -> None:
    """Its name is in the ad only once, above it, and in the address for questions."""
    text = "Come and build software for harbours, in a team of five that likes to talk. " * 4
    for asks, employer in (("rekry@hiillos.fi", "Hiillos Data"), ("rekry@kelopuu.fi", None)):
        ad = ad_in_text(f"{TITLE}\nHiillos Data\nOulu\n\n{text}\nAsk {asks}", TODAY).ad
        assert (ad.title, ad.company, ad.location) == (TITLE, employer, "Oulu")
    # "SA" can be a department.
    assert ad_in_text(f"{TITLE}\nSA, Oulu\n\n{text} SA, SA", TODAY).ad.company is None


@pytest.mark.parametrize(
    ("above", "mode", "kind"),
    [
        ("Tampere, Finland (Remote)", "remote", None),
        ("Tampere, Pirkanmaa, Finland (On-site)\nPart-time", "onsite", "part_time"),
        ("Full-time | Hybrid | Tampere, Finland", "hybrid", "full_time"),
        ("Location: Tampere, Finland (Hybrid)\nPermanent position", "hybrid", "full_time"),
        ("Tampere, Finland\nInternship, Hybrid work", "hybrid", "internship"),
        # As a model copies the top of a picture
        ("Location: Tampere, Finland \u00b7 Hybrid \u00b7 Full-time", "hybrid", "full_time"),
        (
            "Location: Tampere, Finland\nWork mode: On-site\nEmployment type: Part-time",
            "onsite",
            "part_time",
        ),
        ("Tampere, Finland\nRemote sensing", None, None),
    ],
)
def test_how_someone_works_stands_above_the_ad(
    above: str, mode: str | None, kind: str | None
) -> None:
    begins = "Kaarnavene Labs builds software for small harbours, and it has five people."
    ad = ad_in_text(f"{TITLE}\n{COMPANY}\n{above}\n\n{begins * 3}", TODAY).ad
    assert (ad.work_mode, ad.employment_type) == (mode, kind)
    assert ad.location in ("Tampere, Finland", "Tampere, Pirkanmaa, Finland")
    assert (ad.title, ad.company) == (TITLE, COMPANY)
    assert ad.html.startswith("<p>Kaarnavene Labs builds") == (mode is not None)


@pytest.mark.parametrize(
    ("said", "mode"),
    [
        ("We work in a hybrid model.", "hybrid"),
        ("This is a fully remote role.", "remote"),
        ("Join us at the office in Tampere two or three days a week.", "hybrid"),
        ("Etätyö sopii meille kolmena päivänä viikossa.", "hybrid"),
        ("Vi jobbar på distans två dagar i veckan.", "hybrid"),
        ("Du arbeitest drei Tage pro Woche im Büro.", "hybrid"),
        ("Voit tehdä työn kokonaan etänä.", "remote"),
        ("We work four days a week, fully remote.", "remote"),
        ("You'll build the remote control of a crane.", None),
        ("This role isn't eligible for remote work.", None),
        ("You'll run hybrid workloads on AWS.", None),
        ("We train new people five days a week at the office.", None),
        ("There's a budget for your home office.", None),
    ],
)
def test_where_someone_works_in_a_sentence(said: str, mode: str | None) -> None:
    assert work_mode_in(f"Kaarnavene Labs builds software for harbours. {said}") == mode


@pytest.mark.parametrize(
    ("said", "kind"),
    [
        ("This is a permanent, full-time position.", "full_time"),
        ("This is a full-time, permanent contract in Tampere.", "full_time"),
        ("We're looking for a part-time assistant.", "part_time"),
        ("You'd join us on a fixed-term contract of 12 months.", "contract"),
        ("The position is part-time, 20 hours a week.", "part_time"),
        ("Työ on vakituinen ja kokoaikainen.", "full_time"),
        ("Tarjoamme määräaikaisen työsuhteen.", "contract"),
        ("Tjänsten är en tillsvidareanställning på heltid.", "full_time"),
        ("We're looking for a full-time contract manager.", "full_time"),
        ("We're looking for part-time and full-time assistants.", None),
        ("The benefits are for full-time employees.", None),
        ("You'll find permanent fixes for incidents.", None),
    ],
)
def test_how_long_someone_works_in_a_sentence(said: str, kind: str | None) -> None:
    assert employment_type_in(f"Kaarnavene Labs builds software for harbours. {said}") == kind


GLUED = (
    "THE TEAMWe're five people who build the booking service of 140 harbours, from the first "
    "sketch to the calls at night.What you'll doBuild services in Python and PostgreSQL.Look after "
    "them on AWS with TerraformCoach two junior developersWhat we're looking forAt least three "
    "years of backend work with Python or JavaScriptExperience with APIs and CI/CDFluent English. "
    "Finnish is a plusWhat we offerA salary of 4,500 to 5,400 euros a month.Two days a week at our "
    "office in Tampere, the rest where you like. Read more about us on LinkedIn.Sound good?Send "
    "your CV by 24 January 2027. Questions? Ask our CTO, who has a B.Sc. from Oulu and answers "
    "within a day."
)


def test_lines_that_a_site_has_stuck_together() -> None:
    blocks = [(block.kind, block.text) for block in parse_blocks(text_to_html(GLUED))]
    assert blocks == [
        ("heading", "THE TEAM"),
        (
            "paragraph",
            "We're five people who build the booking service of 140 harbours, from the first "
            "sketch to the calls at night.",
        ),
        ("heading", "What you'll do"),
        ("item", "Build services in Python and PostgreSQL."),
        ("item", "Look after them on AWS with Terraform"),
        ("item", "Coach two junior developers"),
        ("heading", "What we're looking for"),
        ("item", "At least three years of backend work with Python or JavaScript"),
        ("item", "Experience with APIs and CI/CD"),
        ("item", "Fluent English. Finnish is a plus"),
        ("heading", "What we offer"),
        ("item", "A salary of 4,500 to 5,400 euros a month."),
        (
            "item",
            "Two days a week at our office in Tampere, the rest where you like. Read more about "
            "us on LinkedIn.",
        ),
        ("item", "Sound good?"),
        (
            "item",
            "Send your CV by 24 January 2027. Questions? Ask our CTO, who has a B.Sc. from Oulu "
            "and answers within a day.",
        ),
    ]


def test_a_long_paragraph_stays_in_one_piece() -> None:
    names = "We use JavaScript, PostgreSQL, SmartCraft, LinkedIn, iOS and the APIs of WeWork. " * 9
    assert text_to_html(names) == f"<p>{names.strip()}</p>"


def test_bold_letters_from_linkedin() -> None:
    bold = {ord(letter): 0x1D5D4 + index for index, letter in enumerate(ascii_uppercase)}
    bold |= {ord(letter): 0x1D5EE + index for index, letter in enumerate(ascii_lowercase)}
    said = f"{TITLE}\n\n{TEXT}".translate(bold)
    ad = ad_in_text(said, TODAY, html=f"<p>{said}</p>").ad
    assert ad.title == TITLE and "Design and build services in Python" in ad.html


def test_headings_and_lists_in_a_plain_text() -> None:
    ad = ad_in_text(TEXT, TODAY).ad
    assert "<h3>What we're looking for</h3><ul><li>At least three years" in ad.html


def test_the_formatted_copy_of_a_browser() -> None:
    html = f"<meta charset='utf-8'><div>{AD}</div>"
    assert "<li>Good written English</li>" in ad_in_text(TEXT, TODAY, html=html).ad.html
    # One that says something else isn't used.
    ad = ad_in_text(TEXT, TODAY, html="<p>Something else that was in the clipboard</p>").ad
    assert "clipboard" not in ad.html and "Good written English" in ad.html


@pytest.mark.parametrize(("text", "why"), [("Too short", "too_short"), ("x " * 30_000, "too_long")])
def test_texts_that_cannot_be_an_ad(text: str, why: str) -> None:
    with pytest.raises(NoAd) as caught:
        ad_in_text(text, TODAY)
    assert caught.value.why == why


# The employer


@pytest.mark.parametrize(
    ("text", "employer"),
    [
        (
            "About Tuulikello Energy\nTuulikello Energy builds wind farms. We value curiosity.",
            "Tuulikello Energy",
        ),
        (
            "Pikkulokki Logistics is looking for a data engineer. At Pikkulokki Logistics, you "
            "work with parcels. Join Pikkulokki Logistics today.",
            "Pikkulokki Logistics",
        ),
        (
            "Haemme Suopursu Systems Oy:lle kehittäjää. Suopursu Systems Oy on kasvava talo. "
            "Kysy lisää: rekry@suopursu.fi",
            "Suopursu Systems",
        ),
        (
            "Vi söker en utvecklare. Hiillos Data söker dig som gillar data. På Hiillos Data "
            "jobbar vi nära kunden.",
            "Hiillos Data",
        ),
        # Tools and customers are named often too.
        (
            "We use Kubernetes. Kubernetes is a plus. Kubernetes runs all we have. Experience "
            "with Kubernetes and Python.",
            None,
        ),
        ("We're a small team in Oulu and we need a developer who knows React.", None),
    ],
)
def test_the_employer_from_the_words_of_the_ad(text: str, employer: str | None) -> None:
    assert employer_in(text) == employer


def test_the_page_can_say_who_it_is() -> None:
    text = "Kelopuu cares for patients. Work with Kelopuu doctors and nurses."
    assert employer_in(text, hints=["Kelopuu Health"]) is None
    assert employer_in(text, hints=["Kelopuu", "jobs"]) == "Kelopuu"


@pytest.mark.parametrize(
    ("site", "names", "owner"),
    [
        ("careers.kelopuu.fi", ["Tampere", "Kelopuu"], "Kelopuu"),
        ("kelopuuhealth.teamtailor.com", ["Kelopuu Health"], "Kelopuu Health"),
        ("duunitori.fi", ["Duunitori"], None),
        ("jobs.example.fi", ["Kelopuu Health"], None),
    ],
)
def test_whose_site_it_is(site: str, names: list[str], owner: str | None) -> None:
    assert owner_of(site, names) == owner


# The title and the place


@pytest.mark.parametrize(
    ("said", "title"),
    [
        ("Backend Developer (m/w/d)", "Backend Developer"),
        ("Backend Developer - Kaarnavene Labs", "Backend Developer"),
        ("Kaarnavene Labs: Backend Developer", "Backend Developer"),
        ("Backend Developer at Kaarnavene Labs Oy", "Backend Developer"),
        ("  Senior   Data Engineer,", "Senior Data Engineer"),
        ("Head of Kaarnavene Labs", "Head of Kaarnavene Labs"),
    ],
)
def test_titles_without_what_a_site_adds(said: str, title: str) -> None:
    assert clean_title(said, COMPANY) == title


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("We're looking for an experienced data engineer to join us.", "Data engineer"),
        ("As a Senior Backend Developer, you build our services.", "Senior Backend Developer"),
        ("We are hiring two frontend developers for our team in Oulu.", "Frontend developers"),
        ("Vi söker en Systemutvecklare till vårt team i Vasa.", "Systemutvecklare"),
        ("Hello and welcome to our small company in the woods.", None),
    ],
)
def test_the_title_in_a_sentence(text: str, title: str | None) -> None:
    assert facts_in(text).title == title


@pytest.mark.parametrize(
    ("text", "place"),
    [
        ("Location: Helsinki or Turku", "Helsinki or Turku"),
        ("Location\nKöln, Germany", "Köln, Germany"),
        ("Data Engineer | Oulu", "Oulu"),
        ("Data Engineer, Stockholm", "Stockholm"),
        ("Työskentelet toimistollamme Tampereella.", "Tampere, Finland"),
        ("The role is based in Espoo.", "Espoo, Finland"),
        ("Location: you can work from anywhere in the world", "Worldwide"),
        ("Location: Globally remote role", "Worldwide"),
        ("Location: this is a remote role in every time zone", None),
        ("Location: the role can be based anywhere in Europe", "Europe"),
        ("Our customers are in London and Paris.", None),
        # Behind the employer or a street
        ("Data Engineer\nKaarnavene Labs, Tampere, Finland", "Tampere, Finland"),
        ("Data Engineer\nKaarnavene Labs | Finland", "Finland"),
        ("Data Engineer\nKeilaranta 5, Espoo", "Espoo"),
        ("We're a small team, Tampere is our home.", None),
    ],
)
def test_places(text: str, place: str | None) -> None:
    assert facts_in(text).location == place


@pytest.mark.parametrize(
    ("heading", "is_a_list"),
    [
        ("Software Engineer Jobs in Helsinki", True),
        ("100+ työpaikkaa", True),
        ("Current openings at Kelopuu Health", True),
        ("Offene Stellen", True),
        ("Our open positions", True),
        ("Backend Developer", False),
        ("Job Coach", False),
        ("Head of Careers Services", False),
        ("Developer, Jobs Platform", False),
    ],
)
def test_headings_of_lists(heading: str, is_a_list: bool) -> None:
    assert lists_jobs(heading) is is_a_list


@pytest.mark.parametrize(
    "title",
    [
        "Senior Backend Developer (Go)",
        "Head of Data",
        "Verkkokaupan asiantuntija",
        "Etsimme asiantuntijoita ja kehittäjiä",
        "Systemutvecklare till Uppsala",
        "Softwareentwickler:in (m/w/d)",
        "Kommunikationskonsult",
        "Summer internship 2027",
        "Diplomityö: koneoppiminen satamissa",
        "RVP, Nordics",
        "Lead, Data Platform",
    ],
)
def test_titles_with_a_word_for_someone(title: str) -> None:
    assert names_someone(title)


@pytest.mark.parametrize(
    "heading",
    [
        "Harbours begin with you",
        "Lead the change",
        "Build the future of shipping",
        "Life at Kaarnavene",
        "RSVP",
        "Headless commerce",
        "Tule meille töihin",
        "Karriere bei uns",
    ],
)
def test_headings_without_one(heading: str) -> None:
    assert not names_someone(heading)


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("Business, Sales & Marketing", None),
        ("Senior Backend Developer", None),
        ("Pikkulokki Logistics", "Pikkulokki Logistics"),
        ("Venemaster", "Venemaster"),
    ],
)
def test_what_can_be_an_employer(said: str, name: str | None) -> None:
    assert clean_name(said) == name


# HTML


@pytest.mark.parametrize(
    ("html", "tidy"),
    [
        ("<div><div>Location</div><div>Oulu</div></div>", "<p>Location</p><p>Oulu</p>"),
        (
            "<table><tr><th>Location:</th><td>Oulu</td></tr></table>",
            "<p>Location: Oulu</p>",
        ),
        ("<dl><dt>Location</dt><dd>Oulu</dd></dl>", "<p>Location: Oulu</p>"),
        ("<div><span>Location</span><span>Oulu</span></div>", "<p>Location: Oulu</p>"),
        ("<div><span>Oulu</span><span>Full-time</span></div>", "<p>Oulu · Full-time</p>"),
        # Word cuts words in two.
        ("<p><span>back</span><span>end</span></p>", "<p>backend</p>"),
        ("<div>Skills:<br>- Go<br>- SQL</div>", "<h3>Skills:</h3><ul><li>Go</li><li>SQL</li></ul>"),
        ("<div>One<br><br>Two<br>and more</div>", "<p>One</p><p>Two<br>and more</p>"),
        (
            "<ul><li>One<ul><li>Inside</li></ul></li><li><p>Two</p><p>more</p></li></ul>",
            "<ul><li>One<ul><li>Inside</li></ul></li><li>Two<br>more</li></ul>",
        ),
        ("<h3><button>What you bring</button></h3><p>Go</p>", "<h3>What you bring</h3><p>Go</p>"),
        ("<p>Fast <b>and </b>good</p><p>&nbsp;</p>", "<p>Fast <strong>and</strong> good</p>"),
        ("", ""),
        ("<!-- nothing -->", ""),
    ],
)
def test_the_structure_of_html(html: str, tidy: str) -> None:
    assert tidy_html(html) == tidy


def test_hidden_parts() -> None:
    """What opens with a click is long, and what's hidden for good isn't."""
    part = "<p>You bring years of experience and a good sense of what matters. </p>" * 12
    assert "years of experience" in tidy_html(
        f'<p>Hello</p><div style="display: none">{part}</div>'
    )
    assert "Seen" not in tidy_html("<p>Hello</p><p hidden>Seen by nobody</p>")


def test_a_text_that_was_typed_line_by_line() -> None:
    typed = "\n\n".join(TEXT.split("\n\n"))
    html = tidy_html(f"<div style='white-space: pre-line'>{typed}</div>")
    assert "<h3>What we're looking for</h3><ul>" in html


def test_plain_text_without_blank_lines_still_has_sections() -> None:
    html = text_to_html(
        "What you bring\nStrong experience in SQL\nGood communication skills\n"
        "What we offer\nHealth insurance\nLunch"
    )
    assert html == (
        "<h3>What you bring</h3><ul><li>Strong experience in SQL</li>"
        "<li>Good communication skills</li></ul>"
        "<h3>What we offer</h3><ul><li>Health insurance</li><li>Lunch</li></ul>"
    )


def test_wrapped_lines_are_joined_and_text_is_escaped() -> None:
    html = text_to_html(
        "We build tools for\nengineers who like\nsmall & fast <things>.\n\n"
        "Requirements:\n- Python and\n  some patience\n- SQL"
    )
    assert html == (
        "<p>We build tools for engineers who like small &amp; fast &lt;things&gt;.</p>"
        "<h3>Requirements:</h3><ul><li>Python and some patience</li><li>SQL</li></ul>"
    )
