"""Texts that are made to keep us busy.

Anybody can write an ad, a page or a CV, so no pattern may take long over one. A regular
expression that goes back and tries again needs a thousand times longer for a text that's ten
times as long, and a page of spaces would hold the server for minutes.
"""

import ast
import importlib
import pkgutil
import re
import time
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

import landswell
from landswell.ads.look import NoAd, ad_in_text, ad_on_page
from landswell.sources.text import html_to_text, sanitize_html
from tests.ads_helpers import TODAY

# What a text can repeat: spaces, one letter, numbers, half a tag, addresses, short words.
UNITS = (
    *(" ", "\n", "a", "A", "1", "-", ".", ",", "_", "/", "(", ":", "\u2013", "\u20ac", "`"),
    *("<b ", "<h1 ", "<br ", "<p>", "&nbsp;", "a.", "a-", "1.", "1,", "1-", "a@", "www.", " oy."),
    *("a ", "A ", "Aa ", "a, ", "1 ", "1 - ", ". ", ", ", "\u20ac1 ", "1 \u20ac ", "A. ", "a/a "),
    *("Aa-Aa ", "http://a ", "aa@aa ", "2026 ", "1.1. ", "a's ", "- a\n", "A\n\n", "<li>a</li>"),
)
SECONDS = 0.25
# These only ever see the words around a name, or a title.
LENGTHS = {
    **{"_ROLE_BEFORE": 160, "_ROLE_AFTER": 160, "_A_LIST": 200},
    **{"_ALONE": 300, "_TOGETHER": 300, "_LAST": 300},
}


def _modules() -> Iterator[ModuleType]:
    for info in pkgutil.walk_packages(landswell.__path__, "landswell."):
        if not re.search(r"\.(?:migrations|scripts)\b", info.name):
            yield importlib.import_module(info.name)


def _patterns(module: ModuleType) -> Iterator[tuple[str, re.Pattern[str]]]:
    """Those with a name, those in tables, and those that are written where they're used."""

    def within(value: object, name: str) -> Iterator[tuple[str, re.Pattern[str]]]:
        if isinstance(value, re.Pattern):
            yield name, value
        elif isinstance(value, dict):
            yield from (found for each in value.items() for found in within(each, name))
        elif isinstance(value, tuple | list):
            yield from (found for each in value for found in within(each, name))

    names = vars(module)
    for name, value in list(names.items()):
        yield from within(value, name)
    assert module.__file__
    for node in ast.walk(ast.parse(Path(module.__file__).read_text("utf-8"))):
        match node:
            case ast.Call(func=ast.Attribute(ast.Name("re"), used), args=[first, *_]) if (
                used not in ("compile", "escape")
            ):
                code = compile(ast.Expression(first), "pattern", "eval")
                try:
                    yield f"line {node.lineno}", re.compile(eval(code, names))  # noqa: S307
                except NameError:  # It's put together from what a function is given.
                    continue


def test_no_pattern_takes_long() -> None:
    known = {
        # Those for the bytes of a file work the same way.
        (_in_words(pattern), pattern.flags): (
            f"{module.__name__}, {name}",
            LENGTHS.get(name, 1_000),
        )
        for module in _modules()
        for name, pattern in _patterns(module)
    }
    assert len(known) > 500
    slow = []
    for (words, flags), (where, longest) in known.items():
        pattern = re.compile(words, flags)
        # Its own words make the best attacks. Short texts first, because some patterns would
        # never come to an end with the long ones.
        own = [f"{word} " for word in dict.fromkeys(re.findall(r"[a-z]{2,}", words))][:8]
        for length in (30, 200, longest):
            took, unit = max(_time(pattern, unit, length) for unit in (*UNITS, *own))
            if took > SECONDS:
                slow.append(f"{where}: {took:.2f} s for {length} times {unit!r}")
                break
    assert not slow


def _in_words(pattern: re.Pattern[str] | re.Pattern[bytes]) -> str:
    said = pattern.pattern
    return said if isinstance(said, str) else said.decode("latin-1")


def _time(pattern: re.Pattern[str], unit: str, length: int) -> tuple[float, str]:
    text = f"{(unit * length)[:length]}!"
    # Of the processor, because other tests may be running at the same time.
    begin = time.process_time()
    pattern.search(text)
    pattern.fullmatch(text)
    return time.process_time() - begin, unit


@pytest.mark.parametrize(
    "unit",
    [
        *(" ", "\n", "a", "1", "A\n", "Aa:\n", "Aa Oy ", "Aa Bb a@a.com ", "Location: Aa\n"),
        *("2026 \u20ac ", "looking for a new ", "Similar jobs\n", "until 1.1. ", "- a\n"),
    ],
)
def test_an_endless_text(unit: str) -> None:
    text = (unit * 40_000)[:39_000]
    begin = time.process_time()
    try:
        ad_in_text(text, TODAY)
    except NoAd as exc:
        assert exc.why in ("too_short", "too_long")
    assert time.process_time() - begin < 5


@pytest.mark.parametrize(
    "part",
    [
        *("<b>", "<b ", "<span>A</span>", "<li>a b", "<div hidden>a", "<h2>Developer</h2>"),
        *("<p>Similar jobs</p>", "<a href='/jobs/backend-developer-1234'>Developer</a>"),
        "<ul><li><p>a</p><p>b</p></li></ul>",
        "<div itemscope itemtype='http://schema.org/JobPosting'><b itemprop='title'>a</b>",
    ],
)
def test_an_endless_page(part: str) -> None:
    content = f"<title>Developer</title><h1>Developer</h1>{part * (300_000 // len(part))}"
    begin = time.process_time()
    with pytest.raises(NoAd):
        ad_on_page(content.encode(), "https://example.com/jobs/1", TODAY)
    html_to_text(sanitize_html(content))
    assert time.process_time() - begin < 8


def test_a_page_with_no_end_in_sight() -> None:
    with pytest.raises(NoAd) as caught:
        ad_on_page(b"<p>a</p>" * 60_000, "https://example.com/jobs/1", TODAY)
    assert caught.value.why == "too_long"


def test_pictures_written_into_an_ad() -> None:
    """Some employers paste a picture into their ad, and it's longer than the ad itself."""
    picture = f'<img src="data:image/png;base64,{"iVBORw0KGgo" * 30_000}">'
    assert sanitize_html(f"<p>Before</p>{picture}<p>After</p>") == "<p>Before</p><p>After</p>"
