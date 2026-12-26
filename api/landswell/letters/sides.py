"""Who a part of a sentence is about: the person who applies, or the employer.

"At Solita I ran forty reports on Airflow, which your data team uses too" says one thing about
each. What it says about the person has to be on their profile, and the rest has to be in the
ad. "I'd like to do the same for you" claims nothing at all.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from landswell.letters.text import names_of
from landswell.llm.grounding import PLAIN, in_stems, stems_of
from landswell.reading.skills import skill_named

Side = Literal["person", "employer"]

_SUBJECTS = r"i|i'm|i've|i'd|i'll|we|we've|we'd"
_PERSON = rf"{_SUBJECTS}|me|my|mine|myself|our|ours|us"
_THEIR_THINGS = r"(?:the|this) (?:role|job|position|ad|advert|opening|vacancy)"
# "Show you" and "with you" are about what the person offers.
_FOR_YOU = re.compile(
    r"\b(?:show|tell|give|send|help|join|offer|bring|walk|take|teach|meet|call|talk|speak|with|to|"
    r"for|from|of|about)\s+$",
    re.IGNORECASE,
)
# "There you learn to ask first" says how things are for anyone, and so does "it teaches you to
# ask". Neither is about the reader.
_ANYONE = re.compile(
    r"\s++(?:(?:soon |quickly |really |also |always )?learn (?:to|that|how|which|what|when|who|"
    r"where|why|not)|(?:soon |quickly )?get used to|never know|soon (?:notice|see|find|stop))\b",
    re.IGNORECASE,
)
_TO_ANYONE = re.compile(
    r"\b(?:teaches|taught|tells|shows|makes|gets|keeps|forces)\s+$", re.IGNORECASE
)
_WHENEVER = re.compile(r"\b(?:when|whenever|if|once|after|while)\s+$", re.IGNORECASE)
# What an employer does, right after its name.
_ACTS = re.compile(
    r"\s++(?:\w+ly |also |still )?(?:is|was|has|had|can|will|does|did|makes?|made|runs?|builds?|"
    r"built|shows?|needs?|wants?|uses?|works?|helps?|lets?|gives?|keeps?|sells?|offers?|serves?|asks?)\b",
    re.IGNORECASE,
)
# These always begin a new thought, and belong to it.
_CLAUSE = re.compile(
    r"(?:[,;]\s+)?(?<![\w-])(?:so|but|while|which|whereas|because|where|since|when|although|"
    r"though)\s+|;\s+",
    re.IGNORECASE,
)
# These only do when little stands between them and the next one who's named: "..., and at
# Solita I ran it", but not "Python, SQL and Airflow as you do".
_PERHAPS = re.compile(
    r"(?:[,:]\s+)?(?<![\w-])(?:and|as|that|what|how|who|if|than)\s+|[,:]\s+", re.IGNORECASE
)
_LEADS_IN = re.compile(
    r"^(?:$|(?:at|in|on|for|during|since|after|before|from|through|over|there|now|today|then|"
    r"recently|still|also|currently|most|last|both|once)\b)",
    re.IGNORECASE,
)
# "I'd start with your reports" is a plan. "I'd bring ten years of Kafka" is a claim, and so is
# "I'd already built one".
_CLAIMS = (
    r"(?:\w+ly |also |already |just |never )*(?:bring|offer|add|contribute|have|say|describe|call|"
    r"forget|remember|"
    r"been|built|written|led|done|made|taken|kept|seen|run |(?!need|feed|speed|proceed)\w+ed)\b"
)
_WISH = re.compile(
    rf"\b(?:(?:i|we)(?: would| will|'d|'ll) (?!{_CLAIMS})\w+|where (?:i|we) (?:can|could|get to)|"
    r"want(?:ed)? to|hop(?:e|ing) to|look(?:ing)? (?:forward|for)|interest(?:s|ed)|appl(?:y|ying)|"
    r"draw(?:s|n)|drew|appeal(?:s|ed)?|curious|glad|happy|ready to|available|"
    r"able to (?:start|move|travel)|(?:can|could) (?:start|join|talk|meet|sit|send|move|travel|"
    r"come|call)|next step|caught my|my eye|chose|picked|stood out|"
    # "My first question would be which of the pages is slow."
    r"my (?:\w+ )?questions?|"
    # "It's the kind of puzzle I like"
    r"(?:kind|sort) of [\w-]+ (?:that )?(?:i|we) (?:like|love|enjoy|want)|"
    # "I like that a permit depends on it", "which is how I like to learn", "that sounds right"
    r"(?:i|we) (?:like|love|enjoy) (?:that|how|the (?:way|idea))|"
    r"(?:how|what|where|why) (?:i|we) (?:like|love|enjoy|prefer|want)|"
    r"sounds? (?:right|good|like)|"
    # "The part of this job I like most is ..."
    r"(?:i|we) (?:want|like|love|enjoy|prefer)(?: most| best)? (?:is|are))\b",
    re.IGNORECASE,
)
# "The part I like is" goes on in the next words: "that I can use my Python".
_GOES_ON = re.compile(r"\b(?:is|are)$", re.IGNORECASE)
# "... my Python to help nurses plan". What it would be for claims nothing.
_WHAT_FOR = re.compile(r"\s(?=to (?!(?:the|a|an|my|our|each|every|all|both|\d+)\b)[a-z]+)")
# "Finnish is my first language, which should help": what it might do for them claims nothing.
_MIGHT = re.compile(r",?\s(?=(?:which|and that) (?:should|would|could|might|may)\b)", re.IGNORECASE)
# What someone can show already exists, so it counts as a claim.
SHOWS = re.compile(r"\b(?:show|walk|take|tell) you\b", re.IGNORECASE)


@dataclass(frozen=True)
class Part:
    # None when nothing in the sentence says whose it is.
    side: Side | None
    text: str
    # What someone would like claims nothing about what they've done.
    wish: bool = False
    # What holds for anyone claims nothing about either of them.
    general: bool = False


def part_at(place: int, sentence: str, parts: Iterable[Part]) -> Part | None:
    """The part that has this letter of a sentence in it."""
    end = 0
    for part in parts:
        end = sentence.index(part.text, end) + len(part.text)
        if place < end:
            return part
    return None


# "You plan shifts, and there a double booking costs more." These words hold on to what the
# person said about themselves.
_HOLDS_ON = re.compile(
    r"\b(?:same|too|also|there|both|either|neither|such|so|as well|like|similar(?:ly)?|"
    r"that's|that is|(?:for|on|at|with) (?:that|this|these|those)|more|less|than)\b",
    re.IGNORECASE,
)


def only_about_them(sentence: str, company: str = "") -> bool:
    """Whether it tells the reader what they do, and nothing else: "You build tools for
    developers." """
    if sentence.rstrip(" \"'\u201d").endswith("?") or _HOLDS_ON.search(sentence):
        return False
    return all(part.side == "employer" for part in parts_of(sentence, company))


