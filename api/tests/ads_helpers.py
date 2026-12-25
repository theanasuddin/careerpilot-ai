"""Ads and pages for the tests that read ads from anywhere. The employers and people are made up."""

import json
from datetime import date
from typing import Any

from landswell.ads.look import Look, ad_on_page

TODAY = date(2026, 12, 25)
URL = "https://jobs.example.fi/ad/12345-backend-developer"

# The ad by itself, as most sites write one.
AD = """
<p>Kaarnavene Labs builds software that small harbours use to run their berths and guests. We're
looking for a backend developer to join us in Tampere.</p>
<h3>What you'll do</h3>
<ul>
  <li>Design and build services in Python and PostgreSQL</li>
  <li>Look after them in production with the rest of the team</li>
</ul>
<h3>What we're looking for</h3>
<ul>
  <li>At least three years of experience with backend development</li>
  <li>Good written English</li>
</ul>
<h3>What we offer</h3>
<p>The salary is €4,500 to €5,800 per month. At Kaarnavene Labs, we work hybrid, two days a week at
the office.</p>
<p>Send your application by 17 January 2027. Questions? Call Neea Turunen, Engineering Manager, tel.
+358 40 123 4567.</p>
"""
COMPANY = "Kaarnavene Labs"
TITLE = "Backend Developer"

MENU = """
<nav><a href="/">Home</a><a href="/jobs/it">IT and software</a><a href="/jobs/sales">Sales</a></nav>
"""
COOKIES = f"""
<div id="cookie-consent" class="banner"><h2>We use cookies</h2>
<p>{"We and our partners store information on your device to measure what you read. " * 60}</p>
<button>Accept all</button></div>
"""
OTHER_JOBS = """
<section class="job-page__similar-jobs"><h2>Similar jobs</h2>
<div><a href="/ad/222-frontend-developer">Frontend Developer</a><p>Hiillos Data, Oulu</p></div>
<div><a href="/ad/333-data-engineer">Data Engineer</a><p>Kelopuu Health, Turku</p></div></section>
"""
FOOTER = """
<footer><p>Example Jobs is a job board for people in Finland. Write to us at hello@example.fi or
call 09 123 4567. We're open on weekdays from 9 to 16.</p></footer>
"""


def page(main: str, *, title: str = "", head: str = "", around: bool = True) -> str:
    """A page with everything that stands around an ad."""
    before = MENU + COOKIES if around else ""
    after = OTHER_JOBS + FOOTER if around else ""
    return (
        f"<!doctype html><html><head><title>{title}</title>{head}</head>"
        f'<body class="has-cookie-banner">{before}<main>{main}</main>{after}</body></html>'
    )


def data(**more: Any) -> str:
    """What a page tells search engines about its job. `None` leaves something out."""
    job = {
        "@context": "https://schema.org/",
        "@type": "JobPosting",
        "title": TITLE,
        "description": AD,
        "datePosted": "2026-12-10",
        "validThrough": "2027-01-31T23:59",
        "employmentType": "FULL_TIME",
        "hiringOrganization": {"@type": "Organization", "name": COMPANY},
        "jobLocation": {
            "@type": "Place",
            "address": {
                "@type": "PostalAddress",
                "addressLocality": "Tampere",
                "addressCountry": "FI",
            },
        },
    } | more
    job = {key: value for key, value in job.items() if value is not None}
    return script(job)


def script(content: object) -> str:
    # An end tag in a text would end the script, so sites write it like this.
    said = json.dumps(content).replace("</", "<\\/")
    return f'<script type="application/ld+json">{said}</script>'


def look(html: str, url: str = URL) -> Look:
    return ad_on_page(html.encode(), url, TODAY)
