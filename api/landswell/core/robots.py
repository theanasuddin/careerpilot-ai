"""What a site asks programs to leave alone: its robots.txt, read the way RFC 9309 says."""

import re
from dataclasses import dataclass
from urllib.parse import quote, unquote

# Our name in the User-Agent header, and in the groups of a robots.txt.
OUR_NAME = "landswell"


@dataclass(frozen=True)
class _Rule:
    allows: bool
    pattern: re.Pattern[str]
    # The longest rule that fits counts.
    length: int


class Robots:
    def __init__(self, text: str) -> None:
        groups = _groups(text)
        self._rules = groups.get(OUR_NAME, groups.get("*", []))

    def allow(self, target: str) -> bool:
        """`target` is the path of an address with its query."""
        path = _even(target)
        fitting = [rule for rule in self._rules if rule.pattern.match(path)]
        return max(fitting, key=lambda rule: (rule.length, rule.allows)).allows if fitting else True


def _groups(text: str) -> dict[str, list[_Rule]]:
    """The rules for each name. A site can write more than one group for the same name."""
    groups: dict[str, list[_Rule]] = {}
    names: list[str] = []
    # Several names in a row share the rules that follow them.
    more_names = False
    for line in text.lstrip("\ufeff").splitlines():
        key, colon, value = line.partition("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if not colon:
            continue
        if key == "user-agent":
            # "Landswell/1.0" is Landswell.
            name = value.split("/")[0].strip().lower()
            names = [*names, name] if more_names else [name]
            groups.setdefault(name, [])
            more_names = True
        elif key in ("allow", "disallow"):
            more_names = False
            if value:
                rule = _Rule(key == "allow", _pattern(value), len(value.encode()))
                for name in names:
                    groups[name].append(rule)
    return groups


def _pattern(value: str) -> re.Pattern[str]:
    """`*` stands for anything, and `$` at the end for the end of the address."""
    to_the_end = value.endswith("$")
    parts = _even(value.removesuffix("$")).split("*")
    return re.compile(".*".join(map(re.escape, parts)) + ("$" if to_the_end else ""), re.DOTALL)


def _even(path: str) -> str:
    """One way to write each letter, because "%C3%A4" and "ä" are the same address."""
    return quote(unquote(path), safe="/?&=*$:,;@!'()+~-._")