_YOU = re.compile(r"\byou(?:rs?|'\w+)?\b", re.IGNORECASE)


def speaks_past_them(sentence: str, company: str) -> str | None:
    """The employer's name, where a letter says it and means its reader: "Tulva runs card
    payments." """
    plain = sentence.replace("\u2019", "'")
    names = "|".join(re.escape(name) for name in names_of(company))
    if not names or not (match := re.search(rf"\b(?:{names})\b", plain, re.IGNORECASE)):
        return None
    about_them = all(part.side == "employer" for part in parts_of(plain, company))
    return match[0] if about_them and not _YOU.search(plain) else None


def claims_something(sentence: str, company: str = "") -> bool:
    """Whether it says something about the person that's true or isn't. A wish claims nothing."""
    parts = parts_of(sentence, company)
    return any(
        part.side == "person" and not part.wish and _DOES.search(part.text) for part in parts
    )


# "My first question is ..." has nobody doing anything in it.
_DOES = re.compile(rf"\b(?:{_SUBJECTS})\b", re.IGNORECASE)
_OURS = {"we": "you", "us": "you", "our": "your", "ours": "yours"}
_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?")
# As many words in a row, that one included, as an ad and a letter don't share by accident: in
# what someone would like to do, and in what they say of their own work. Few ads have "ours".
IN_A_WISH, IN_A_CLAIM, WITH_OURS = 4, 6, 3


def speaks_as_them(
    sentence: str, ad: Iterable[str], own: Iterable[str] = ()
) -> tuple[str, str] | None:
    """The ad's "ours" in a letter, and what it has to be there: "I'd connect the harbours'
    systems to ours" is right only for someone who works there."""
    found = _their_ours(sentence, ad, own)
    return (found[0], _OURS[found[0].lower()]) if found else None


def said_to_them(sentence: str, ad: Sequence[str], own: Sequence[str] = ()) -> str:
    """The same with "yours" in the place of the ad's "ours"."""
    while found := _their_ours(sentence, ad, own):
        word = _OURS[found[0].lower()]
        word = word.capitalize() if found[0][0].isupper() else word
        sentence = f"{sentence[: found.start()]}{word}{sentence[found.end() :]}"
    return sentence


