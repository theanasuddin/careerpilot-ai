"""Ads on web pages: with the data that sites keep for search engines, and without it."""

from datetime import date

import pytest

from landswell.ads.kind import is_a_front_page
from landswell.ads.look import NoAd, decoded
from landswell.reading.people import Contact
from landswell.sources.text import html_to_text
from tests.ads_helpers import AD, COMPANY, COOKIES, TITLE, data, look, page, script

HEADER = f"""
<div class="job-header"><a href="/company/77">{COMPANY}</a><h1>{TITLE}</h1>
<span>Tampere, Finland</span><span>Published 3 days ago</span><button>Apply now</button></div>
"""
TEXT = html_to_text(AD)


def test_an_ad_with_data() -> None:
    ad = look(page(f"<h1>{TITLE}</h1><p>Loading the ad</p>", head=data())).ad
    assert (ad.title, ad.company, ad.location) == (TITLE, COMPANY, "Tampere, Finland")
    assert (ad.work_mode, ad.employment_type) == ("hybrid", "full_time")
    assert ad.published_on == date(2026, 12, 10)
    # The ad's own words go before the day that a site filled in.
    assert ad.closes_on == date(2027, 1, 17)
    assert str(ad.salary) == "€4,500 to €5,800 a month"
    assert ad.contacts == [Contact("Neea Turunen", "Engineering Manager", None, "+358 40 123 4567")]
    assert "<h3>What we're looking for</h3>" in ad.html


def test_an_ad_without_data() -> None:
    """The same, from what people see on the page."""
    title = f"{TITLE} - {COMPANY} | Example Jobs"
    ad = look(page(HEADER + AD, title=title)).ad
    assert (ad.title, ad.company, ad.location) == (TITLE, COMPANY, "Tampere, Finland")
    assert ad.closes_on == date(2027, 1, 17)
    assert str(ad.salary) == "€4,500 to €5,800 a month"
    assert [person.name for person in ad.contacts] == ["Neea Turunen"]
    text = html_to_text(ad.html)
    assert text.split() == TEXT.split()


@pytest.mark.parametrize(
    "markup",
    [
        # Several nodes in one script, which point at each other
        script(
            {
                "@graph": [
                    {"@type": "WebPage", "name": "A page"},
                    {"@type": "Organization", "@id": "#employer", "name": COMPANY},
                    {
                        "@type": ["JobPosting", "Thing"],
                        "title": TITLE,
                        "description": AD,
                        "hiringOrganization": {"@id": "#employer"},
                    },
                ]
            }
        ),
        # HTML written as text, once and twice
        data(description=AD.replace("<", "&lt;").replace(">", "&gt;")),
        data(description=AD.replace("<", "&amp;lt;").replace(">", "&amp;gt;")),
        # A comma too many, and real line breaks in a text
        data().replace("}</script>", ",}</script>").replace("\\n", "\n"),
        # Commented out for old browsers
        data().replace(">{", "><!--\n{").replace("}</script>", "}\n--></script>"),
        script([{"@type": "BreadcrumbList"}, {"@type": "http://schema.org/JobPosting"}]) + data(),
        # On the page itself
        f"""<div itemscope itemtype="https://schema.org/JobPosting">
        <h1 itemprop="title">{TITLE}</h1>
        <span itemprop="hiringOrganization" itemscope itemtype="https://schema.org/Organization">
        <span itemprop="name">{COMPANY}</span></span>
        <div itemprop="description">{AD}</div></div>""",
        f"""<div vocab="https://schema.org/" typeof="JobPosting">
        <h1 property="title">{TITLE}</h1>
        <span property="hiringOrganization" typeof="Organization">
        <span property="name">{COMPANY}</span></span>
        <div property="description">{AD}</div></div>""",
    ],
)
def test_the_ways_sites_write_their_data(markup: str) -> None:
    ad = look(page(f"<p>The ad comes here.</p>{markup}")).ad
    assert (ad.title, ad.company) == (TITLE, COMPANY)
    assert "<li>Good written English</li>" in ad.html


