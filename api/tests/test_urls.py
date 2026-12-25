import pytest

from landswell.sources.base import Board, NormalizedJob
from landswell.sources.urls import (
    JobLink,
    board_page,
    canonical_url,
    job_in_page,
    job_key,
    parse_board_url,
    parse_job_url,
)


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


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://job-boards.greenhouse.io/Wolt?gh_src=x", Board("greenhouse", "wolt")),
        ("https://job-boards.eu.greenhouse.io/wolt/", Board("greenhouse", "wolt", "eu")),
        ("https://boards.greenhouse.io/embed/job_board?for=relex", Board("greenhouse", "relex")),
        ("https://jobs.eu.lever.co/kaiko?team=Data", Board("lever", "kaiko", "eu")),
        ("https://jobs.ashbyhq.com/The%20Company/form", Board("ashby", "The Company")),
        ("https://happeo.recruitee.com", Board("recruitee", "happeo")),
        ("https://siili.teamtailor.com/departments", Board("teamtailor", "siili")),
        ("https://career.eficode.com/people", Board("teamtailor", "career.eficode.com")),
        # One of its jobs is as good as the first page.
        ("https://siili.teamtailor.com/jobs/8850757-architect", Board("teamtailor", "siili")),
        ("https://job-boards.greenhouse.io", None),
        ("https://jobs.ashbyhq.com/", None),
        ("https://evil_host.recruitee.com", None),
        ("https://wolt.com/careers", None),
        ("wolt", None),
    ],
)
def test_parse_board_url(url: str, expected: Board | None) -> None:
    assert parse_board_url(url, TT_HOSTS) == expected


@pytest.mark.parametrize(
    "board",
    [
        Board("greenhouse", "wolt"),
        Board("greenhouse", "wolt", "eu"),
        Board("lever", "netlight"),
        Board("lever", "kaiko", "eu"),
        Board("ashby", "The Company"),
        Board("recruitee", "happeo"),
        Board("teamtailor", "siili"),
        Board("teamtailor", "career.eficode.com"),
    ],
)
def test_the_page_of_a_board_leads_back_to_it(board: Board) -> None:
    assert parse_board_url(board_page(board), TT_HOSTS) == board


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


ON_THEIR_SITE = "https://www.acme.example/careers/job"
NUMBER = "0a1b2c3d-1111-2222-3333-444455556666"


@pytest.mark.parametrize(
    ("url", "page", "board", "key"),
    [
        (
            f"{ON_THEIR_SITE}?gh_jid=55",
            '<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>',
            Board("greenhouse", "acme"),
            "55",
        ),
        (
            f"{ON_THEIR_SITE}?gh_jid=55",
            '<iframe src="https://job-boards.eu.greenhouse.io/embed/job_app?token=55&amp;for=acme">',
            Board("greenhouse", "acme", "eu"),
            "55",
        ),
        (
            f"{ON_THEIR_SITE}?ashby_jid={NUMBER}",
            '<script src="https://jobs.ashbyhq.com/acme/embed?version=2"></script>',
            Board("ashby", "acme"),
            NUMBER,
        ),
        # The one job that the button to apply leads to
        (
            f"{ON_THEIR_SITE}/data-engineer",
            f'<a href="https://jobs.lever.co/acme/{NUMBER}/apply">Apply</a>'
            f'<a href="https://jobs.lever.co/acme/{NUMBER}?utm=x">Read more</a>',
            Board("lever", "acme"),
            NUMBER,
        ),
        # In the data of a page, as JSON writes addresses
        (
            f"{ON_THEIR_SITE}/data-engineer",
            f'{{"apply": "https:\\/\\/jobs.lever.co\\/acme\\/{NUMBER}"}}',
            Board("lever", "acme"),
            NUMBER,
        ),
    ],
)
def test_the_board_behind_a_page(url: str, page: str, board: Board, key: str) -> None:
    assert job_in_page(page.encode(), url) == JobLink(board, key)


@pytest.mark.parametrize(
    ("url", "page"),
    [
        (ON_THEIR_SITE, "<p>No links at all</p>"),
        # Two jobs, so the page is a list.
        (
            ON_THEIR_SITE,
            f'<a href="https://jobs.lever.co/acme/{NUMBER}"></a>'
            f'<a href="https://jobs.lever.co/acme/{NUMBER[:-1]}7"></a>',
        ),
        # Which of the two boards is it?
        (
            f"{ON_THEIR_SITE}?gh_jid=55",
            '<a href="https://boards.greenhouse.io/acme"></a>'
            '<a href="https://boards.greenhouse.io/other"></a>',
        ),
        (f"{ON_THEIR_SITE}?gh_jid=55%27", '<a href="https://boards.greenhouse.io/acme"></a>'),
    ],
)
def test_pages_without_the_job_of_a_board(url: str, page: str) -> None:
    assert job_in_page(page.encode(), url) is None
