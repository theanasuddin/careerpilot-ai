"""Web sites that only exist in a test."""

import asyncio
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

import httpcore


@dataclass
class Site:
    """An answer to one address."""

    content: bytes | str = b""
    status: int = 200
    headers: dict[str, str] = field(default_factory=lambda: {"Content-Type": "text/html"})
    # Seconds before it answers.
    slow: float = 0

    def bytes(self) -> bytes:
        content = self.content.encode() if isinstance(self.content, str) else self.content
        lines = [f"HTTP/1.1 {self.status} Said"]
        lines += [f"{name}: {value}" for name, value in self.headers.items()]
        lines += [f"Content-Length: {len(content)}", "Connection: close", "", ""]
        return "\r\n".join(lines).encode("latin-1") + content


def sends_to(place: str, cookie: str = "") -> Site:
    return Site(
        status=302, headers={"Location": place} | ({"Set-Cookie": cookie} if cookie else {})
    )


class Sites(httpcore.AsyncNetworkBackend):
    """Stands in for the network. An address that isn't there answers 404."""

    def __init__(self, pages: Mapping[str, Site | str]) -> None:
        self.pages = {
            address: Site(page) if isinstance(page, str) else page
            for address, page in pages.items()
        }
        # Everything that was asked for, with the headers.
        self.asked: list[str] = []
        self.requests: list[str] = []

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,  # noqa: ASYNC109
        local_address: str | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        return _Line(self, "http" if port == 80 else "https", host)

    async def sleep(self, seconds: float) -> None: ...


class _Line(httpcore.AsyncNetworkStream):
    def __init__(self, sites: Sites, scheme: str, host: str) -> None:
        self._sites, self._scheme, self._host = sites, scheme, host
        self._said = b""
        self._answer: bytes | None = None

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:  # noqa: ASYNC109
        self._said += buffer

    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:  # noqa: ASYNC109
        if self._answer is None:
            path = self._said.split(b" ", 2)[1].decode()
            address = f"{self._scheme}://{self._host}{path}"
            self._sites.asked.append(address)
            self._sites.requests.append(self._said.decode("latin-1"))
            site = self._sites.pages.get(address, Site("Not here", 404))
            if site.slow:
                await asyncio.sleep(site.slow)
            self._answer = site.bytes()
        piece, self._answer = self._answer[:max_bytes], self._answer[max_bytes:]
        return piece

    async def start_tls(self, *_: object, **__: object) -> httpcore.AsyncNetworkStream:
        return self

    async def aclose(self) -> None: ...
