"""Handing an email to the mail server."""

import asyncio
import logging
import re
import smtplib
import ssl
from contextlib import closing, suppress
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime, formataddr
from typing import cast
from urllib.parse import urlsplit

import certifi

from landswell.core.config import Settings

log = logging.getLogger(__name__)

SENDER = "Landswell"
# The only thing that can go wrong for one person alone.
REFUSED_ADDRESS = "The mail server refused the address."
SECONDS = 20.0
# On the way, some programs put a ">" before a line that starts like this, and Python is one.
_FROM = re.compile("^From ", re.MULTILINE)
# A stand-in on the same computer needs no password and no encryption.
_THIS_COMPUTER = ("localhost", "127.0.0.1")


class NotSent(Exception):
    """The mail server didn't take it. `for_good` when trying again wouldn't help."""

    def __init__(self, message: str, *, for_good: bool) -> None:
        super().__init__(message)
        self.for_good = for_good


def as_message(
    settings: Settings,
    *,
    to: str,
    subject: str,
    plain: str,
    html: str,
    key: str,
    stop_url: str | None = None,
    reply_to: str | None = None,
) -> EmailMessage:
    """`key` is the same each time an email is tried, so that mail programs show it once even
    when we didn't hear that it had arrived."""
    account = settings.smtp_username or ""
    message = EmailMessage()
    message["From"] = formataddr((SENDER, account))
    message["To"] = to
    if reply_to:
        message["Reply-To"] = reply_to
    message["Subject"] = subject
    message["Date"] = format_datetime(datetime.now(UTC))
    message["Message-ID"] = f"<{key}@{account.partition('@')[2] or 'localhost'}>"
    # Keeps out-of-office replies away.
    message["Auto-Submitted"] = "auto-generated"
    if stop_url:
        message["List-Unsubscribe"] = f"<{stop_url}>"
        # The program may do it by itself once someone has said so (RFC 8058).
        message["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    message.set_content(plain, cte="quoted-printable")
    message.add_alternative(html, subtype="html", cte="quoted-printable")
    for part in message.iter_parts():
        part.set_payload(_FROM.sub("=46rom ", cast(str, part.get_payload())))
    return message


async def send(settings: Settings, message: EmailMessage) -> None:
    """Raises NotSent. Waits for the server's answer, because a function on Vercel stops as
    soon as it has given its own."""
    await asyncio.to_thread(_send, settings, message)


def _send(settings: Settings, message: EmailMessage) -> None:
    doing = "connecting"
    try:
        with closing(_connected(settings)) as server:
            doing = "greeting it"
            code, said = server.ehlo()
            if code != 250:
                raise smtplib.SMTPHeloError(code, said)
            if settings.smtp_host not in _THIS_COMPUTER:
                doing = "signing in"
                _sign_in(server, settings)
            doing = "handing over the email"
            server.send_message(message)
            # It has the email now, so a goodbye that goes wrong changes nothing.
            with suppress(smtplib.SMTPException, OSError):
                server.quit()
    except smtplib.SMTPAuthenticationError as exc:
        # Gmail names its reason in a link: https://support.google.com/mail/?p=BadCredentials
        reason = re.search(r"[?&]p=(\w+)", str(exc.smtp_error))
        log.warning(
            "The mail server refused our name and password: %s %s. %s",
            exc.smtp_code,
            reason[1] if reason else "without a reason",
            _looks_wrong(settings),
        )
        raise NotSent(
            "The mail server didn't accept the name and password.", for_good=exc.smtp_code >= 500
        ) from exc
    except smtplib.SMTPRecipientsRefused as exc:
        codes = [code for code, _ in exc.recipients.values()]
        raise NotSent(REFUSED_ADDRESS, for_good=min(codes, default=500) >= 500) from exc
    except (smtplib.SMTPSenderRefused, smtplib.SMTPDataError) as exc:
        raise NotSent(
            f"The mail server refused the email ({exc.smtp_code}).", for_good=exc.smtp_code >= 500
        ) from exc
    except (smtplib.SMTPException, OSError) as exc:
        log.warning("The mail server failed while %s: %s: %s", doing, type(exc).__name__, exc)
        if doing == "signing in":
            log.warning("About the name and password: %s", _looks_wrong(settings))
            raise NotSent("The mail server hung up while we signed in.", for_good=False) from exc
        raise NotSent("We couldn't reach the mail server.", for_good=False) from exc


def _connected(settings: Settings) -> smtplib.SMTP:
    host, port = settings.smtp_host, settings.smtp_port
    # Python would introduce itself with the name of the computer it runs on, which is no name
    # on the internet when that's a function on Vercel.
    ours = urlsplit(settings.web_url).hostname
    # The list of certificates that httpx uses too, whatever is installed on that computer.
    context = ssl.create_default_context(cafile=certifi.where())
    if port == 465:
        return smtplib.SMTP_SSL(host, port, local_hostname=ours, timeout=SECONDS, context=context)
    server = smtplib.SMTP(host, port, local_hostname=ours, timeout=SECONDS)
    if host not in _THIS_COMPUTER:
        server.starttls(context=context)
    return server


def _sign_in(server: smtplib.SMTP, settings: Settings) -> None:
    server.user = settings.smtp_username or ""
    server.password = settings.smtp_password.get_secret_value() if settings.smtp_password else ""
    # server.login() tries a second way once the first is refused. When the server hangs up on
    # that, the reason it gave the first time is lost.
    server.auth("PLAIN", server.auth_plain)


def _looks_wrong(settings: Settings) -> str:
    """What looks wrong with the name and password we have, without showing them."""
    password = settings.smtp_password.get_secret_value() if settings.smtp_password else ""
    wrong: list[str] = []
    if not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[a-z]+", settings.smtp_username or ""):
        wrong.append("SMTP_USERNAME isn't an email address.")
    if settings.smtp_host == "smtp.gmail.com" and not re.fullmatch("[a-z]{16}", password):
        wrong.append("SMTP_PASSWORD isn't an app password, which has 16 letters.")
    return " ".join(wrong) or "Both look the way they should."
