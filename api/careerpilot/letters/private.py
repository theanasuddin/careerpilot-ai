"""What only the person can know, and no profile says.

They'd move to Espoo, their father was a nurse, they've used the app for years. Models make all of
it up. So it's for the person to confirm, unless they've said it about this job themselves.
"""

import re
from collections.abc import Collection, Iterator
from functools import lru_cache

from careerpilot.letters.everyday import SMALL
from careerpilot.letters.sides import Part, part_at
from careerpilot.letters.text import names_of
from careerpilot.llm.grounding import Line, stems_of
from careerpilot.reading.skills import skill_named


def promises_in(text: str, own: Collection[Line], mine: Collection[Line]) -> Iterator[str]:
    """`own` is what they said about this job, and `mine` has their whole profile as well."""
    promised = _PROMISE.search(text)
    if promised and not any(_PROMISE.search(line.text) for line in own):
        yield f"Only you can promise this (\u201c{promised[0]}\u201d)."
    papers = _PAPERS.search(text)
    if papers and not any(_PAPERS.search(line.text) for line in mine):
        yield f"Only you can know this (\u201c{papers[0]}\u201d)."


def life_in(
    sentence: str,
    parts: Collection[Part],
    company: str,
    own: Collection[Line],
    mine: Collection[Line],
) -> Iterator[str]:
    """What it says about their family, about them and the employer so far, and what they
    remember of a night at work."""
    plain = sentence.replace("\u2019", "'")
    ties, life = _ties_with(company).search(plain), _LIFE.search(plain)
    # "My friends use it" holds when a project on the profile says so. "I've used your app" does
    # when they've said it about this job.
    for match, lines in ((ties, own), (life, mine)):
        words = stems_of(match[0]).keys() - SMALL if match else set[str]()
        if match and not any(words & stems_of(line.text).keys() for line in lines):
            yield _only_you(match)
    for scene in _scenes_in(plain, parts, own, mine):
        if not ties or not ties.start() <= scene.start() < ties.end():
            yield _only_you(scene)


def _only_you(match: re.Match[str]) -> str:
    return f"Only you can know this (\u201c{match[0]}\u201d)."


def _scenes_in(
    sentence: str, parts: Collection[Part], own: Collection[Line], mine: Collection[Line]
) -> Iterator[re.Match[str]]:
    """What a colleague once told them, and the like. What they'd ask on their first day is none
    of that."""
    said = stems_of(sentence).keys() - SMALL
    if any(len(said & stems_of(line.text).keys()) >= 2 for line in own):
        return
    lines = [line.text for line in mine]
    for scene in _SCENE.finditer(sentence):
        around = [part for at in scene.span() if (part := part_at(at, sentence, parts))]
        if any(part.wish for part in around) or (around and around[0].side == "employer"):
            continue
        # "I once taught SQL to people in finance" is on the profile, but for the "once".
        if scene[0].lower() == "i once":
            told = any(len(said & stems_of(line).keys()) >= min(3, len(said)) for line in lines)
        else:
            told = any(_SCENE.search(line) for line in lines)
        if not told:
            yield scene


_PROMISE = re.compile(
    r"\b(?:relocat\w+|commut\w+|(?:ready|willing|prepared|free) to (?:move|travel|start|work)|"
    r"available (?:from|immediately|now|right away|full[- ]time)|"
    r"(?:can|could|able to|ready to|free to|happy to) start (?:in|on|from|by|as|next|any ?time|"
    r"tomorrow)|"
    r"start (?:right away|immediately|at once)|notice period|work permit|residence permit|visa)\b",
    re.IGNORECASE,
)
# What an ad asks for and a profile seldom says.
_PAPERS = re.compile(
    r"\b(?:right to work|(?:allowed|eligible|authori[sz]ed|permitted) to work|"
    r"work authori[sz]ation|citizen(?:ship)?|driv(?:ing|er['\u2019]?s) licen[cs]e|"
    r"security clearance)\b",
    re.IGNORECASE,
)