@pytest.mark.parametrize(
    ("more", "place", "mode"),
    [
        (
            {"jobLocation": [{"address": {"addressLocality": town}} for town in ("Oulu", "Turku")]},
            "Oulu; Turku",
            "hybrid",
        ),
        ({"jobLocation": {"address": "Hämeenkatu 1, Tampere"}}, "Hämeenkatu 1, Tampere", "hybrid"),
        (
            {"jobLocation": {"address": {"addressLocality": "HELSINKI", "addressCountry": "FIN"}}},
            "Helsinki, FIN",
            "hybrid",
        ),
        # A label that slipped into the data
        (
            {"jobLocation": {"address": {"addressLocality": "Sijainti Helsinki"}}},
            "Helsinki",
            "hybrid",
        ),
        (
            {
                "jobLocation": None,
                "jobLocationType": "TELECOMMUTE",
                "applicantLocationRequirements": {"@type": "Country", "name": "Finland"},
            },
            "Finland",
            "remote",
        ),
    ],
)
def test_places(more: dict[str, object], place: str, mode: str) -> None:
    ad = look(page("", head=data(**more))).ad
    assert (ad.location, ad.work_mode) == (place, mode)


def test_salary_in_the_data() -> None:
    plain = AD.replace("The salary is €4,500 to €5,800 per month. ", "")
    pay = {
        "@type": "MonetaryAmount",
        "currency": "EUR",
        "value": {"minValue": 52000, "maxValue": 64000, "unitText": "YEAR"},
    }
    ad = look(page("", head=data(description=plain, baseSalary=pay))).ad
    assert str(ad.salary) == "€52,000 to €64,000 a year"
    # Zeros stand for nothing.
    nothing = {"currency": "EUR", "value": {"minValue": 0, "maxValue": 0, "unitText": "HOUR"}}
    assert look(page("", head=data(description=plain, baseSalary=nothing))).ad.salary is None


def test_the_day_from_the_data_when_the_ad_names_none() -> None:
    plain = AD.replace("Send your application by 17 January 2027. ", "")
    assert look(page("", head=data(description=plain))).ad.closes_on == date(2027, 1, 31)


def test_more_fields_than_the_description() -> None:
    more = {
        "qualifications": "<ul><li>Experience with Kubernetes in production for a year</li></ul>",
        # Once more what the description has says nothing new.
        "responsibilities": "Design and build services in Python and PostgreSQL",
    }
    ad = look(page("", head=data(**more))).ad
    assert "<h3>Qualifications</h3><ul><li>Experience with Kubernetes" in ad.html
    assert "Responsibilities" not in ad.html


def test_data_that_only_has_the_beginning() -> None:
    """The page has the whole ad then."""
    short = "Kaarnavene Labs builds software that small harbours use."
    ad = look(page(HEADER + AD, head=data(description=short))).ad
    assert "Good written English" in ad.html
    assert ad.company == COMPANY


def test_the_job_among_several() -> None:
    other = script({"@type": "JobPosting", "title": "Designer", "description": "<p>Other</p>"})
    assert look(page(f"<h1>{TITLE}</h1>", head=other + data())).ad.title == TITLE
    mine = data(url="https://jobs.example.fi/ad/12345-backend-developer?utm_source=x")
    assert look(page("<h1>Jobs</h1>", head=other + mine)).ad.title == TITLE


# Pages without an ad

JOBS = "".join(
    f'<li><a href="/ad/{number}-{title.lower().replace(" ", "-")}"><h3>{title}</h3>'
    f"<p>{company}</p></a></li>"
    for number, (title, company) in enumerate(
        [
            ("Backend Developer", "Kaarnavene Labs"),
            ("Data Engineer", "Hiillos Data"),
            ("Product Designer", "Kelopuu Health"),
            ("Test Engineer", "Tuulikello Energy"),
        ],
        1001,
    )
)


def why_not(html: str) -> NoAd:
    with pytest.raises(NoAd) as caught:
        look(html, "https://jobs.example.fi/jobs/it")
    return caught.value


@pytest.mark.parametrize(
    "heading",
    [
        "4 open positions",
        "Software jobs in Helsinki",
        "Avoimet työpaikat",
        "23 jobs across all teams and 1 location",
        "Lediga jobb",
        "Careers",
        "Open jobs",
        "Business Operations - 2 positions",
        "Hallinnon työpaikat",
        "Katso avoimet työpaikat ja löydä uusi työ jo tänään",
        "Etsi 157 avoimen työpaikan joukosta",
        "Remote Python Jobs",
        "Kesätyöpaikat 2027",
    ],
)
def test_a_list_of_jobs(heading: str) -> None:
    problem = why_not(page(f"<h1>{heading}</h1><ul>{JOBS}</ul>"))
    assert problem.why == "list"
    assert [job.title for job in problem.jobs] == [
        "Backend Developer",
        "Data Engineer",
        "Product Designer",
        "Test Engineer",
    ]
    assert problem.jobs[0].url == "https://jobs.example.fi/ad/1001-backend-developer"
    assert str(problem).endswith("Which one do you mean?")


