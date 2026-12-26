"""What rules can say about an answer that someone has practised.

They count: how long it takes to say, "we" against "I", whether it says how the story ended, and
which tools it names that the profile doesn't have. What they can't tell is whether it was any
good, so nothing here is a grade. Whoever practises gets a few remarks at most, because a long
list of faults only makes people nervous, and one of them says what to keep. A model adds what it
takes a listener for (coach.py).
"""

import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Literal

from landswell.interviews.topics import ALIKE_ENOUGH, YEARS, Asked, Point, Topic
from landswell.letters.claims import NOT_YET, Grounds, said_aloud
from landswell.letters.everyday import in_common
from landswell.letters.plan import result_in
from landswell.letters.store import names_company
from landswell.letters.text import as_people_say, sentences_of, words_in
from landswell.llm.grounding import Line
from landswell.reading.numbers import changes_in, numbers_in
from landswell.reading.spelling import is_english

# How fast people talk when they aren't reading.
WORDS_A_MINUTE = 140
# Shorter than this and it says too little, longer and nobody listens any more.
SHORT, LONG = 25, 150
# "No, not yet, but I know RabbitMQ" can be a whole answer.
SHORT_FOR_A_GAP = 12
FEWEST_WORDS = 3
# "No" alone says nothing about what follows it.
FEWEST_TO_QUOTE = 4
# What isn't on the profile always comes up. Of the rest, no more than this.
MOST_CHANGES = 2

Kind = Literal["time", "works", "change", "fact"]


@dataclass(frozen=True)
class Remark:
    kind: Kind
    text: str
    # Their own words that it's about.
    quote: str | None = None


def look_over(
    answer: str, asked: Asked, outline: Sequence[Point], grounds: Grounds, seconds: int | None
) -> list[Remark]:
    """How long it takes, what to keep, what isn't on the profile, and what would help most."""
    took = seconds or round(words_in(answer) / WORDS_A_MINUTE * 60)
    found = [_on_its_length(answer, took, asked.topic, spoken=seconds is not None)]
    if not is_english(answer):
        # The rules only know English words.
        return found
    sentences = [each for line in answer.splitlines() for each in sentences_of(line.strip())]
    if works := _what_works(sentences, asked, grounds):
        found.append(works)
    found += _not_on_the_profile(sentences, asked, grounds)
    changes = _changes(answer, sentences, asked, outline, grounds, spoken=seconds is not None)
    if found[0].kind == "time" and took >= SHORT:
        found += list(changes)[:MOST_CHANGES]
    else:
        # One that says next to nothing needs an example first.
        found += list(changes)[: MOST_CHANGES - 1]
    return found


# How long it is


def time_label(seconds: int) -> str:
    """ "45 seconds", "1 minute 20 seconds", "2 minutes" """
    minutes, rest = divmod(seconds, 60)
    parts = [f"{minutes} minute{'s' * (minutes > 1)}"] if minutes else []
    if rest or not minutes:
        parts.append(f"{rest} second{'s' * (rest != 1)}")
    return " ".join(parts)


def _on_its_length(answer: str, seconds: int, topic: Topic, *, spoken: bool) -> Remark:
    # Nobody types to the second.
    about = seconds if spoken else max(5 * round(seconds / 5), 5)
    said = f"That took {time_label(about)}" if spoken else f"Said aloud, that's {time_label(about)}"
    if seconds < (SHORT_FOR_A_GAP if topic == "gap" else SHORT):
        more = (
            "Say what comes closest to it, and how you'd learn the rest."
            if topic == "gap"
            else "There's room for more: what made it hard, and how did you find the way?"
            if _is_a_result(answer)
            else "There's room for more: what made it hard, and what came of it?"
            if _A_DEED.search(answer)
            else "Add an example: where it was, what you did and what came of it."
        )
        return Remark("time", f"{said}. {more}")
    if seconds > LONG:
        return Remark(
            "time",
            f"{said}. Most people stop listening after two minutes. Which part could go?",
        )
    return Remark("time", f"{said}, which is a good length.")


