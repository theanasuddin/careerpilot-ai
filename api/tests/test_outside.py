"""Opening pages that people point us to: what we open, and what we stay away from."""

import asyncio
import gzip
import socket

import pytest

from landswell.core import outside
from landswell.core.outside import CannotOpen, Outside, is_public, public_address, web_address
from landswell.core.robots import Robots
from tests.web_helpers import Site, Sites, sends_to

PAGE = "https://jobs.example/1"


@pytest.fixture(autouse=True)
def forget_rules() -> None:
    outside._RULES.clear()


async def open_page(sites: Sites, address: str = PAGE) -> outside.Page:
    async with Outside(sites) as open_:
        return await open_.open(address)


async def why_not(sites: Sites, address: str = PAGE) -> str:
    with pytest.raises(CannotOpen) as caught:
        await open_page(sites, address)
    return caught.value.why


# Which addresses


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.7",
        "172.16.3.4",
        "192.168.1.1",
        "169.254.169.254",  # where clouds keep their servers' keys
        "100.64.0.1",
        "0.0.0.0",  # noqa: S104
        "224.0.0.1",
        "239.255.255.250",
        "255.255.255.255",
        "198.18.0.1",
        "::1",
        "2606:4700:4700::1111",
    ],
)
def test_private_addresses_are_not_public(address: str) -> None:
    assert not is_public(address)


def test_a_public_address_is() -> None:
    assert is_public("93.184.215.14")


@pytest.mark.parametrize(
    "said",
    ["ftp://jobs.example/1", "file:///etc/passwd", "javascript:alert(1)", "data:text/html,hi",
     "https://", "https://localhost/1", "hello there", "https://jobs.example/a b", ""],
)  # fmt: skip
def test_what_is_not_a_web_address(said: str) -> None:
    with pytest.raises(CannotOpen) as caught:
        web_address(said)
    assert caught.value.why == "not_an_address"


@pytest.mark.parametrize(
    "said",
    ["https://jobs.example:8080/", "http://jobs.example:22", "https://me:secret@jobs.example"],
)
def test_other_ports_and_passwords_stay_closed(said: str) -> None:
    with pytest.raises(CannotOpen) as caught:
        web_address(said)
    assert caught.value.why == "not_public"


def test_an_address_without_its_beginning() -> None:
    assert str(web_address(" duunitori.fi/tyopaikat/1#top ")) == "https://duunitori.fi/tyopaikat/1"


@pytest.mark.parametrize(
    "host",
    ["127.0.0.1", "2130706433", "0x7f.1", "017700000001", "0.0.0.0", "10.1.2.3"],  # noqa: S104
)
async def test_an_address_in_numbers_is_looked_at_too(host: str) -> None:
    """The system reads all of these as an address in a private network."""
    with pytest.raises(CannotOpen) as caught:
        await public_address(host)
    assert caught.value.why == "not_public"


async def test_a_name_that_leads_into_a_private_network(monkeypatch: pytest.MonkeyPatch) -> None:
    async def lookup(*_: object, **__: object) -> list[tuple[object, ...]]:
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 0)),
        ]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", lookup)
    async with Outside() as open_:
        with pytest.raises(CannotOpen) as caught:
            await open_.open("https://inside.example/")
    assert caught.value.why == "not_public"