# "I've met two of", with the employer's people or things after it.
_HAVE_DONE = (
    r"\b(?:i|we)(?:'ve| have| had|'m| am| was)? "
    r"(?:(?:\w+ly|already|always|also|often|long|just|first|once|even|been) )*"
    r"(?:us(?:e|ed|ing)|play(?:ed|ing)?|tried|follow(?:ed|ing)?|watch(?:ed|ing)?|visited|saw|seen|"
    r"attended|met|bought|order(?:ed)?|(?:pay|paid|paying) for|subscribed? to|grew up with|to|read|"
    r"(?:talked|spoken|spoke|worked|interned) (?:to|with|for|at)|heard (?:of|about)|"
    r"(?:an? )?(?:\w+ ){0,2}(?:fan|user|customer|reader|follower|player|member|subscriber) of) "
    r"(?:(?:one|two|three|some|many|most|all|both|several|a few) of )?"
)
# They have read the ad, and "your kind of data" isn't the employer's own.
_YOURS = (
    r"your (?!(?:job |whole |entire )?(?:ad|advert\w*|post(?:ing)?|listing|opening|description|"
    r"text|kind|sort|type)\b)[\w-]+|yours\b"
)
_NEAR_THEM = (
    r"\b(?:live|walk|cycle|bike|drive|pass)\b[^,;.]*? your (?:office|building|shop|store)s?\b|"
    r"(?<!\bad )(?<!\bpage )(?<!\bsite )\btold (?:me|us) (?:about|that) (?:you\b|your [\w-]+)"
)


@lru_cache(maxsize=64)
def _ties_with(company: str) -> re.Pattern[str]:
    # What they've done with a tool is on the profile, or it isn't.
    names = [re.escape(name) for name in names_of(company) if not skill_named(name)]
    them = "|".join([_YOURS, *names])
    return re.compile(rf"{_HAVE_DONE}(?:{them})|{_NEAR_THEM}", re.IGNORECASE)


_FAMILY = (
    r"(?:children|child|kids?|sons?|daughters?|wife|husband|spouse|boyfriend|girlfriend|family|"
    r"niece|nephew|mother|father|mom|mum|dad|parents?|sisters?|brothers?|grand\w+|aunt|uncle|"
    r"cousins?|friends?|neighbou?rs?)"
)
# "As a child process" is about computers.
_OF_CODE = r"(?! (?:class|component|element|node|process|table|theme)\w*)"
_LIFE = re.compile(
    rf"\bmy (?:(?:own|two|three|young|little|late|best|old|whole) )*{_FAMILY}\b{_OF_CODE}|"
    r"\b(?:friends?|neighbou?rs?) of mine\b|"
    r"\b(?:as|when i was|since i was) (?:just )?an? (?:\w+ )?(?:child|kid|boy|girl|teenager)\b"
    rf"{_OF_CODE}|"
    r"\bwhen i was (?:\w+teen|six|seven|eight|nine|ten|eleven|twelve|little|young|small|\d+)\b|"
    r"\b(?:growing|grew) up\b|\bmy childhood\b|"
    r"\bi(?:'m| am| was) (?:married|divorced|pregnant|dyslexic|disabled|autistic|deaf|blind|"
    r"a (?:single )?(?:parent|mother|father))\b",
    re.IGNORECASE,
)
# "I still remember the first outage." Whoever tells it like this has been there.
_SCENE = re.compile(
    r"\bi(?:'ll| will| can)? (?:\w+ )?(?:remember|recall|never forg[eo]t)\b|\bi once\b|"
    r"\bone (?:night|evening|morning|day|weekend|winter|summer),? "
    r"(?:i|we|it|an?|the|my|our|some\w+|every\w+|no\w+)\b|"
    r"\b(?:on|in|since|from) my (?:very )?first (?:day|week)\b|"
    r"\b(?:told|asked|thanked|warned|called|woke) me\b|(?<!\bi )\bsaid\b|"
    r"\b(?:got|had) the idea\b|\bthe idea (?:came|started|began)\b|"
    r"\b(?:started|began) when i\b|\bstayed (?:up|late)\b|\bi still use\b",
    re.IGNORECASE,
)