def test_a_list_with_data_about_each_job() -> None:
    """One of them has a title that's in the heading too. The page isn't about it."""
    jobs = [
        {"@type": "JobPosting", "title": title, "url": f"https://jobs.example.fi/ad/{number}"}
        for number, title in enumerate(["Software Engineer", "Data Engineer", "Designer"], 1)
    ]
    problem = why_not(page("<h1>Software Engineer Jobs in Helsinki</h1>", head=script(jobs)))
    assert problem.why == "list"
    assert [job.url[-1] for job in problem.jobs] == ["1", "2", "3"]


def test_articles_about_jobs_are_not_jobs() -> None:
    """The list itself only comes in a browser, and the page has links to articles beside it."""
    articles = "".join(
        f'<li><a href="/blog/jobs/{name}-developer-guide">{name.title()} Developer</a></li>'
        for name in ("backend", "frontend", "mobile")
    )
    assert why_not(page(f"<h1>Jobs in Helsinki</h1><ul>{articles}</ul>")).jobs == []


def test_cards_with_a_link_that_says_nothing() -> None:
    cards = "".join(
        f'<div class="card"><h3>{title} Engineer</h3><p>Tampere</p>'
        f'<a href="/ad/{title.lower()}-engineer-2027">Read more</a></div>'
        for title in ("Backend", "Data", "Test")
    )
    problem = why_not(page(f"<h1>Open positions</h1>{cards}"))
    assert [job.title for job in problem.jobs] == [
        "Backend Engineer",
        "Data Engineer",
        "Test Engineer",
    ]


@pytest.mark.parametrize(
    ("html", "why"),
    [
        (page('<div id="root"></div>', title=TITLE, around=False), "empty"),
        (page("<h1>Vahvistus vaaditaan</h1><p>Osoita, että et ole robotti.</p>"), "wall"),
        (page("<h1>Just a moment...</h1><p>Checking your browser</p>", around=False), "wall"),
        (page(f"<h1>{TITLE}</h1><p>This position is no longer active.</p>"), "closed"),
        (page(f"<h1>{TITLE}</h1><p>Valitettavasti hakuaika on päättynyt.</p>"), "closed"),
        (
            page("<h1>Our story</h1>" + "<p>We were founded by two sailors in 1998.</p>" * 20),
            "other",
        ),
        ("", "empty"),
    ],
)
def test_other_pages(html: str, why: str) -> None:
    assert why_not(html).why == why


@pytest.mark.parametrize(
    ("line", "closed"),
    [
        ("This job is no longer accepting applications.", True),
        ("Hakuaika on päättynyt.", True),
        ("Tjänsten är tillsatt.", True),
        ("We close the ad when the position has been filled.", False),
        ("Applications are open until the position is filled.", False),
    ],
)
def test_whether_a_job_is_still_open(line: str, closed: bool) -> None:
    assert look(page(f"{HEADER}<p>{line}</p>{AD}")).closed is closed


def test_a_last_day_that_has_passed() -> None:
    assert look(page(HEADER + AD.replace("17 January 2027", "17 December 2026"))).closed


# What a careers page has: every sign of an ad, only not the headings.
CAREERS = """
<h2>Why Kaarnavene Labs</h2>
<p>We're looking for people with experience and curiosity. You will learn new skills every day, and
your work has a purpose: small harbours that run by themselves.</p>
<h2>Our benefits</h2>
<p>A good salary, healthcare and a bicycle. Most of us have a degree, and many haven't.</p>
<p>We work in two small houses by the water, and from home when the wind is too strong.</p>
<h2>How to apply</h2><p>Send us your CV, also when nothing fits you right now.</p>
"""


@pytest.mark.parametrize("address", ["/en/careers", "/avoimet-tyopaikat/", "/", "/about/people"])
def test_a_careers_page_is_no_ad(address: str) -> None:
    with pytest.raises(NoAd) as caught:
        look(page(f"<h1>Harbours begin with you</h1>{CAREERS}"), f"https://example.fi{address}")
    if address == "/about/people":
        assert caught.value.why == "other"
    else:
        assert caught.value.why == "list" and "Open the job you mean" in str(caught.value)


