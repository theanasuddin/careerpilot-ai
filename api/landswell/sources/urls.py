"""Job links: one stable form for comparing them, and which board a pasted link belongs to."""

import re
from dataclasses import dataclass
from html import unescape
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit

from landswell.sources.base import Board, NormalizedJob, Region
from landswell.sources.teamtailor import host_for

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
    parts = _taken_apart(url)
    if parts is None:
        return None
    host, path, query = parts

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


_A_LINK = re.compile(r"https?:(?:\\?/){2}[\w.-]{4,100}(?:\\?/|\?)[^\s\"'<>]{1,500}")
_ON_GREENHOUSE = re.compile(
    r"(?P<eu>\.eu)?\.greenhouse\.io/"
    r"(?:v1/boards/|embed/job_\w+(?:/js)?\?(?:[^\"'\s]{0,200}?&(?:amp;)?)?for=)?"
    r"(?P<name>[\w-]{2,100})"
)
_ON_ASHBY = re.compile(r"//jobs\.ashbyhq\.com/(?P<name>[^/\"'?#\s<>\\]{2,100})")
_NOT_A_BOARD = {"embed", "v1", "jobs", "users", "assets"}
_KNOWN = re.compile(
    r"\bgreenhouse\.io/|\blever\.co/|\bashbyhq\.com/|\.recruitee\.com/|\.teamtailor\.com/"
)


def job_in_page(content: bytes, url: str) -> JobLink | None:
    """The job on a board that a page has in a frame, or sends people on to for applying. Many
    employers show their board on their own site, with the number of the job in the address."""
    source = content.decode("utf-8", "replace").replace("\\/", "/")
    query = dict(parse_qsl(urlsplit(url).query))
    if number := query.get("gh_jid"):
        found = list(_ON_GREENHOUSE.finditer(source))
        names = {match["name"].lower() for match in found} - _NOT_A_BOARD
        if len(names) == 1 and number.isdigit():
            region: Region = "eu" if any(match["eu"] for match in found) else "us"
            return JobLink(Board("greenhouse", names.pop(), region), number)
    if (number := query.get("ashby_jid")) and re.fullmatch(_UUID, number):
        names = {match["name"] for match in _ON_ASHBY.finditer(source)}
        if len(names) == 1:
            return JobLink(Board("ashby", unquote(names.pop())), number.lower())
    links = {unescape(link) for link in _A_LINK.findall(source) if _KNOWN.search(link)}
    jobs = {job for link in links if (job := parse_job_url(link))}
    return jobs.pop() if len(jobs) == 1 else None


def _taken_apart(url: str) -> tuple[str, str, dict[str, str]] | None:
    """The host, the path and the query of a web address."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    host = parts.hostname.lower().removeprefix("www.")
    return host, unquote(parts.path), dict(parse_qsl(parts.query))


def parse_board_url(url: str, teamtailor_hosts: frozenset[str] = frozenset()) -> Board | None:
    """The board that an address belongs to: its first page, one of its jobs, or anything else
    on it."""
    if link := parse_job_url(url, teamtailor_hosts):
        return link.board
    parts = _taken_apart(url)
    if parts is None:
        return None
    host, path, query = parts
    first = path.strip("/").split("/")[0]
    if host in _GREENHOUSE_HOSTS:
        token = query.get("for", "") if first == "embed" else first
        if re.fullmatch(_SEGMENT, token):
            return Board("greenhouse", token.lower(), _GREENHOUSE_HOSTS[host])
    elif host in _LEVER_HOSTS:
        if re.fullmatch(_SEGMENT, first):
            return Board("lever", first.lower(), _LEVER_HOSTS[host])
    elif host == "jobs.ashbyhq.com":
        if first:
            return Board("ashby", first)
    elif host in teamtailor_hosts:
        return Board("teamtailor", host)
    elif host.endswith(".recruitee.com"):
        token = host.removesuffix(".recruitee.com")
        if _LABEL.fullmatch(token):
            return Board("recruitee", token)
    elif host.endswith(".teamtailor.com"):
        token = host.removesuffix(".teamtailor.com")
        if _LABEL.fullmatch(token):
            return Board("teamtailor", token)
    return None


def board_page(board: Board) -> str:
    """Where people see the board. `parse_board_url` reads it back."""
    eu = ".eu" if board.region == "eu" else ""
    token = quote(board.token, safe="")
    match board.ats:
        case "greenhouse":
            return f"https://job-boards{eu}.greenhouse.io/{token}"
        case "lever":
            return f"https://jobs{eu}.lever.co/{token}"
        case "ashby":
            return f"https://jobs.ashbyhq.com/{token}"
        case "recruitee":
            return f"https://{board.token}.recruitee.com"
        case "teamtailor":
            return f"https://{host_for(board.token)}"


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
