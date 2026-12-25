"""What an ad wants done, and how someone would say it across a table.

"You will build data products, ensuring that metadata, lineage and quality are in place" is how
an ad talks. In a conversation it's "Here you'd build data products".
"""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Literal

from landswell.letters.sources import BothSides
from landswell.letters.text import sentences_of
from landswell.llm.grounding import Line
from landswell.matching.explain import shortened
from landswell.reading.blocks import parse_blocks, split_sections, states_a_fact
from landswell.sources.text import fold

THE_WORK = "The work"
# What fits into a question as a whole, and as much as is left of a longer line.
WHOLE, ROOM = 130, 110
# Fewer words than this don't say what the work is.
FEWEST_WORDS = 4


@dataclass(frozen=True)
class Work:
    # "build data products" goes after "you'd" and "building data products" after "you'd be".
    # Anything else only works as a quote.
    form: Literal["do", "doing", "words"]
    text: str


# Finding them

# "You'll build", "In this role, you will", "Pääset rakentamaan", "Du kommer att".
_YOUR_WORK = re.compile(
    r"(?:[^.,]{0,60}, )?(?:in this role|you(?:'ll|\u2019ll| will| get to| are going to)\b|"
    r"your (?:work|job|tasks|main|key|responsib)|"
    r"(?:työ|teh)?tehtävä\w*|vastaat|pääset|työskentelet|tulet|"
    r"du (?:kommer|ansvarar|arbetar|får|skal|vil|wirst))",
    re.IGNORECASE,
)
# What they ask for and what they say about themselves stands under the same headings.
_NOT_THE_WORK = re.compile(
    r"(?:\d+\+?|some|several|relevant|proven|strong|solid|excellent|good|great|fluen\w+|deep|"
    r"experience\w*|bachelor\w*|master['\u2019]?s?|degree|(?:hands-on|working|full) \w+ experience|"
    r"knowledge of|familiar\w*|ability|able|background|full \S+ fluency|"
    r"(?:are|have|has|you(?:['\u2019]re| are)|you(?:['\u2019]ve| have)) "
    r"(?:an? (?:\w+ ){0,2}(?:engineer|degree|background|understanding|person|\w+er|\w+ist)|"
    r"experience\w*|strong|good|solid|worked|comfortable|able|fluent|proven|passionate)|"
    r"we|we(?:['\u2019](?:re|ll|ve))|our|this (?:role|position|job) (?:is|suits)|over \W?\d|"
    r"must|subject to|every|possibility|opportunity|with us|the (?:role|opportunity))\b",
    re.IGNORECASE,
)


def duties_in(sides: BothSides) -> list[Line]:
    """Ads list what there is to do. In one without a list it's what they say to "you"."""
    english = (sides.found.english or {}).get("lines", {})
    blocks = [
        (block.kind, english.get(block.text, block.text).strip("*\u2022- "))
        for section in split_sections(parse_blocks(sides.job.description_html))
        if section.kind == "duties"
        for block in section.blocks
        if not states_a_fact(block.text)
    ]
    listed = [text for kind, text in blocks if kind == "item" and says_enough(text)]
    if len(listed) < 2:
        listed += [
            sentence
            for kind, text in blocks
            if kind != "item"
            for sentence in sentences_of(text)
            if _YOUR_WORK.match(sentence) and says_enough(sentence)
        ]
    title = fold(sides.job.title)
    listed = [text for text in listed if not _is_the_title(fold(text), title)]
    work = [text for text in listed if not _NOT_THE_WORK.match(text)]
    return [Line(shortened(text), THE_WORK) for text in work or listed]


def _is_the_title(line: str, title: str) -> bool:
    return line in title or (title in line and len(line) < len(title) + 25)


def says_enough(text: str) -> bool:
    return len(text.split()) >= FEWEST_WORDS and not text.endswith((":", "?"))


# Saying them