def test_one_job_on_a_careers_page() -> None:
    """A small employer can have its only ad there, and an ad can have a title of its own kind."""
    one = page(f"<h1>{TITLE}</h1>{AD}")
    assert look(one, "https://example.fi/careers").ad.title == TITLE
    other = page(f"<h1>Growth and Partnerships</h1>{AD}")
    assert look(other).ad.title == "Growth and Partnerships"
    with pytest.raises(NoAd):
        look(other, "https://example.fi/careers")


@pytest.mark.parametrize(
    ("address", "is_one"),
    [
        ("", True),
        ("/", True),
        ("/?language=en", True),
        ("/en/careers", True),
        ("/careers.html", True),
        ("/fi/avoimet-ty%C3%B6paikat/", True),
        ("/remote-python-jobs", True),
        ("/careers?gh_jid=4567123", False),
        ("/#/job/123", False),
        ("/careers/backend-developer", False),
        ("/jobs/4567123", False),
        ("/tyopaikat/kesatyontekija-tampere", False),
    ],
)
def test_where_the_part_about_jobs_begins(address: str, is_one: bool) -> None:
    assert is_a_front_page(f"https://example.fi{address}") is is_one


# What pages are made of


def test_a_page_built_from_boxes() -> None:
    """No paragraphs, no lists and no headings, only boxes."""
    boxes = """
    <div class="x1"><div>Backend Developer</div>
    <div><span>Company</span><span>Kaarnavene Labs</span></div>
    <div><span>Location</span><span>Tampere</span></div></div>
    <div class="x2"><div>What you'll do</div>
    <div>Design and build services that small harbours use to run their berths and guests.</div>
    <div>What we're looking for</div>
    <div>Three years of experience with Python</div><div>Good written English</div>
    <div>Send us your application and tell us how you'd like to work with us.</div></div>
    """
    ad = look(page(boxes, title="Backend Developer | Example Jobs")).ad
    assert (ad.title, ad.company, ad.location) == (TITLE, COMPANY, "Tampere")
    assert "<h3>What you'll do</h3><p>Design and build services" in ad.html


def test_a_cookie_notice_longer_than_the_ad() -> None:
    assert len(COOKIES) > 3 * len(AD)
    assert "partners" not in look(page(HEADER + AD, title=TITLE)).ad.html


def test_the_owner_of_a_careers_site() -> None:
    """The ad doesn't say who it's from, but the site does."""
    ad = AD.replace("Kaarnavene Labs builds", "We build").replace("At Kaarnavene Labs, we", "We")
    title = f"{TITLE} | {COMPANY}"
    found = look(page(f"<h1>{TITLE}</h1>{ad}", title=title), "https://careers.kaarnavene.fi/1").ad
    assert found.company == COMPANY
    assert look(page(f"<h1>{TITLE}</h1>{ad}", title=title)).ad.company is None


def test_a_job_site_is_not_the_employer() -> None:
    """The name in the address alone is only where the ad is."""
    ad = AD.replace("Kaarnavene Labs builds", "We build").replace("At Kaarnavene Labs, we", "We")
    html = page(f"<h1>{TITLE}</h1>{ad}", title=f"{TITLE} | Jobs in Helsinki")
    for site in ("jobsinhelsinki.com", "hiiskunta.fi"):
        assert look(html, f"https://{site}/jobs/1234").ad.company is None


def test_encodings() -> None:
    said = "Työpaikka: kehittäjä"
    assert decoded(said.encode()) == said
    assert decoded(said.encode("latin-1"), "iso-8859-1") == said
    assert decoded(f'<meta charset="iso-8859-1">{said}'.encode("latin-1")).endswith(said)
    # It says one thing and is another.
    assert decoded(said.encode(), "iso-8859-1") == said
    assert decoded(said.encode("cp1252"), "no-such-thing") == said


def test_nothing_dangerous_gets_through() -> None:
    bad = f"""{AD}<p onclick="steal()">Hello <a href="javascript:steal()">you</a></p>
    <script>steal()</script><iframe src="https://evil.example"></iframe>
    <img src=x onerror=steal()>"""
    for html in (page(HEADER + bad), page("", head=data(description=bad))):
        found = look(html).ad.html
        assert "steal" not in found and "evil" not in found and "<img" not in found
