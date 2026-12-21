import pytest

from careerpilot.sources.base import Board, NormalizedJob
from careerpilot.sources.urls import JobLink, canonical_url, job_key, parse_job_url


def test_canonical_url_drops_tracking_and_noise() -> None:
    url = "http://www.Example.com/jobs/12/?utm_source=x&gh_jid=12&gh_src=abc#apply"

    assert canonical_url(url) == "https://example.com/jobs/12?gh_jid=12"


TT_HOSTS = frozenset({"career.eficode.com"})


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://job-boards.greenhouse.io/wolt/jobs/7310427?gh_src=x",
            JobLink(Board("greenhouse", "wolt"), "7310427"),
        ),
        (
            "https://boards.eu.greenhouse.io/supermetricsoy/jobs/4567",
            JobLink(Board("greenhouse", "supermetricsoy", "eu"), "4567"),
        ),
        (
            "https://boards.greenhouse.io/embed/job_app?for=relex&token=99",
            JobLink(Board("greenhouse", "relex"), "99"),
        ),
        (
            "https://jobs.lever.co/netlight/DB1DAE89-5298-47F4-9021-55AF495ED747/apply",
            JobLink(Board("lever", "netlight"), "db1dae89-5298-47f4-9021-55af495ed747"),
        ),
        (
            "https://jobs.eu.lever.co/kaiko/08c1f591-5bcc-4f1e-b2b6-dddf40a8bdf9",
            JobLink(Board("lever", "kaiko", "eu"), "08c1f591-5bcc-4f1e-b2b6-dddf40a8bdf9"),
        ),
        (
            "https://jobs.ashbyhq.com/supercell/0a1b2c3d-1111-2222-3333-444455556666/application",
            JobLink(Board("ashby", "supercell"), "0a1b2c3d-1111-2222-3333-444455556666"),
        ),
        (
            "https://happeo.recruitee.com/o/senior-engineer/c/new",
            JobLink(Board("recruitee", "happeo"), "senior-engineer"),
        ),
        (
            "https://siili.teamtailor.com/jobs/8850757-lead-data-architect",
            JobLink(Board("teamtailor", "siili"), "8850757"),
        ),
        (
            "https://career.eficode.com/en/jobs/8890382-growth-marketing-lead",
            JobLink(Board("teamtailor", "career.eficode.com"), "8890382"),
        ),
        ("https://careers.unknown-company.com/jobs/123-engineer", None),
        ("https://job-boards.greenhouse.io/../jobs/1", None),
        ("https://evil_host.recruitee.com/o/x", None),
        ("https://www.linkedin.com/jobs/view/123", None),
        ("ftp://jobs.lever.co/x/y", None),
        ("not a link", None),
    ],
)
def test_parse_job_url(url: str, expected: JobLink | None) -> None:
    assert parse_job_url(url, TT_HOSTS) == expected


def test_job_key_matches_what_the_link_gives() -> None:
    recruitee = NormalizedJob(
        source="recruitee",
        external_id="1966837",
        title="Engineer",
        url="https://happeo.recruitee.com/o/senior-engineer",
        raw={"slug": "senior-engineer"},
    )
    teamtailor = NormalizedJob(
        source="teamtailor",
        external_id="1d39100d-b6c4-4204-a801-bf23da635df4",
        title="Lead Data Architect",
        url="https://siili.teamtailor.com/jobs/8850757-lead-data-architect",
    )
    lever = NormalizedJob(
        source="lever", external_id="ABC-1", title="x", url="https://jobs.lever.co/n/abc-1"
    )

    assert job_key(recruitee) == "senior-engineer"
    assert job_key(teamtailor) == "8850757"
    assert job_key(lever) == "abc-1"
