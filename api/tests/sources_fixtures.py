"""Trimmed copies of what each job board sends, for tests."""

from typing import Any


def greenhouse_job(job_id: int = 4518015009, **overrides: Any) -> dict[str, Any]:
    job = {
        "id": job_id,
        "title": "Senior Data Engineer",
        "absolute_url": f"https://job-boards.greenhouse.io/wolt/jobs/{job_id}",
        "location": {"name": "Helsinki, Finland"},
        "first_published": "2026-11-25T13:39:37-05:00",
        "updated_at": "2026-12-01T10:00:00-05:00",
        "language": "en",
        "company_name": "Wolt",
        "departments": [{"id": 1, "name": "Engineering"}],
        "offices": [{"id": 2, "name": "Helsinki", "location": "Helsinki, Finland"}],
        "metadata": [{"id": 3, "name": "Employment Length", "value": "Full-time"}],
        "content": "&lt;p&gt;Build data pipelines with Python &amp;amp; SQL.&lt;/p&gt;",
    }
    job.update(overrides)
    return job


def lever_posting(posting_id: str = "db1dae89-5298-47f4-9021-55af495ed747") -> dict[str, Any]:
    return {
        "id": posting_id,
        "text": "Machine Learning Engineer",
        "categories": {
            "commitment": "Full time",
            "location": "Stockholm",
            "team": "Data",
            "allLocations": ["Stockholm", "Helsinki"],
        },
        "createdAt": 1764000000000,
        "country": "SE",
        "workplaceType": "hybrid",
        "description": "<div>Join us.</div>",
        "descriptionPlain": "Join us.",
        "lists": [{"text": "What you will do", "content": "<li>Train models</li>"}],
        "additional": "<div>Apply by Friday.</div>",
        "hostedUrl": f"https://jobs.lever.co/netlight/{posting_id}",
        "applyUrl": f"https://jobs.lever.co/netlight/{posting_id}/apply",
    }


def ashby_job(job_id: str = "84a27985-38f0-43aa-a0f3-9bbc93b3b512", **overrides: Any) -> dict:
    job = {
        "id": job_id,
        "title": "Backend Engineer",
        "department": "Engineering",
        "team": "Platform",
        "employmentType": "FullTime",
        "location": "Helsinki",
        "secondaryLocations": [
            {
                "location": "Remote - Europe",
                "address": {"postalAddress": {"addressCountry": "Portugal"}},
            }
        ],
        "publishedAt": "2026-09-29T14:25:17.233+00:00",
        "isListed": True,
        "isRemote": True,
        "workplaceType": "Hybrid",
        "address": {"postalAddress": {"addressLocality": "Helsinki", "addressCountry": "Finland"}},
        "jobUrl": f"https://jobs.ashbyhq.com/supercell/{job_id}",
        "applyUrl": f"https://jobs.ashbyhq.com/supercell/{job_id}/application",
        "descriptionHtml": "<p>Games backend in Go.</p>",
        "descriptionPlain": "Games backend in Go.",
        "compensation": {"compensationTierSummary": None},
    }
    job.update(overrides)
    return job


def recruitee_offer(offer_id: int = 1966837) -> dict[str, Any]:
    return {
        "id": offer_id,
        "slug": "data-analyst",
        "title": "Data Analyst",
        "description": "<p>Analyse product data.</p>",
        "requirements": "<ul><li>SQL</li></ul>",
        "location": "Helsinki, Uusimaa, Finland",
        "country_code": "FI",
        "locations": [
            {"city": "Helsinki", "state": "Uusimaa", "country": "Finland", "country_code": "FI"}
        ],
        "remote": False,
        "hybrid": True,
        "on_site": False,
        "employment_type_code": "fulltime_fixed_term",
        "published_at": "2026-05-29 12:07:10 UTC",
        "careers_url": "https://happeo.recruitee.com/o/data-analyst",
        "careers_apply_url": "https://happeo.recruitee.com/o/data-analyst/c/new",
        "department": "Product",
        "status": "published",
        "company_name": "Happeo",
        "translations": {"en": {"title": "Data Analyst"}},
    }


TEAMTAILOR_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:tt="https://teamtailor.com/locations">
  <channel>
    <title>Siili Solutions</title>
    <link>https://siili.teamtailor.com/jobs</link>
    <item>
      <title>Lead Data Architect</title>
      <description>&lt;p&gt;We make AI real.&lt;/p&gt;</description>
      <pubDate>Mon, 07 Dec 2026 16:41:23 +0200</pubDate>
      <link>https://siili.teamtailor.com/jobs/8850757-lead-data-architect</link>
      <remoteStatus>hybrid</remoteStatus>
      <guid>1d39100d-b6c4-4204-a801-bf23da635df4</guid>
      <tt:locations>
        <tt:location>
          <tt:name>Helsinki</tt:name>
          <tt:city>Helsinki</tt:city>
          <tt:country>Finland</tt:country>
        </tt:location>
        <tt:location>
          <tt:name>Tampere</tt:name>
          <tt:city>Tampere</tt:city>
          <tt:country>Finland</tt:country>
        </tt:location>
      </tt:locations>
      <tt:department>Data</tt:department>
    </item>
    <item>
      <title>Thesis worker, data platforms</title>
      <description>&lt;p&gt;Write your thesis with us.&lt;/p&gt;</description>
      <pubDate>Tue, 08 Dec 2026 09:00:00 +0200</pubDate>
      <link>https://siili.teamtailor.com/jobs/8850800-thesis-worker</link>
      <remoteStatus>none</remoteStatus>
      <guid>2e39100d-b6c4-4204-a801-bf23da635df4</guid>
    </item>
  </channel>
</rss>"""