async def test_our_own_machine_stays_closed() -> None:
    """With a real server that listens, and the real network."""
    seen: list[bytes] = []

    async def answer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        seen.append(await reader.read(100))
        writer.close()

    server = await asyncio.start_server(answer, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    with pytest.raises(CannotOpen) as caught:
        await outside.PublicOnly().connect_tcp("127.0.0.1", port)
    server.close()
    assert caught.value.why == "not_public"
    assert seen == []


# What comes back


async def test_a_page() -> None:
    headers = {"Content-Type": "text/html; charset=ISO-8859-1"}
    sites = Sites({PAGE: Site("<h1>Kehittäjä</h1>".encode("latin-1"), headers=headers)})
    page = await open_page(sites)
    assert (page.url, page.kind, page.charset) == (PAGE, "text/html", "iso-8859-1")
    assert page.content.decode("latin-1") == "<h1>Kehittäjä</h1>"
    assert "user-agent: landswell/" in sites.requests[-1].lower()
    assert "+https://landswell.vercel.app" in sites.requests[-1]


async def test_it_follows_a_redirect_and_brings_the_cookie_back() -> None:
    once = {PAGE: sends_to("/check", cookie="seen=1; Path=/; Secure")}
    sites = Sites({**once, "https://jobs.example/check": "Here"})
    assert (await open_page(sites)).url == "https://jobs.example/check"
    assert "cookie: seen=1" in sites.requests[-1].lower()


async def test_a_cookie_stays_with_its_site() -> None:
    once = {PAGE: sends_to("https://other.example/", cookie="seen=1")}
    sites = Sites({**once, "https://other.example/": "Here"})
    await open_page(sites)
    assert "cookie" not in sites.requests[-1].lower()


@pytest.mark.parametrize(
    "place",
    [
        "http://169.254.169.254:8080/latest/meta-data",
        "file:///etc/passwd",
        "https://localhost/admin",
        "https://[",
    ],
)
async def test_a_redirect_is_checked_like_the_first_address(place: str) -> None:
    sites = Sites({PAGE: sends_to(place)})
    assert await why_not(sites) == "not_public"
    assert sites.asked == ["https://jobs.example/robots.txt", PAGE]


async def test_the_real_network_checks_where_a_redirect_leads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first site is public. The one it leads to has a name for a private address."""
    sites = Sites({PAGE: sends_to("https://inside.example/")})
    real = outside.PublicOnly()

    async def connect(host: str, *rest: object, **more: object) -> object:
        opens = real if host == "inside.example" else sites
        return await opens.connect_tcp(host, *rest, **more)  # type: ignore[arg-type]

    async def lookup(*_: object, **__: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", lookup)
    network = Sites(sites.pages)
    monkeypatch.setattr(network, "connect_tcp", connect)
    assert await why_not(network) == "not_public"


async def test_it_does_not_go_around_in_circles() -> None:
    sites = Sites({PAGE: sends_to("/2"), "https://jobs.example/2": sends_to("/1")})
    assert await why_not(sites) == "in_circles"
    assert len(sites.asked) == 2 + outside.MOST_REDIRECTS


@pytest.mark.parametrize(
    ("status", "why"),
    [(404, "gone"), (410, "gone"), (401, "refused"), (403, "refused"), (429, "refused"),
     (503, "refused"), (999, "refused"), (500, "unavailable")],
)  # fmt: skip
async def test_a_page_that_is_not_there(status: int, why: str) -> None:
    assert await why_not(Sites({PAGE: Site("Sorry", status)})) == why


async def test_a_long_page(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(outside, "MOST_BYTES", 1_000)
    assert await why_not(Sites({PAGE: "a" * 1_001})) == "too_long"
    assert len((await open_page(Sites({PAGE: "a" * 1_000}))).content) == 1_000


async def test_a_small_file_that_unpacks_to_a_large_one() -> None:
    packed = gzip.compress(b"a" * 50_000_000)
    assert len(packed) < 100_000
    headers = {"Content-Type": "text/html", "Content-Encoding": "gzip"}
    assert await why_not(Sites({PAGE: Site(packed, headers=headers)})) == "too_long"


async def test_it_unpacks_a_page() -> None:
    headers = {"Content-Type": "text/html", "Content-Encoding": "gzip"}
    sites = Sites({PAGE: Site(gzip.compress(b"Hello"), headers=headers)})
    assert (await open_page(sites)).content == b"Hello"


async def test_a_broken_file() -> None:
    headers = {"Content-Type": "text/html", "Content-Encoding": "gzip"}
    assert await why_not(Sites({PAGE: Site(b"not packed", headers=headers)})) == "unavailable"


async def test_a_slow_site(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(outside, "PATIENCE", 0.05)
    assert await why_not(Sites({PAGE: Site("Late", slow=5)})) == "too_slow"


# Rules for programs


async def test_a_site_that_asks_programs_to_stay_away() -> None:
    sites = Sites({"https://jobs.example/robots.txt": "User-agent: *\nDisallow: /", PAGE: "Hi"})
    assert await why_not(sites) == "not_allowed"
    assert PAGE not in sites.asked


async def test_the_rules_count_after_a_redirect_too() -> None:
    sites = Sites(
        {
            PAGE: sends_to("https://closed.example/1"),
            "https://closed.example/robots.txt": "User-agent: *\nDisallow: /",
            "https://closed.example/1": "Hi",
        }
    )
    assert await why_not(sites) == "not_allowed"


async def test_rules_that_we_cannot_read_close_the_site() -> None:
    sites = Sites({"https://jobs.example/robots.txt": Site("Oops", 500), PAGE: "Hi"})
    assert await why_not(sites) == "unavailable"


async def test_it_asks_for_the_rules_once() -> None:
    sites = Sites({PAGE: "Hi", "https://jobs.example/2": "Hello"})
    await open_page(sites)
    await open_page(sites, "https://jobs.example/2")
    assert sites.asked.count("https://jobs.example/robots.txt") == 1


RULES = """\
# Rules for everyone
User-agent: *
Crawl-delay: 5
Disallow: /admin/
Disallow: /*?sort=
Disallow: /*.pdf$
Allow: /admin/jobs/   # these are fine
Disallow: /tyopaikat/hae%C3%A4
Disallow:

User-agent: BadBot
User-agent: WorseBot
Disallow: /
"""


@pytest.mark.parametrize(
    ("target", "allowed"),
    [
        ("/", True),
        ("/jobs/1", True),
        ("/admin/x", False),
        ("/admin/jobs/1", True),
        ("/jobs?page=2&sort=new", True),
        ("/jobs?sort=new", False),
        ("/ad.pdf", False),
        ("/ad.pdf?x=1", True),
        ("/tyopaikat/haeä", False),
        ("/tyopaikat/hae%c3%a4", False),
    ],
)
def test_rules(target: str, allowed: bool) -> None:
    assert Robots(RULES).allow(target) is allowed


@pytest.mark.parametrize(
    ("rules", "allowed"),
    [
        ("", True),
        ("<html>Not found</html>", True),
        ("User-agent: *\nDisallow: /", False),
        ("User-agent: *\nDisallow: /\n\nUser-agent: Landswell\nAllow: /", True),
        ("User-agent: *\nDisallow:\n\nUser-agent: landswell/2.0\nDisallow: /jobs", False),
        ("User-agent: GPTBot\nUser-agent: *\nDisallow: /", False),
        ("User-agent: GPTBot\nDisallow: /", True),
        ("User-agent: *\nDisallow: /jobs\nAllow: /jobs", True),
        ("User-agent: *\nDisallow: /a\n\nUser-agent: *\nDisallow: /jobs", False),
        ("Disallow: /", True),
    ],
)
def test_whose_rules_count(rules: str, allowed: bool) -> None:
    assert Robots(rules).allow("/jobs/1") is allowed