def _their_ours(sentence: str, ad: Iterable[str], own: Iterable[str]) -> re.Match[str] | None:
    plain = sentence.replace("\u2019", "'")
    words = list(_WORD.finditer(plain))
    if _OURS.keys().isdisjoint(word[0].lower() for word in words):
        return None
    stems = [in_stems(word[0]) for word in words]
    theirs, mine = ([f" {in_stems(line)} " for line in lines] for lines in (ad, own))
    would = _WISH.search(plain) is not None
    for at, found in enumerate(words):
        if (word := found[0]).lower() not in _OURS:
            continue
        least = IN_A_CLAIM if not would else WITH_OURS if word.lower() == "ours" else IN_A_WISH
        for start in range(max(0, at - least + 1), min(at, len(words) - least) + 1):
            run = f" {' '.join(stems[start : start + least])} "
            if not stems_of(run).keys() - PLAIN or any(run in line for line in mine):
                continue
            if any(run in line for line in theirs):
                return found
    return None


def parts_of(sentence: str, company: str = "") -> list[Part]:
    plain = sentence.replace("\u2019", "'")
    names = names_of(company)
    tools = {name.lower() for name in names if skill_named(name)}
    theirs = "|".join(["you|your|yours", _THEIR_THINGS, *map(re.escape, names)])
    marks = re.compile(rf"\b(?:(?P<person>{_PERSON})|(?P<employer>{theirs}))\b", re.IGNORECASE)
    parts: list[Part] = []
    side: Side | None = None
    start = after_mark = 0
    wishing = False

    def add(until: int | None) -> None:
        """The part from `start` on. `wishing` is whether the one before it was a wish that
        goes on here."""
        nonlocal wishing
        part = _part(side, plain[start:until], wishing)
        claims = side == "person" and not part.wish
        if claims and (might := _MIGHT.search(part.text)):
            parts.append(Part(side, part.text[: might.start()]))
            parts.append(Part(side, part.text[might.end() :], wish=True))
        elif parts and parts[-1].wish and claims:
            claimed, *what_for = _WHAT_FOR.split(part.text, maxsplit=1)
            parts.append(Part(side, claimed))
            parts.extend(Part(side, text, wish=True) for text in what_for)
        else:
            parts.append(part)
        wishing = part.wish and _GOES_ON.search(part.text) is not None

    for mark in marks.finditer(plain):
        found: Side = "person" if mark["person"] else "employer"
        if mark[0].lower() == "you" and _FOR_YOU.search(plain[: mark.start()]):
            continue
        if _is_anyone(plain, mark):
            continue
        # "I know Grafana well" is about the person, also in a letter to Grafana Labs.
        if (
            side == "person"
            and mark[0].lower() in tools
            and not _ACTS.match(plain, mark.end())
            and not _CLAUSE.search(plain, after_mark, mark.start())
        ):
            continue
        subject = re.fullmatch(rf"you|{_SUBJECTS}", mark[0], re.IGNORECASE) is not None
        # "I'd like to use my ten years of Kafka" ends in a claim, and "to work next to me" doesn't.
        owns = mark[0].lower() in ("my", "our")
        after_wish = owns and (wishing or _WISH.search(plain[start : mark.start()]))
        if side and (found != side or subject or after_wish):
            cut = _cut(plain, after_mark, mark.start(), subject=subject)
            add(cut)
            start = cut
        side, after_mark = found, mark.end()
    add(None)
    return [part for part in parts if part.text]


def _is_anyone(sentence: str, mark: re.Match[str]) -> bool:
    """Whether a "you" isn't the reader but anyone. In "when you run a rink, you learn to look
    down" neither is."""
    if mark[0].lower() != "you":
        return False
    before = sentence[: mark.start()]
    if _ANYONE.match(sentence, mark.end()) or _TO_ANYONE.search(before):
        return True
    after = [you.end() for you in _YOU.finditer(sentence, mark.end())]
    return bool(_WHENEVER.search(before)) and any(_ANYONE.match(sentence, end) for end in after)


def _cut(sentence: str, after: int, mark: int, *, subject: bool) -> int:
    """Where the words before a mark stop belonging to the one before it."""
    clauses = list(_CLAUSE.finditer(sentence, after, mark))
    if clauses:
        return clauses[-1].start()
    perhaps = list(_PERHAPS.finditer(sentence, after, mark))
    if perhaps:
        between = sentence[perhaps[-1].end() : mark].strip()
        if not between or (subject and _LEADS_IN.match(between)):
            return perhaps[-1].start()
    return mark


def _part(side: Side | None, text: str, goes_on: bool) -> Part:
    text = text.strip(" ,;:")
    wish = goes_on or _WISH.search(text) is not None
    general = side is None and any(_is_anyone(text, you) for you in _YOU.finditer(text))
    return Part(side, text, side != "employer" and wish and not SHOWS.search(text), general)