# What duties begin with. Anything that isn't here is quoted, which is never wrong.
_DEEDS = """
    accelerate accept achieve acquire act adapt add address administer adopt advise advocate
    agree align analyse analyze answer apply architect ask assemble assess assist author
    automate balance be become break bridge bring build capture carry chair challenge
    champion choose clarify classify close co-create co-develop co-lead coach collaborate
    collect communicate compile conduct configure connect consult continue contribute
    convert convey coordinate craft create cultivate curate debug define deliver demonstrate
    deploy design determine develop diagnose dig discover discuss draft drive educate
    elaborate embed empower enable enforce engage enhance enrich ensure equip establish
    evaluate evolve examine execute expand experiment explain explore extend facilitate find
    fine-tune fix flag focus follow foster fuel gather generate get give govern grow guide
    handle harden help hire hold host hunt identify illustrate implement improve incorporate
    increase influence inspire install integrate interact interpret introduce invent
    investigate iterate join keep launch lead learn leverage liaise listen look maintain
    make manage maximise maximize measure meet mentor migrate modernise modernize monitor
    move navigate negotiate nurture onboard operate optimise optimize orchestrate organise
    organize oversee own participate partner perform pick pioneer pitch plan prepare prevent
    prioritise prioritize probe produce promote proofread propose prospect protect prototype
    prove provide publish push qualify raise reach recommend recruit reduce refactor refine
    remove replace represent reproduce resolve respond review roll run safeguard scale scope
    secure seek serve set shape share ship show simplify sit solve speak spend spot stand
    standardise standardize start stay steer streamline strengthen suggest summarise
    summarize supervise support take talk teach tell think track train transform translate triage
    troubleshoot tune turn uncover understand unify uphold upgrade use utilise utilize
    validate verify visualise visualize welcome work write
"""
_VERBS = frozenset(_DEEDS.split())
# These are things as often as deeds: "Test automation" is one, "Test the whole chain" the other.
_EITHER = frozenset({
    "document", "map", "market", "model", "process", "record", "report", "research",
    "test", "travel",
})  # fmt: skip
_A_DEED_BEFORE = frozenset({
    "a", "all", "and", "any", "data", "every", "how", "new", "on", "or", "our", "real",
    "the", "their", "to", "what", "whether", "your",
})  # fmt: skip
_DOUBLED = frozenset({"debug", "dig", "embed", "get", "plan", "run", "set", "ship", "sit", "spot"})


def _doing(verb: str) -> str:
    if verb in _DOUBLED:
        return f"{verb}{verb[-1]}ing"
    if verb.endswith("e") and not verb.endswith("ee") and verb != "be":
        return f"{verb[:-1]}ing"
    return f"{verb}ing"


_DOING = frozenset(map(_doing, _VERBS | _EITHER))
# "You'll also build", "In this role, you will build", "You share", "To build".
_YOU = re.compile(
    r"(?:(?:in|as|on|with|within|at|from|during|here|together)\b[^.,:]{0,60}, )?"
    r"you(?P<are>['\u2019]re| are)?(?:['\u2019](?:ll|d)| will| would| get to| can| may)?"
    r"(?: be going to)?(?: also| then)?(?: (?:have|get) the (?:chance|opportunity) to)? (?=\w)"
    r"|to (?=\w)",
    re.IGNORECASE,
)
# "Support for customers" and "Review of contracts" are things too.
_A_THING = re.compile(r"\w+ of\b|(?:lead|review|support|use) for\b", re.IGNORECASE)
# They end in "ly" and don't say how something is done.
_NO_ADVERB = frozenset({
    "daily", "early", "friendly", "highly", "hourly", "monthly", "newly", "nightly",
    "only", "quarterly", "timely", "weekly", "yearly",
})  # fmt: skip
_BRACKETS = re.compile(r"\s*\([^()]*\)")
_THOUGHT_ENDS = re.compile(
    r"(?<=[^\W\d_])(?<!\b[a-z])(?<!\bincl)(?<!\betc)(?<!\bvs)[.!](?=\s+[\"\u201c]?[^\W\d_a-z])"
    r"|:(?=\s)|;(?=\s)|\s[\u2013\u2014-](?=\s)"
)
# A long line can stop before what's only said on top of it,
_ON_TOP = re.compile(
    r",? (?=(?:so that|such as|including|in order to|to ensure|to make sure|as well as|"
    r"(?:all )?while|where|which|who|ensuring|based on)\b)"
    r"|, (?=(?:from|with|so|both|(?:[a-z]+ly )?[a-z]+ing)\b)"
    rf"|, (?=(?:and|then|and then) (?:[a-z]+ly )?(?:{'|'.join(sorted(_VERBS | _EITHER))})\b)",
    re.IGNORECASE,
)
# or, if there's nothing like that, before how, where or for whom. An "and" comes last.
_DETAILS = re.compile(
    r",? (?=(?:using|with|by|through|across|from|for|within|via|in|on|to|that)\b)", re.IGNORECASE
)
_AND = re.compile(r",? (?=and\b)", re.IGNORECASE)
# "How to", "able to": what's cut off there is missed.
_NEEDS_MORE = re.compile(
    r"\b(?:how|able|ability|need\w*|want\w*|have|going|ready|order|as|up|due|rely|relies|related|"
    r"close\w*|access|respond\w*|responsible|ensur\w+|sure|so|such|and|or|the|an?|of|in|on|our|"
    r"your|their)$",
    re.IGNORECASE,
)
# "Build models, reports": a list that breaks off.
_BREAKS_OFF = re.compile(r", (?![^,]*\b(?:and|or)\b)[^,]{1,40}$", re.IGNORECASE)
# A heading in four words, such as "Set the standard", says less than what comes after it.
_ONLY_A_HEADING = 4


