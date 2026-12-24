"""Employers that people add: finding the job board behind a name or an address, and reading it
from then on. A job someone adds by its link brings the rest of its board along too."""

import asyncio
import hashlib
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import get_args
from urllib.parse import urlsplit

import httpx
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Company, Job, JobPosting
from careerpilot.jobs.ingest import ingest_board
from careerpilot.jobs.refresh import board_of
from careerpilot.jobs.watchlist import teamtailor_hosts
from careerpilot.sources.base import Ats, Board, NormalizedJob, Region, SourceError
from careerpilot.sources.locations import place_job
from careerpilot.sources.registry import source_for
from careerpilot.sources.text import fold, html_to_text, is_open_application
from careerpilot.sources.urls import canonical_url, job_key, parse_board_url, parse_job_url

# With everything we work out about it, a job takes some 50 KB, and the free database has room
# for 500 MB.
ROOM = 5_000
# So that one employer can't take it all.
MOST_JOBS = 300
# How long a board has to answer while we're only guessing that it's there.
PATIENCE = 8.0
# Boards at most in an answer. More than one have the same name now and then.
MOST_FOUND = 5

_LEGAL_FORMS = {
    *("oy", "oyj", "ab", "abp", "as", "asa", "aps", "gmbh", "ag", "se", "bv", "nv"),
    *("ltd", "limited", "inc", "llc", "plc", "corp", "sa", "srl", "spa"),
}
# Greenhouse and Lever have two sites each.
_SITES: list[tuple[Ats, Region]] = [
    (ats, region)
    for ats in get_args(Ats)
    for region in get_args(Region)
    if region == "us" or ats in ("greenhouse", "lever")
]


