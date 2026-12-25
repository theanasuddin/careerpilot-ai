"""What someone tells us about the app, as an email to whoever looks after it. An answer to it goes
to the person who wrote."""

import re
from datetime import datetime

from landswell.core.config import Settings
from landswell.emails.page import Buttons, Link, Page, Said

SHORT = 60

# Nearly every browser says it's a few others too, so the first one that fits is it.
_BROWSERS = (
    ("Edge", r"Edg(?:A|iOS)?/(\d+)"),
    ("Opera", r"OPR/(\d+)"),
    ("Samsung Internet", r"SamsungBrowser/(\d+)"),
    ("Firefox", r"(?:Firefox|FxiOS)/(\d+)"),
    ("Chrome", r"(?:Chrome|CriOS)/(\d+)"),
    ("Safari", r"Version/(\d+)"),
)
_SYSTEMS = (
    ("Android", "Android"),
    ("an iPhone", "iPhone"),
    ("an iPad", "iPad"),
    ("Windows", "Windows"),
    ("a Mac", "Macintosh"),
    ("ChromeOS", "CrOS"),
    ("Linux", "Linux"),
)


def write_message(
    settings: Settings,
    *,
    message: str,
    name: str | None,
    address: str | None,
    path: str,
    window: tuple[int, int] | None,
    user_agent: str,
    now: datetime,
) -> Page:
    who = " ".join((name or address or "Someone").split())
    size = f", in a window of {window[0]} by {window[1]}" if window else ""
    return Page(
        subject=f"Feedback from {who}: {_beginning(message)}",
        preview=message,
        heading=f"{who} wrote to you",
        date=f"{now:%A %-d %B}",
        summary=f"From {path}, with {browser_of(user_agent)}{size}.",
        blocks=(
            Said(message),
            Buttons((Link("Open that page", f"{settings.web_url}{path}"),)),
        ),
        small_print=(
            f"Answer this email, and your answer goes to {address}."
            if address
            else "They have no address that an answer could go to."
        ),
    )


def _beginning(message: str) -> str:
    said = " ".join(message.split())
    if len(said) <= SHORT:
        return said
    return said[:SHORT].rpartition(" ")[0].rstrip(".,;:!?") + "\u2026"


def browser_of(user_agent: str) -> str:
    """ "Chrome 143 on Windows", from the long line that browsers send along."""
    found = ((name, re.search(form, user_agent)) for name, form in _BROWSERS)
    browser = next((f"{name} {match[1]}" for name, match in found if match), "another browser")
    system = next((name for name, word in _SYSTEMS if word in user_agent), None)
    return f"{browser} on {system}" if system else browser
