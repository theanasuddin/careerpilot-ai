"""A mail server on this computer that keeps what it gets, for the tests of our emails."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from email import message_from_bytes
from email.message import EmailMessage
from email.policy import default
from typing import Any

from pydantic import SecretStr

from careerpilot.core.config import Settings


@dataclass
class MailServer:
    port: int = 0
    got: list[EmailMessage] = field(default_factory=list)
    # The names that callers introduced themselves with.
    callers: list[str] = field(default_factory=list)
    # What it answers to a command instead of taking it: {"RCPT": "550 No such person"}.
    refuses: dict[str, str] = field(default_factory=dict)

    def settings(self, settings: Settings) -> Settings:
        return settings.model_copy(
            update={
                "smtp_host": "127.0.0.1",
                "smtp_port": self.port,
                "smtp_username": "careerpilot@example.com",
                "smtp_password": SecretStr("abcdefghijklmnop"),
            }
        )

    async def talk(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        def say(line: str) -> None:
            writer.write(f"{line}\r\n".encode())

        say("220 A stand-in")
        while line := (await reader.readline()).decode():
            command = line.strip().split(" ")[0].upper()
            if command == "EHLO":
                self.callers.append(line.split()[1])
            if command in self.refuses:
                say(self.refuses[command])
            elif command == "DATA":
                say("354 Go on")
                data = await reader.readuntil(b"\r\n.\r\n")
                assert all(len(each) < 998 for each in data.splitlines())
                self.got.append(_read(data[:-5].replace(b"\r\n..", b"\r\n.")))
                say("250 Taken")
            else:
                say("221 Bye" if command == "QUIT" else "250 Fine")
        writer.close()


def _read(data: bytes) -> EmailMessage:
    message: Any = message_from_bytes(data, policy=default)
    return message


def part(message: EmailMessage, kind: str) -> str:
    """Its "plain" or "html" text."""
    body = message.get_body((kind,))
    assert body is not None
    # Lines end with both on the way.
    return body.get_content().replace("\r\n", "\n")


@asynccontextmanager
async def mail_server() -> AsyncIterator[MailServer]:
    ours = MailServer()
    server = await asyncio.start_server(ours.talk, "127.0.0.1", 0)
    ours.port = server.sockets[0].getsockname()[1]
    async with server:
        yield ours