class CannotAdd(Exception):
    """Why we can't take something in, in words for people."""

    def __init__(self, code: str, message: str, *, status: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class FoundBoard:
    board: Board
    name: str
    # Those that are open to people in Europe.
    jobs: list[NormalizedJob]


@dataclass(frozen=True)
class Lookup:
    # Employers whose boards we read already.
    known: list[Company]
    found: list[FoundBoard]


async def look_up(session: AsyncSession, client: httpx.AsyncClient, what: str) -> Lookup:
    """Find an employer by its name, the address of its job board, or that of its own site."""
    address = _address_in(what)
    if address and (board := parse_board_url(address, teamtailor_hosts())):
        if company := await company_with(session, board):
            return Lookup([company], [])
        boards = [_found(board, await _read(client, board))]
    else:
        guesses = _guesses_from_address(address) if address else _guesses_from_name(what)
        if known := await _companies_called(session, guesses[0] if address else what):
            return Lookup(known, [])
        # The rest is less likely, so it's only asked for when those aren't there.
        boards = await _with_names(client, guesses[:2]) or await _with_names(client, guesses[2:])
    known: list[Company] = []
    found: list[FoundBoard] = []
    for each in boards:
        company = await company_with(session, each.board, each.jobs)
        if company is None:
            found.append(each)
        elif company not in known:
            known.append(company)
    found.sort(key=lambda each: len(each.jobs), reverse=True)
    # Some employers have moved, and their old board is still there without jobs.
    return Lookup(known, [each for each in found if each.jobs][:MOST_FOUND] or found[:1])


async def add_employer(session: AsyncSession, client: httpx.AsyncClient, board: Board) -> Company:
    """Store the employer and the jobs on its board. The caller commits."""
    jobs = await _read(client, board)
    company = await company_with(session, board, jobs) or await _store(session, board, jobs)
    await ingest_board(session, company, jobs)
    return company


async def import_job_link(session: AsyncSession, client: httpx.AsyncClient, url: str) -> int:
    """Store the job behind a pasted link, plus the rest of its board. Returns the job ID.
    The caller commits."""
    link = parse_job_url(url, teamtailor_hosts())
    if link is None:
        if job_id := await _job_at(session, url):
            return job_id
        raise CannotAdd(
            "unsupported_link",
            "We can read links to jobs on Greenhouse, Lever, Ashby, Recruitee and Teamtailor. "
            "For any other ad, paste its text instead.",
        )
    company = await company_with(session, link.board)
    board = board_of(company) if company else link.board
    jobs = await _read(client, board)
    wanted = next((job for job in jobs if job_key(job) == link.key), None)
    if wanted is None:
        raise CannotAdd(
            "job_gone",
            "That job isn't on the employer's board any more. It may have been filled.",
            status=404,
        )
    if company is None:
        company = await _store(session, board, jobs)
    await ingest_board(session, company, jobs, keep_keys=frozenset({link.key}))
    job_id = await session.scalar(
        select(JobPosting.job_id).where(
            JobPosting.source == wanted.source, JobPosting.external_id == wanted.external_id
        )
    )
    if job_id is None:  # pragma: no cover - ingest stores every kept job
        raise CannotAdd("import_failed", "We couldn't store that job. Try again.", status=500)
    return job_id


async def _read(client: httpx.AsyncClient, board: Board) -> list[NormalizedJob]:
    try:
        return await source_for(board.ats).fetch(client, board)
    except SourceError as exc:
        if exc.retryable:
            said = f"{exc} Try again in a few minutes."
            raise CannotAdd("board_unavailable", said, status=502) from exc
        raise CannotAdd("unsupported_link", str(exc)) from exc


async def _store(session: AsyncSession, board: Board, jobs: list[NormalizedJob]) -> Company:
    many = len(_for_europe(jobs))
    if many > MOST_JOBS:
        raise CannotAdd(
            "too_many_jobs",
            f"This employer has {many} open jobs in Europe, and CareerPilot has no room for that "
            "many. You can still add the ones you like by pasting their text.",
            status=409,
        )
    open_jobs = select(func.count()).select_from(Job).where(Job.closed_at.is_(None))
    if (await session.scalar(open_jobs) or 0) + many > ROOM:
        raise CannotAdd(
            "no_room",
            "CareerPilot is full at the moment, so it can't read another job board. You can still "
            "add single jobs by pasting their text.",
            status=409,
        )
    # Two people can add the same new board at once. The second insert does nothing.
    await session.execute(
        insert(Company)
        .values(
            slug=_slug_for(board),
            name=name_of(board, jobs),
            ats=board.ats,
            board_token=board.token,
            region=board.region,
            on_watchlist=False,
            next_fetch_at=datetime.now(UTC) + timedelta(hours=4),
        )
        .on_conflict_do_nothing()
    )
    company = await company_with(session, board)
    if company is None:  # pragma: no cover - the insert or a concurrent one made it
        raise CannotAdd("import_failed", "We couldn't store that. Try again.", status=500)
    return company


# What we know already


async def company_with(
    session: AsyncSession, board: Board, jobs: Iterable[NormalizedJob] = ()
) -> Company | None:
    """The employer with this board. Its jobs tell too, because one board can have two
    addresses."""
    company = await session.scalar(
        select(Company).where(
            Company.ats == board.ats, func.lower(Company.board_token) == board.token.lower()
        )
    )
    if company is not None:
        return company
    ids = [job.external_id for job in jobs]
    return await session.scalar(
        select(Company)
        .join(JobPosting, JobPosting.company_id == Company.id)
        .where(JobPosting.source == board.ats, JobPosting.external_id.in_(ids))
        .limit(1)
    )


async def _companies_called(session: AsyncSession, name: str) -> list[Company]:
    """Also those whose name goes on after it, such as Siili Solutions for Siili."""
    wanted = " ".join(_without_legal_form(name))
    companies = await session.scalars(select(Company).order_by(func.lower(Company.name)))
    return [each for each in companies if f"{fold(each.name)} ".startswith(f"{wanted} ")]


async def _job_at(session: AsyncSession, url: str) -> int | None:
    """An open job from a board that has this very address, on the employer's own site."""
    return await session.scalar(
        select(Job.id).where(
            Job.canonical_url == canonical_url(url),
            Job.added_by.is_(None),
            Job.closed_at.is_(None),
        )
    )


# Guessing where a board is


def _address_in(what: str) -> str | None:
    """The web address someone typed, with or without https:// in front."""
    if "://" in what:
        return what
    return f"https://{what}" if re.fullmatch(r"[\w-]+(\.[\w-]+)+([/?#]\S*)?", what) else None


# What stands between the employer's own name and the country in some addresses.
_BEFORE_COUNTRY = {"co", "com", "org", "net", "ac"}
# Sites with the ads of many employers, whose own name isn't what someone is after.
_MANY_EMPLOYERS = {
    *("linkedin", "indeed", "glassdoor", "monster", "stepstone", "xing", "wellfound", "google"),
    *("duunitori", "jobly", "oikotie", "tyomarkkinatori", "kuntarekry", "thehub", "jobbsafari"),
    *("greenhouse", "lever", "ashbyhq", "recruitee", "teamtailor", "myworkdayjobs", "workable"),
}


def _guesses_from_address(address: str) -> list[str]:
    """`careers.example.com` is Example's, and a board may be called "examplecom" as well."""
    try:
        host = (urlsplit(address).hostname or "").lower()
    except ValueError:
        host = ""
    *labels, ending = host.split(".")
    if len(labels) > 1 and labels[-1] in _BEFORE_COUNTRY:
        labels.pop()
    name = labels[-1] if labels else ending
    if name in _MANY_EMPLOYERS:
        raise CannotAdd(
            "not_an_employer",
            "That site has the jobs of many employers. Type the name of the one you mean.",
        )
    return _likely(name, f"{name}{ending}", name.replace("-", ""), f"{name}oy")


def _guesses_from_name(name: str) -> list[str]:
    """What an employer may be called in the address of its board, the likeliest first."""
    words = _without_legal_form(name)
    own = [word for word in words if word != "the"] or [""]
    joined = "".join(words)
    whole = "".join(fold(name).split())
    return _likely(joined, own[0], whole, "-".join(words), f"{joined}oy")


def _without_legal_form(name: str) -> list[str]:
    words = fold(name).split()
    while len(words) > 1 and words[-1] in _LEGAL_FORMS:
        words.pop()
    return words


def _likely(first: str, *others: str) -> list[str]:
    """Those that can stand in an address, each of them once."""
    fits = re.compile(r"[a-z0-9][a-z0-9-]*[a-z0-9]")
    if not fits.fullmatch(first):
        said = "Type the employer's name, or the address of its careers page."
        raise CannotAdd("not_an_employer", said)
    return list(dict.fromkeys([first, *filter(fits.fullmatch, others)]))


async def _with_names(client: httpx.AsyncClient, names: Iterable[str]) -> list[FoundBoard]:
    async def there(board: Board) -> FoundBoard | None:
        try:
            async with asyncio.timeout(PATIENCE):
                return _found(board, await source_for(board.ats).fetch(client, board))
        except (SourceError, TimeoutError):
            return None

    boards = [Board(ats, name, region) for name in names for ats, region in _SITES]
    return [each for each in await asyncio.gather(*map(there, boards)) if each]


# What a board says


def _found(board: Board, jobs: list[NormalizedJob]) -> FoundBoard:
    return FoundBoard(board, name_of(board, jobs), _for_europe(jobs))


def _for_europe(jobs: Iterable[NormalizedJob]) -> list[NormalizedJob]:
    """The ones we'd keep. Some boards list a job once for each of its places."""
    kept: dict[tuple[str, str], NormalizedJob] = {}
    for job in jobs:
        placement = place_job(job.locations, job.country_codes, job.title)
        outside = placement.scope(job.work_mode == "remote") == "outside"
        if not outside and not is_open_application(job.title):
            kept.setdefault((job.title, job.description_html), job)
    return list(kept.values())


def name_of(board: Board, jobs: list[NormalizedJob]) -> str:
    """The employer's name as the board gives it, or else as the ads spell it."""
    named = Counter(job.company_name for job in jobs if job.company_name)
    if named:
        return named.most_common(1)[0][0]
    token = board.token.split(".")[0]
    ads = [html_to_text(job.description_html) for job in jobs[:20]]
    if spelled := Counter(words for ad in ads for words in _spelled_in(ad, token)):
        return spelled.most_common(1)[0][0]
    words = re.split(r"[^A-Za-z0-9]+", token)
    return " ".join(word.capitalize() for word in words if word) or board.token


def _spelled_in(text: str, token: str) -> list[str]:
    """Up to four words in a row that make up the name in the address: "Grafana Labs" for
    grafanalabs."""
    whole = re.sub(r"[^a-z0-9]", "", token.lower())
    names = {whole, re.sub(r"(oyj?|inc|hq|careers|jobs)$", "", whole)} - {""}
    words = _WORD.findall(text)
    letters = [fold(word).replace(" ", "") for word in words]
    return [
        " ".join(words[start : start + many])
        for start in range(len(words))
        if letters[start] and any(name.startswith(letters[start]) for name in names)
        for many in range(1, 5)
        if "".join(letters[start : start + many]) in names
    ]


# Not the parts of a web address or an email address, where names are in lower case.
_WORD = re.compile(r"(?<![\w@./-])[^\W_](?:[\w&+-]*[^\W_])?(?![\w@/]|\.\w)")


def _slug_for(board: Board) -> str:
    """greenhouse-wolt, or teamtailor-career-eficode-com-1a2b3c when the token had to change."""
    token = re.sub(r"[^a-z0-9]+", "-", board.token.lower()).strip("-")
    if token != board.token.lower():
        token = f"{token}-{hashlib.sha256(board.token.encode()).hexdigest()[:6]}"
    return f"{board.ats}-{token}"