def in_short(text: str) -> Work:
    """The heart of a duty, in a form that goes into a question."""
    thoughts = [thought for thought in _thoughts(_BRACKETS.sub("", text)) if thought]
    said = [_as_said(thought) for thought in thoughts[:2]] or [Work("words", text)]
    # "Agentic investigation. Own parts of the system that finds the cause": the second says it.
    deeds = [work for work in said if work.form != "words"]
    for few in (_ONLY_A_HEADING, FEWEST_WORDS - 2):
        if fuller := [work for work in deeds if len(work.text.split()) > few]:
            return Work(fuller[0].form, _cut(fuller[0].text))
    longest = max(said, key=lambda work: min(len(work.text.split()), FEWEST_WORDS))
    return Work("words", _cut(longest.text))


def _thoughts(text: str) -> Iterator[str]:
    start = 0
    for end in _THOUGHT_ENDS.finditer(text):
        yield text[start : end.start()].strip(" .,:;")
        start = end.end()
    yield text[start:].strip(" .,:;")


def _as_said(text: str) -> Work:
    if to_you := _YOU.match(text):
        rest = text[to_you.end() :]
        return Work("do", f"be {rest}" if to_you["are"] else rest)
    first, _, rest = text.partition(" ")
    second = rest.partition(" ")[0]
    small = f"{first.lower() if first.istitle() else first} {rest}".strip()
    word = first.strip(",").lower()
    if word == "being":
        return Work("do", f"be {rest}")
    if word == "responsible":
        return Work("do", f"be {small}")
    if word.endswith("ly") and word not in _NO_ADVERB and _as_said(rest).form != "words":
        # "Proactively identify risks"
        return Work(_as_said(rest).form, small)
    deed = word in _VERBS or (
        word in _EITHER and (first.endswith(",") or second.strip(",").lower() in _A_DEED_BEFORE)
    )
    if deed and not _A_THING.match(text):
        return Work("do", small)
    if word in _DOING and not _A_THING.match(text):
        return Work("doing", small)
    return Work("words", text)


def _cut(text: str) -> str:
    if len(text) <= WHOLE:
        return text
    for places in (_ON_TOP, _DETAILS, _AND):
        for place in reversed(list(places.finditer(text, 0, ROOM + 1))):
            cut = text[: place.start()]
            fewest = FEWEST_WORDS - 1 if places is _ON_TOP else FEWEST_WORDS
            if len(cut.split()) < fewest or _NEEDS_MORE.search(cut):
                continue
            if not _BREAKS_OFF.search(cut) or text[place.end() :].startswith("including"):
                return cut.rstrip(",;: ")
    return f"{text[:ROOM].rsplit(' ', 1)[0].rstrip(',;: ')}\u2026"


# As an interviewer says it. The second and the third ask in other words than the first.
ASKED: Mapping[str, tuple[str, str, str]] = {
    "do": (
        "Here you'd {}. What have you done that comes closest?",
        "Part of the job is to {}. Where have you done something like it?",
        "We'd also want you to {}. Tell us about something you've done along those lines.",
    ),
    "doing": (
        "Here you'd be {}. What have you done that comes closest?",
        "Part of the job is {}. Where have you done something like it?",
        "You'd also be {}. Tell us about something you've done along those lines.",
    ),
    "words": (
        "Tell us about something you've done that comes close to this: \u201c{}\u201d.",
        "What have you done that's like this: \u201c{}\u201d?",
        "Where have you done something along these lines: \u201c{}\u201d?",
    ),
}


def asked_about(text: str, turn: int) -> str:
    """The question about a duty. `turn` counts the ones that come before it."""
    work = in_short(text)
    return ASKED[work.form][min(turn, 2)].format(work.text)


def shown_by(text: str) -> str:
    """The question about something they ask for, for an ad that doesn't say what the work is."""
    return f"We're looking for this: \u201c{_cut(text.rstrip('. '))}\u201d. What shows that in you?"
