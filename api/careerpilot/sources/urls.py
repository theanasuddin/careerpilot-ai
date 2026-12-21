"""Job links: one stable form for comparing them, and which board a pasted link belongs to."""

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from careerpilot.sources.base import Board, NormalizedJob, Region

# Query parameters that only say where a click came from.
_TRACKING = re.compile(
    r"^(utm_.*|gh_src|source|src|ref|referrer|lever-source(\[\])?|lever-origin|trk|"
    r"trackingid|fbclid|gclid|msclkid|mc_cid|mc_eid|_hsenc|_hsmi|hs.*|campaign|medium|"
    r"ashby_jid_source|jobboard|board)$",
    re.IGNORECASE,
)


def canonical_url(url: str) -> str:
    """The same job link with tracking, "www.", fragments and trailing slashes removed."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    if parts.port and parts.port not in (80, 443):
        host = f"{host}:{parts.port}"
    query = sorted(
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=False)
        if not _TRACKING.match(key)
    )
    path = re.sub(r"/{2,}", "/", parts.path).rstrip("/") or "/"
    return urlunsplit(("https", host, path, urlencode(query), ""))


@dataclass(frozen=True)
class JobLink:
    """A pasted link resolved to a board, plus the key that finds the job on it."""

    board: Board
    key: str


_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_SEGMENT = r"[A-Za-z0-9][A-Za-z0-9._%-]*"
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?")
_GREENHOUSE_HOSTS: dict[str, Region] = {
    "boards.greenhouse.io": "us",
    "job-boards.greenhouse.io": "us",
    "boards.eu.greenhouse.io": "eu",
    "job-boards.eu.greenhouse.io": "eu",
}
_LEVER_HOSTS: dict[str, Region] = {"jobs.lever.co": "us", "jobs.eu.lever.co": "eu"}


def parse_job_url(url: str, teamtailor_hosts: frozenset[str] = frozenset()) -> JobLink | None:
    """Read a job link from Greenhouse, Lever, Ashby, Recruitee or Teamtailor.

    Teamtailor sites on an employer's own domain are only recognised when that domain is
    already a known board (`teamtailor_hosts`), so we never fetch arbitrary hosts.
    """
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    host = parts.hostname.lower().removeprefix("www.")
    path = unquote(parts.path)
    query = dict(parse_qsl(parts.query))

    if host in _GREENHOUSE_HOSTS:
        region = _GREENHOUSE_HOSTS[host]
        if match := re.fullmatch(rf"/({_SEGMENT})/jobs/(\d+)/?", path):
            return JobLink(Board("greenhouse", match[1].lower(), region), match[2])
        if path.startswith("/embed/job_app") and query.get("for") and query.get("token"):
            return JobLink(Board("greenhouse", query["for"].lower(), region), query["token"])
        return None
    if host in _LEVER_HOSTS:
        if match := re.fullmatch(rf"/({_SEGMENT})/({_UUID})(/apply)?/?", path):
            return JobLink(Board("lever", match[1].lower(), _LEVER_HOSTS[host]), match[2].lower())
        return None
    if host == "jobs.ashbyhq.com":
        if match := re.fullmatch(rf"/([^/]+)/({_UUID})(/application)?/?", path):
            return JobLink(Board("ashby", match[1]), match[2].lower())
        return None
    if host.endswith(".recruitee.com"):
        token = host.removesuffix(".recruitee.com")
        if _LABEL.fullmatch(token) and (
            match := re.fullmatch(rf"/o/({_SEGMENT})(/c/new)?/?", path)
        ):
            return JobLink(Board("recruitee", token), match[1].lower())
        return None
    if host.endswith(".teamtailor.com") or host in teamtailor_hosts:
        token = host.removesuffix(".teamtailor.com") if host.endswith(".teamtailor.com") else host
        if host not in teamtailor_hosts and not _LABEL.fullmatch(token):
            return None
        if match := re.fullmatch(r"(/[a-z]{2}(-[a-z]{2})?)?/jobs/(\d+)(-[^/]*)?/?", path):
            return JobLink(Board("teamtailor", token), match[3])
        return None
    return None


def job_key(job: NormalizedJob) -> str:
    """What `parse_job_url` returns as the key for this job's own link."""
    if job.source == "recruitee":
        slug = job.raw.get("slug")
        if isinstance(slug, str) and slug:
            return slug.lower()
        return urlsplit(job.url).path.rstrip("/").rsplit("/", 1)[-1].lower()
    if job.source == "teamtailor":
        match = re.search(r"/jobs/(\d+)", urlsplit(job.url).path)
        return match[1] if match else job.external_id
    return job.external_id.lower()
