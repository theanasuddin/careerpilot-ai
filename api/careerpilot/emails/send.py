"""Handing an email to the mail server."""

import asyncio
import logging
import smtplib
import ssl
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime, formataddr

import certifi

from careerpilot.core.config import Settings

log = logging.getLogger(__name__)

SENDER = "CareerPilot"
SECONDS = 20.0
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
    off_url: str | None = None,
) -> EmailMessage:
    """`key` is the same each time an email is tried, so that mail programs show it once even
    when we didn't hear that it had arrived."""
    account = settings.smtp_username or ""
    message = EmailMessage()
    message["From"] = formataddr((SENDER, account))
    message["To"] = to
    message["Subject"] = subject
    message["Date"] = format_datetime(datetime.now(UTC))
    message["Message-ID"] = f"<{key}@{account.partition('@')[2] or 'localhost'}>"
    # Keeps out-of-office replies away.
    message["Auto-Submitted"] = "auto-generated"
    if off_url:
        message["List-Unsubscribe"] = f"<{off_url}>"
    message.set_content(plain, cte="quoted-printable")
    message.add_alternative(html, subtype="html", cte="quoted-printable")
    return message


async def send(settings: Settings, message: EmailMessage) -> None:
    """Raises NotSent. Waits for the server's answer, because a function on Vercel stops as
    soon as it has given its own."""
    await asyncio.to_thread(_send, settings, message)


def _send(settings: Settings, message: EmailMessage) -> None:
    try:
        with _connected(settings) as server:
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        raise NotSent(
            "The mail server didn't accept the name and password.", for_good=exc.smtp_code >= 500
        ) from exc
    except smtplib.SMTPRecipientsRefused as exc:
        codes = [code for code, _ in exc.recipients.values()]
        raise NotSent(
            "The mail server refused the address.", for_good=min(codes, default=500) >= 500
        ) from exc
    except smtplib.SMTPResponseException as exc:
        raise NotSent(
            f"The mail server refused the email ({exc.smtp_code}).", for_good=exc.smtp_code >= 500
        ) from exc
    except (smtplib.SMTPException, OSError) as exc:
        log.warning("No connection to the mail server: %s: %s", type(exc).__name__, exc)
        raise NotSent("We couldn't reach the mail server.", for_good=False) from exc


def _connected(settings: Settings) -> smtplib.SMTP:
    host, port = settings.smtp_host, settings.smtp_port
    if host in _THIS_COMPUTER:
        return smtplib.SMTP(host, port, timeout=SECONDS)
    # Vercel's Python looks for the system's certificates where there are none.
    context = ssl.create_default_context(cafile=certifi.where())
    if port == 465:
        server: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=SECONDS, context=context)
    else:
        server = smtplib.SMTP(host, port, timeout=SECONDS)
        server.starttls(context=context)
    password = settings.smtp_password.get_secret_value() if settings.smtp_password else ""
    server.login(settings.smtp_username or "", password)
    return server