# "I added an index", "we moved it"
_A_DEED = re.compile(
    r"\b(?:i|we)(?:'ve| have)? (?:also |then |just )?(?:(?!need|want|lik|lov|hop)\w{2,}ed|built|"
    r"made|wrote|written|ran|led|found|cut|set|put|took|taught|fixed)\b",
    re.IGNORECASE,
)


# What works


def _what_works(sentences: Sequence[str], asked: Asked, grounds: Grounds) -> Remark | None:
    """The words to keep, where counting can tell."""
    if asked.topic in ("work", "skill", "story"):
        why, holds = "It says what came of it, with a number. People remember that.", _is_a_result
    elif asked.topic == "motive":
        theirs = _about_them(grounds)
        why = "You couldn't say this to any other employer."

        def holds(said: str) -> bool:
            return any(in_common(said, line) >= 2 for line in theirs)

    elif asked.topic == "gap" and any(map(_WOULD_LEARN.search, sentences)):
        why = "You say it plainly, and then how you'd learn it. That's easy to believe."

        def holds(said: str) -> bool:
            return bool(NOT_YET.search(said) or _HONEST.search(said))

    else:
        return None
    quote = _the_words(sentences, holds)
    return Remark("works", why, quote) if quote else None


_JOINED = re.compile(r"^(?:and|but|so|then) ", re.IGNORECASE)


def _the_words(sentences: Sequence[str], holds: Callable[[str], bool]) -> str | None:
    """The sentence that has it, or the part of the sentence that's enough."""
    said = next(filter(holds, sentences), None)
    if said is None:
        return None
    parts = [part for part in re.split(r"(?<=[,;:]) ", said) if words_in(part) >= FEWEST_TO_QUOTE]
    return _JOINED.sub("", next(filter(holds, parts), said).strip(" ,;:."))


def _is_a_result(said: str) -> bool:
    """ "from 900 ms to 200 ms", "30% fewer calls", "now it takes 2 hours" """
    if changes_in(said) or _SO_MUCH.search(said):
        return True
    return bool(result_in(said) and _AFTERWARDS.search(said))


_SO_MUCH = re.compile(
    r"\b(?!100\b)\d+\s?%|(?<!hundred )\bper ?cent\b|\b(?:halv|doubl|tripl)(?:ed|ing)\b|"
    r"\bin half\b|"
    r"\b(?:times|twice) (?:as |faster|slower|more|less|fewer|shorter|cheaper|smaller|quicker)",
    re.IGNORECASE,
)
_AFTERWARDS = re.compile(
    r"\b(?:now (?:it|they|the|that|this|we (?:need|have|get|do|save|spend|serve|handle))|"
    r"now (?:takes?|runs?|needs?|costs?|lasts?|loads?|opens?|happens?|serves?|handles?)|"
    r"since then|in the end|after that|afterwards|as a result|from then on|instead of|"
    r"faster|quicker|shorter|cheaper|fewer|less)\b",
    re.IGNORECASE,
)


# What isn't on the profile


def _not_on_the_profile(
    sentences: Sequence[str], asked: Asked, grounds: Grounds
) -> Iterator[Remark]:
    found = said_aloud(sentences, grounds)
    # "Kafka is something I've read about" names it without claiming anything.
    only_named = asked.topic == "gap" and not _USED.search(" ".join(sentences))
    for tool in found.tools[:MOST_CHANGES]:
        if only_named and tool in asked.about.split(" or "):
            continue
        yield Remark(
            "fact",
            f"You named {tool}, which isn't on your profile. If you've worked with it, add it "
            "there, so that your CV says it too. If not, say so before they ask.",
        )
    if found.years:
        yield Remark("fact", f"{found.years} Say the same number as your CV.")


_HONEST = re.compile(r"^(?:no|not)\b|\bhaven't\b|\bhave not\b|\bnever\b", re.IGNORECASE)
_USED = re.compile(
    r"^(?:yes|yeah|sure)\b|\bi(?:'ve| have)? (?:\w+ )?(?:used?|worked with|built|ran|run|set up|"
    r"wrote|written|maintain\w*|operat\w+)\b",
    re.IGNORECASE,
)


