"""Opening web pages that people point us to.

An address that someone types in can lead anywhere: into a server's own network, around in
circles, to a file without an end. So only http and https are opened, on their usual ports. We
look up the name ourselves and connect to the very address we've checked, which has to be a public
one. The same goes for every page that the first one sends us on to. A page that's too long, too
slow or in some other format than text is left alone, and so is what a site's robots.txt asks
programs not to open.
"""

import asyncio
import ipaddress
import socket
import time
import zlib
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass
from email.message import Message
from typing import Literal, Self, cast

import httpcore
import httpx

from landswell.core.robots import Robots
from landswell.sources.base import USER_AGENT

MOST_BYTES = 5_000_000
MOST_REDIRECTS = 5
# For a page with all its redirects and rules.
PATIENCE = 20.0
# Nobody writes longer rules than this, and the RFC asks for no more.
MOST_RULES = 500_000
KEEP_RULES = 600.0
# What sites said about programs, and when, for as long as this server runs.
_RULES: dict[str, tuple[float, Robots]] = {}
_MOST_SITES = 500
_PORTS = {"http": 80, "https": 443}
_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.5",
    "Accept-Language": "en,fi;q=0.9,sv;q=0.8,*;q=0.5",
    # The one format we can unpack a bit at a time, so that nobody can send us a small file that
    # fills the memory.
    "Accept-Encoding": "gzip",
}

Why = Literal[
    "not_an_address",
    "not_public",
    "no_such_site",
    "not_allowed",
    "refused",
    "gone",
    "unavailable",
    "too_slow",
    "too_long",
    "in_circles",
]


