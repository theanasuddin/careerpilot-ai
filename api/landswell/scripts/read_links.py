"""Open links to ads and say what we find there, to try the reader on real sites.

    uv run python -m landswell.scripts.read_links https://example.com/jobs/1 ...
    uv run python -m landswell.scripts.read_links --from links.txt

It prints facts about each ad, such as the title and how long the text is, and never the text or
the names of people.
"""

import asyncio
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from landswell.ads.look import NoAd, ad_on_page, decoded
from landswell.ads.page import heading_of
from landswell.ads.tidy import parse_html
from landswell.core.outside import CannotOpen, Outside, Page
from landswell.sources.text import html_to_text

AT_ONCE = 6


async def main(links: list[str]) -> None:
    limit = asyncio.Semaphore(AT_ONCE)
    async with Outside() as outside:

        async def read(link: str) -> str:
            async with limit:
                return await what_we_find(outside, link)

        for link, said in zip(links, await asyncio.gather(*map(read, links)), strict=True):
            print(f"\n{link}\n{said}")


async def what_we_find(outside: Outside, link: str, *, follow: bool = True) -> str:
    """What the page says. From a list we go on to its first job."""
    try:
        page = await outside.open(link)
    except CannotOpen as exc:
        return f"  closed: {exc.why}, {exc.status}. {exc}"
    try:
        look = ad_on_page(page.content, page.url, date.today(), charset=page.charset)
    except NoAd as exc:
        said = f"  no ad: {exc.why}. {exc}\n{_about(page)}"
        if exc.jobs and follow:
            first = exc.jobs[0]
            others = ", ".join(job.title[:50] for job in exc.jobs[1:4])
            said += f"\n  {len(exc.jobs)} jobs: {others}\n  the first of them is {first.url}\n"
            said += await what_we_find(outside, first.url, follow=False)
        return said
    ad = look.ad
    lines = [
        f"  title    {ad.title}",
        f"  employer {ad.company}",
        f"  place    {ad.location} ({ad.work_mode})",
        f"  terms    {ad.employment_type}, {ad.salary}, until {ad.closes_on}",
        f"  text     {len(html_to_text(ad.html))} characters in {ad.language}, "
        f"{ad.html.count('<h')} headings, {ad.html.count('<li')} points",
        f"  people   {len(ad.contacts)}{', closed' if look.closed else ''}",
    ]
    return "\n".join([*lines, _about(page)])


def _about(page: Page) -> str:
    """What kind of page it is, for finding out why something is missing."""
    text = decoded(page.content, page.charset)
    tree = parse_html(text)
    if tree is None:
        return f"  page     {page.kind}, {len(page.content):,} bytes, empty"
    kinds = Counter(element.get("type") or "" for element in tree.iter("script"))
    # Pages that are built in the browser often bring their contents along as data.
    data = [
        f"{script.get('id') or script.get('type') or (script.text or '').strip()[:30]!r} "
        f"{len(script.text or ''):,}"
        for script in tree.iter("script")
        if len(script.text or "") > 5_000
    ]
    return (
        f"  page     {page.kind}, {len(page.content):,} bytes, "
        f"{len(html_to_text(text)):,} characters, heading {heading_of(tree)!r}, "
        f"{kinds['application/ld+json']} scripts with data, "
        f"JobPosting {text.count('JobPosting')} times, long scripts: {data[:4]}"
    )


if __name__ == "__main__":
    given = sys.argv[1:]
    if given[:1] == ["--from"]:
        given = [line.strip() for line in Path(given[1]).read_text().splitlines()]
    asyncio.run(main([link for link in given if link and not link.startswith("#")]))