# What would help


def _changes(
    answer: str,
    sentences: Sequence[str],
    asked: Asked,
    outline: Sequence[Point],
    grounds: Grounds,
    *,
    spoken: bool,
) -> Iterator[Remark]:
    """The most useful first."""
    if life := _LIFE.search(answer):
        yield Remark(
            "change",
            "You don't have to tell them this, and they may not ask about it.",
            quote=life[0],
        )
    if bitter := _BITTER.search(answer):
        yield Remark(
            "change",
            "Say what you did about it instead. They'll wonder what you'd say about them.",
            quote=bitter[0],
        )
    yield from _BY_TOPIC.get(asked.topic, _nothing)(answer, sentences, asked, outline, grounds)
    if small := _SMALLER.search(answer):
        yield Remark("change", "This makes it sound smaller than it is.", quote=small[0])
    if remark := _on_who_did_it(answer):
        yield remark
    if spoken and (remark := _on_filler(answer)):
        yield remark


_LIFE = re.compile(
    r"\b(?:my (?:wife|husband|spouse|boyfriend|girlfriend|children|kids?|son|daughter|age|religion|"
    r"faith|church|health|illness|pregnancy|marriage|divorce|debts?)|"
    r"i(?:'m| am) (?:married|pregnant|divorced|\d\d years old))\b",
    re.IGNORECASE,
)
_BITTER = re.compile(
    r"\b(?:boss|manager|lead|cto|ceo|colleagues?|co-?workers?|team|company|management|they|he|she)"
    r"\b[^.?!]{0,30}\b(?:terrible|awful|horrible|stupid|idiots?|incompetent|toxic|useless|lazy|"
    r"clueless)\b|\bi hated\b",
    re.IGNORECASE,
)
_SMALLER = re.compile(
    r"\b(?:i(?:'m| am) (?:not (?:really )?an? expert|no expert)|(?:just|only) an? (?:small|little|"
    r"tiny|simple|student|hobby)[^,.;?!]{0,30}|nothing (?:special|fancy|much)|"
    r"(?:sorry|i don't know) if (?:this|that) (?:makes sense|answers)[^,.;?!]{0,20}|"
    r"i was (?:just )?lucky)\b",
    re.IGNORECASE,
)


def _nothing(*_: object) -> Iterator[Remark]:
    return iter(())


def _on_the_opening(
    answer: str, sentences: Sequence[str], asked: Asked, outline: Sequence[Point], grounds: Grounds
) -> Iterator[Remark]:
    end = " ".join(sentences[-3:])
    if not names_company(end, grounds.company) and not _COMES_TO_THEM.search(end):
        yield Remark(
            "change", "End with why you're here: one sentence on what made you apply for this job."
        )


_COMES_TO_THEM = re.compile(
    r"\b(?:this (?:job|role|position|company|team)|yours?|you|here|appl(?:y|ied)|look(?:ing)? for|"
    r"next step|that's why|brings me|i'd (?:like|love) to|i want to)\b",
    re.IGNORECASE,
)


def _on_the_motive(
    answer: str, sentences: Sequence[str], asked: Asked, outline: Sequence[Point], grounds: Grounds
) -> Iterator[Remark]:
    theirs = _about_them(grounds)
    if theirs and all(in_common(answer, line) < 2 for line in theirs):
        yield Remark(
            "change",
            f"You could say this to any employer. Name one thing that only "
            f"{as_people_say(grounds.company)} does.",
        )


def _about_them(grounds: Grounds) -> list[Line]:
    """What the ad says about them and the work, and not about whom they look for."""
    return [line for line in grounds.ad if line.where in ("The employer", "The work", "In short")]