class CannotOpen(Exception):
    """Why a page stays closed. The message is shown to people."""

    def __init__(self, why: Why, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.why: Why = why
        # What the site answered, if it did.
        self.status = status


@dataclass(frozen=True)
class Page:
    # Where it is, after any redirects.
    url: str
    content: bytes
    # "text/html", say.
    kind: str
    charset: str | None = None


class PublicOnly(httpcore.AsyncNetworkBackend):
    """Connects to public addresses only. It sees every connection, whatever led to it."""

    def __init__(self) -> None:
        self._network = cast(httpcore.AsyncNetworkBackend, httpcore.AnyIOBackend())

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,  # noqa: ASYNC109
        local_address: str | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        address = await public_address(host)
        return await self._network.connect_tcp(
            address, port, timeout, local_address, socket_options
        )

    async def sleep(self, seconds: float) -> None:
        await self._network.sleep(seconds)


async def public_address(host: str) -> str:
    """The address behind a name, if it's one that anybody can reach. IPv4 is enough, and it has
    fewer ways to write a private address as a public one."""
    try:
        found = await asyncio.get_running_loop().getaddrinfo(
            host, None, family=socket.AF_INET, type=socket.SOCK_STREAM
        )
    except (OSError, UnicodeError) as exc:
        raise CannotOpen("no_such_site", f"We can't find {host}. Check the address.") from exc
    addresses = [str(each[4][0]) for each in found]
    if not addresses or not all(map(is_public, addresses)):
        raise CannotOpen("not_public", "That isn't the address of a public web page.")
    return addresses[0]


def is_public(address: str) -> bool:
    parsed = ipaddress.ip_address(address)
    return parsed.version == 4 and parsed.is_global and not parsed.is_multicast


def web_address(said: str) -> httpx.URL:
    """What someone typed as an address, with or without https:// in front."""
    said = said.strip()
    try:
        url = httpx.URL(said if "://" in said else f"https://{said}")
    except httpx.InvalidURL as exc:
        raise CannotOpen("not_an_address", "That isn't a web address.") from exc
    if url.scheme not in _PORTS or "." not in url.host or any(map(str.isspace, said)):
        raise CannotOpen("not_an_address", "That isn't a web address.")
    if url.port not in (None, _PORTS[url.scheme]) or url.userinfo:
        raise CannotOpen("not_public", "That isn't the address of a public web page.")
    return url.copy_with(fragment=None)


class _Asked:
    """An answer while it comes in."""

    def __init__(
        self, pool: httpcore.AsyncConnectionPool, url: httpx.URL, headers: dict[str, str]
    ) -> None:
        self._host = url.host
        self._stream = pool.stream(
            "GET",
            httpcore.URL(
                scheme=url.raw_scheme, host=url.raw_host, port=url.port, target=url.raw_path
            ),
            headers=list(headers.items()),
            extensions={"timeout": {"connect": 8.0, "read": 12.0, "write": 5.0, "pool": 5.0}},
        )

    async def __aenter__(self) -> Self:
        try:
            self._answer = await self._stream.__aenter__()
        except (httpcore.NetworkError, httpcore.ProtocolError, httpcore.ProxyError) as exc:
            raise CannotOpen("unavailable", f"We couldn't reach {self._host}.") from exc
        self.status = self._answer.status
        self._headers = [
            (name.decode("latin-1").lower(), value.decode("latin-1"))
            for name, value in self._answer.headers
        ]
        said = Message()
        said["Content-Type"] = self._header("content-type") or "text/html"
        self.kind = said.get_content_type()
        self.charset = said.get_content_charset()
        return self

    async def __aexit__(self, *problem: object) -> None:
        await self._stream.__aexit__(*problem)  # type: ignore[arg-type]

    def _header(self, name: str) -> str | None:
        return next((value for key, value in self._headers if key == name), None)

    @property
    def leads_to(self) -> str | None:
        return self._header("location") if self.status in (301, 302, 303, 307, 308) else None

    @property
    def cookies(self) -> dict[str, str]:
        set_here = [value.split(";")[0] for key, value in self._headers if key == "set-cookie"]
        pairs = (cookie.partition("=") for cookie in set_here[:20])
        return {name.strip(): value.strip() for name, _, value in pairs if name.strip()}

    def check(self, host: str) -> None:
        """Raises CannotOpen unless the page is there."""
        if self.status in (404, 410):
            said = f"{host} has no such page any more. The job may have been filled."
            raise CannotOpen("gone", said, status=self.status)
        if self.status == 503 or self.status in range(400, 500) or self.status > 599:
            # 503 is also how some sites say that they take us for a robot, which we are.
            said = f"{host} doesn't let Landswell read this page."
            raise CannotOpen("refused", said, status=self.status)
        if self.status >= 500:
            said = f"{host} has a problem on its side at the moment."
            raise CannotOpen("unavailable", said, status=self.status)

    async def read(self, most: int, *, cut: bool = False) -> bytes | None:
        """Up to so many bytes. A longer page is None, or only its beginning with `cut`."""
        content = bytearray()
        try:
            async for piece in self._unpacked(most):
                content += piece
                if len(content) > most:
                    return bytes(content[:most]) if cut else None
        except (httpcore.NetworkError, httpcore.ProtocolError, zlib.error) as exc:
            said = f"{self._host} stopped in the middle of the page."
            raise CannotOpen("unavailable", said) from exc
        return bytes(content)

    async def _unpacked(self, most: int) -> AsyncIterator[bytes]:
        packed = (self._header("content-encoding") or "identity").strip().lower()
        if packed not in ("identity", "gzip", "x-gzip", ""):
            raise CannotOpen("unavailable", f"We can't unpack what {self._host} sends.")
        unpack = zlib.decompressobj(wbits=31) if "gzip" in packed else None
        async for piece in self._answer.aiter_stream():
            yield unpack.decompress(piece, most + 1) if unpack else piece


class Outside:
    """Opens pages. One for each piece of work, as `async with Outside() as outside`."""

    def __init__(self, network: httpcore.AsyncNetworkBackend | None = None) -> None:
        self._pool = httpcore.AsyncConnectionPool(
            max_connections=4, network_backend=network or PublicOnly()
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._pool.aclose()

    async def open(self, address: str) -> Page:
        """The page at an address. Raises CannotOpen."""
        url = web_address(address)
        try:
            async with asyncio.timeout(PATIENCE):
                return await self._open(url)
        except (TimeoutError, httpcore.TimeoutException) as exc:
            raise CannotOpen("too_slow", f"{url.host} didn't answer in time.") from exc

    async def _open(self, url: httpx.URL) -> Page:
        cookies: dict[str, dict[str, str]] = {}
        for _ in range(MOST_REDIRECTS + 1):
            if not (await self._robots(url)).allow(url.raw_path.decode()):
                raise CannotOpen("not_allowed", f"{url.host} asks programs not to open this page.")
            async with self._get(url, cookies.setdefault(url.host, {})) as answer:
                if place := answer.leads_to:
                    # Some sites send people in a circle until they bring back a cookie.
                    cookies[url.host] |= answer.cookies
                    url = _next(url, place)
                    continue
                answer.check(url.host)
                content = await answer.read(MOST_BYTES)
                if content is None:
                    raise CannotOpen("too_long", f"This page of {url.host} is too long to read.")
                return Page(str(url), content, answer.kind, answer.charset)
        raise CannotOpen("in_circles", f"{url.host} sends us in circles.")

    async def _robots(self, url: httpx.URL) -> Robots:
        site = f"{url.scheme}://{url.netloc.decode()}"
        known = _RULES.get(site)
        if known and time.monotonic() - known[0] < KEEP_RULES:
            return known[1]
        rules = await self._read_rules(httpx.URL(f"{site}/robots.txt"))
        if len(_RULES) >= _MOST_SITES:
            _RULES.clear()
        _RULES[site] = time.monotonic(), rules
        return rules

    async def _read_rules(self, url: httpx.URL) -> Robots:
        """A site without rules allows everything, and one with a problem allows nothing."""
        for _ in range(MOST_REDIRECTS + 1):
            async with self._get(url, {}) as answer:
                if place := answer.leads_to:
                    url = _next(url, place)
                    continue
                if answer.status >= 500:
                    answer.check(url.host)
                if answer.status >= 400:
                    return Robots("")
                content = await answer.read(MOST_RULES, cut=True)
                return Robots((content or b"").decode("utf-8", "replace"))
        return Robots("")

    def _get(self, url: httpx.URL, cookies: dict[str, str]) -> _Asked:
        headers = dict(_HEADERS)
        if cookies:
            headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in cookies.items())
        return _Asked(self._pool, url, headers)


def _next(url: httpx.URL, place: str) -> httpx.URL:
    """Where a site sends us, looked at like the first address."""
    try:
        return web_address(str(url.join(place)))
    except (httpx.InvalidURL, CannotOpen) as exc:
        said = f"{url.host} sends us on to a page that we can't open."
        raise CannotOpen("not_public", said) from exc