def _on_a_story(
    answer: str, sentences: Sequence[str], asked: Asked, outline: Sequence[Point], grounds: Grounds
) -> Iterator[Remark]:
    """Whether it says how it ended. Best of all with a number, and their profile may have it."""
    if (told := result_in(answer)) == 2:
        return
    shown = next(
        (
            point
            for point in outline
            if point.kind == "profile"
            and result_in(point.text) == 2
            and not numbers_in(point.text) <= numbers_in(answer)
            # They may be telling another story.
            and in_common(answer, Line(point.text)) >= ALIKE_ENOUGH
        ),
        None,
    )
    if shown:
        yield Remark(
            "change", "Your profile has a number that belongs in this answer.", quote=shown.text
        )
    elif not told and not _ENDED.search(answer):
        yield Remark(
            "change",
            "It doesn't say how it ended. What came of it? A number helps, even a rough one.",
        )


_ENDED = re.compile(
    r"\b(?:in the end|at the end|finally|since then|as a result|so now|now (?:it|we|they|the)|"
    r"ended up|turned out|it (?:worked|helped|paid off)|went live|afterwards|the result|"
    r"after that|from then on|that way|which meant|no longer|never (?:happened|came|broke|failed)|"
    r"still (?:use|uses|using|runs?|running)|learned|halved|doubled|faster|shorter|fewer|less)\b",
    re.IGNORECASE,
)


def _on_a_gap(
    answer: str, sentences: Sequence[str], asked: Asked, outline: Sequence[Point], grounds: Grounds
) -> Iterator[Remark]:
    honest = NOT_YET.search(answer) or _HONEST.search(answer) or _USED.search(answer)
    if asked.about != YEARS and not honest:
        said = next((point.text for point in outline if point.kind == "say"), None)
        yield Remark(
            "change",
            "Say it plainly first. People trust the rest of the answer more after that.",
            quote=said,
        )
    if not _WOULD_LEARN.search(answer):
        yield Remark(
            "change",
            "Say how you'd get going with it: what you know already, and what you'd do first.",
        )


_WOULD_LEARN = re.compile(
    r"\b(?:learn\w*|pick (?:it|that|this|them)? ?up|read\w*|course|tr(?:y|ied|ying)|similar|"
    r"close(?:st)?|like|same|instead|comparable|get going|get into|start(?:ed)? with|first)\b",
    re.IGNORECASE,
)


_BY_TOPIC = {
    "opening": _on_the_opening,
    "motive": _on_the_motive,
    "work": _on_a_story,
    "skill": _on_a_story,
    "story": _on_a_story,
    "gap": _on_a_gap,
}

_I = re.compile(r"\b(?:i|i'[a-z]+|me|my|mine|myself)\b", re.IGNORECASE)
_WE = re.compile(r"\b(?:we|we'[a-z]+|us|our|ours)\b", re.IGNORECASE)
# "We" this often, and more often than "I".
MANY_WE = 4


def _on_who_did_it(answer: str) -> Remark | None:
    we, i = len(_WE.findall(answer)), len(_I.findall(answer))
    if we < MANY_WE or we <= i:
        return None
    return Remark(
        "change",
        f"You said \u201cwe\u201d {we} times and \u201cI\u201d {_times(i)}. "
        "They want to know which part was yours.",
    )


def _times(count: int) -> str:
    return {0: "never", 1: "once", 2: "twice"}.get(count, f"{count} times")


_FILLERS = (
    "basically", "actually", "you know", "kind of", "sort of", "honestly", "literally",
    "obviously", "i mean", "i guess", "um", "uh", "erm", "like",
)  # fmt: skip
# "I like it" and "something like this" say something.
_LIKE = re.compile(
    r"(?<![\w'])(?:was|were|is|just|and|but|so|it's|that's)?,? ?\blike,", re.IGNORECASE
)
MANY_FILLERS = 4


def _on_filler(answer: str) -> Remark | None:
    counts = {
        word: len(
            (_LIKE if word == "like" else re.compile(rf"\b{word}\b", re.IGNORECASE)).findall(answer)
        )
        for word in _FILLERS
    }
    word = max(counts, key=lambda each: counts[each])
    if counts[word] < MANY_FILLERS:
        return None
    return Remark(
        "change",
        f"You said \u201c{word}\u201d {counts[word]} times. A short silence sounds better.",
    )
