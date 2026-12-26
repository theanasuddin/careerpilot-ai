"""What's left of a sentence without the part that doesn't hold.

A model that's asked to put a sentence right writes a new one, and that one sounds like nobody
else in the letter. Most of the time only the end is wrong: "I cut the search from 2 s to 300 ms,
so residents see their options without waiting" is true up to the comma. So rules cut there first,
and every other word stays the writer's own.
"""

import re
from collections.abc import Iterator

from landswell.letters.text import words_in

# Fewer words than this don't tell anyone much.
_ENOUGH = 5
# "I deployed the model" is a sentence, and "I work" or "I'd start" says nothing. So more has to be
# left where a cut is a guess: before a word such as "with" or "in".
_ENOUGH_BEFORE_A_DETAIL = 6
# "And they went" isn't a thought yet.
_ENOUGH_FOR_A_THOUGHT = 4

_AND = r"(?:and|but|so|yet|or)"
_WHEN = (
    r"(?:when|whenever|if|while|whereas|once|until|unless|because|since|although|though|as|before|"
    r"after)"
)
_THE = r"(?:the|an?|my|our|your|their|its|his|her)"
_SUBJECT = (
    r"(?:I|you|we|they|he|she|it|that|this|there|these|those|nobody|everyone|everybody|someone|"
    rf"{_THE}|all|each|every|both|one|two|some|most|many)(?:'\w+)?"
)
# Where a new thought begins, with someone or something of its own in it.
_THOUGHT = re.compile(rf"(?:[,;]\s+{_AND}|;)\s+(?={_SUBJECT}\s)", re.IGNORECASE)
# Where something is added to the thought before it.
_ADDED = re.compile(
    r"\s+(?=(?:and|or|but|so|because|while|whereas|when|whenever|although|though|until|unless|if|"
    r"as|even|especially|including)\s)|[,;:]\s+(?=\w)",
    re.IGNORECASE,
)
# "In production", "for 5,000 users". A search that went from 2 s to 300 ms didn't go "from 2 s".
_DETAIL = re.compile(
    r"\s+(?=(?:for|with|without|in|on|at|by|from|across|using|under|over|through|during|per|"
    r"within|among|between)\s)(?!\s+(?:at a time|at least|at most|in all|in total|by hand)\b)",
    re.IGNORECASE,
)
# What a sentence can begin with before anyone does anything: "At Havu,", "When it's late,".
_BEGINS_WITH = re.compile(
    r"(?:as|at|in|on|for|during|since|after|before|from|through|over|with|by|when|whenever|if|"
    r"while|because|although|though|once|until|where|which|who|to|today|now|then|there|later|"
    r"recently|currently|still|also|and|but|so|\w+ing|\w+ed|\w+ly)\b[^,;]*,\s+",
    re.IGNORECASE,
)
# "At Havu I built the checks, so ..." is no beginning. Someone does something in it already.
_GOES_ON = re.compile(rf"(?:{_AND}|{_WHEN}|which|who|where|with|\w+ing)\s", re.IGNORECASE)
_I_DO = re.compile(r"\bI(?:'\w+)?\s+\w")
_ITS_OWN_SUBJECT = re.compile(rf"(?:{_WHEN}|which|who|where)\s+(?:{_SUBJECT}\s+)?", re.IGNORECASE)
_SAYS_WHICH = re.compile(r"\b(?:that|which|who|where)\s.*", re.IGNORECASE)
_HAS_A_VERB = re.compile(
    r"\w\s+(?:(?:is|are|was|were|has|have|had|do|does|did|can|could|will|would|should|must|may|"
    r"might|needs?|runs?|ran|takes?|took|uses?|works?|gets?|got|goes|went|makes?|made|keeps?|kept|"
    r"comes?|came|gives?|gave|shows?|holds?|held|stops?|starts?|begins?|builds?|built|opens?|"
    r"reads?|writes?|wrote|sells?|plans?|wants?|depends?|relies|rely|fills?|feeds?|brings?|"
    r"brought|sends?|sent|knows?|knew|sees?|saw|says?|said|tells?|told|asks?|finds?|found|lets?|"
    r"grows?|grew|means?|meant|learns?|learnt|stands?|stood|sits?|sat)\b|\w+ed\b)|"
    r"\w+'(?:s|re|ve|d|ll|m)\s",
    re.IGNORECASE,
)
_SOMEONE = re.compile(
    r"(?:I|you|we|they|it|that|this|there|nobody|everyone)(?:'\w+)?\s", re.IGNORECASE
)
# The person, or the reader. Anything else at the start may be about what was said before.
_ONE_OF_US = re.compile(r"(?:I|you|we|nobody)(?:'\w+)?\s", re.IGNORECASE)
_LOOKS_BACK = re.compile(
    r"\b(?:it|its|they|them|their|he|she|him|her|ones|these|those|each of|both)\b", re.IGNORECASE
)
# How the last thought of a sentence begins, and one that hasn't come to its point: ", and when a
# number looks wrong".
_LAST_THOUGHT = re.compile(rf"[,;:]\s+(?=(?:{_AND}|{_WHEN}|which|where|who)\s)", re.IGNORECASE)
_UNFINISHED = re.compile(rf"{_AND}\s+{_WHEN}\s", re.IGNORECASE)
_LINK = re.compile(rf"(?:{_AND}|{_WHEN}|which|where|who)\s+", re.IGNORECASE)
_NEEDS_A_VERB = re.compile(rf"(?:{_AND}\s+{_SUBJECT}|{_WHEN}|which|where|who)\s", re.IGNORECASE)
# "The sales" isn't what "the sales and stock reports" are, and "Python, Go" isn't a list.
_SHARES_A_WORD = re.compile(rf"\b{_THE}\s+\w+$", re.IGNORECASE)
_TWO_WORDS = re.compile(rf"\s+(?:and|or)\s+(?!{_THE}\s)[\w-]+\s+[\w-]+", re.IGNORECASE)
_IN_A_LIST = re.compile(rf",\s+(?!(?:{_AND}|{_WHEN}|which|where|who)\s)[^,;:]+$", re.IGNORECASE)
_AND_OR = re.compile(r"\s+(?:and|or)\s", re.IGNORECASE)
# Nothing can end with one of these.
_HANGS = re.compile(
    rf"(?:\b(?:{_THE}|to|of|in|on|at|for|with|from|by|and|or|but|so|that|which|who|is|are|was|were|"
    r"be|been|being|has|have|had|do|does|did|can|could|will|would|should|must|may|might|not|no|"
    r"very|more|most|less|both|either|neither|between|as|than|such|about|before|after|since|until|"
    r"during|if|when|where|while|how|what|why|because|also|just|only|like|love|want|need|get|make|"
    r"made|let|help|helped|start|starting|begin|work|working|worked|look|looking|looked|talk|"
    r"responsible|interested|able|unable|used|based|new|sure|glad|happy|ready|curious|keen|"
    r"together|similar|different|close|related|i|you|we|they|it|he|she)|"
    r"\w+n't|'(?:s|re|ve|d|ll|m))\W*$",
    re.IGNORECASE,
)
_NO = re.compile(
    r"\b(?:not|never|no|nobody|nothing|without|neither|nor|only|\w+n't)\b", re.IGNORECASE
)


def shorter(sentence: str) -> list[str]:
    """What can stand on its own when the end of a sentence goes, or its beginning. The one with the
    most words comes first."""
    plain = sentence.strip()
    if plain.rstrip("\"'\u201d)").endswith("?"):
        # Half a question asks something else.
        return []
    whole = [_ended(each) for each in _parts_of(plain) if not _HANGS.search(each)]
    good = [each for each in dict.fromkeys(whole) if words_in(each) >= _ENOUGH]
    return sorted(good, key=lambda each: -words_in(each))


def _parts_of(sentence: str) -> Iterator[str]:
    main, does = _where_it_starts(sentence)
    ends = {cut.start() for cut in _THOUGHT.finditer(sentence, does)}
    ends |= {cut.start() for cut in _ADDED.finditer(sentence, does)}
    if not _NO.search(sentence):
        # "I haven't worked with Kafka" isn't "I haven't worked".
        ends |= {
            cut.start()
            for cut in _DETAIL.finditer(sentence, does)
            if words_in(sentence[does : cut.start()]) >= _ENOUGH_BEFORE_A_DETAIL
        }
    for end in ends:
        if _is_whole(sentence[does:end]) and not _breaks_a_row(sentence[does:end], sentence[end:]):
            yield sentence[:end]
    # "It takes a second, and I can show you how" without its first half, and "With my love of
    # tests, I wrote one" without what it begins with.
    for start in [main, *(cut.end() for cut in _THOUGHT.finditer(sentence))]:
        rest = sentence[start:]
        if start and _ONE_OF_US.match(rest) and not _LOOKS_BACK.search(rest):
            yield rest


def _where_it_starts(sentence: str) -> tuple[int, int]:
    """Where the thought itself starts, behind "At Havu, where I've been since 2023,", and where
    someone does something in it."""
    start = 0
    while found := _BEGINS_WITH.match(sentence, start):
        end = found.end()
        if _GOES_ON.match(sentence, end) and (does := _who_does(sentence, start, end)) is not None:
            return start, does
        start = end
    return start, start


def _who_does(sentence: str, start: int, end: int) -> int | None:
    """Where someone does something in what a sentence begins with. "When I joined" doesn't
    count."""
    its_own = _ITS_OWN_SUBJECT.match(sentence, start)
    if found := _I_DO.search(sentence, its_own.end() if its_own else start, end):
        return found.start()
    does = not its_own and _HAS_A_VERB.search(_SAYS_WHICH.sub("", sentence[start:end]))
    return start if does else None


def _is_whole(text: str) -> bool:
    """Whether someone does something in it, and in its last thought too."""
    if not _says_something(text):
        return False
    links = [link.end() for link in _LAST_THOUGHT.finditer(text)]
    if not links:
        return True
    last = text[links[-1] :]
    thought = _LINK.sub("", last, count=1)
    return (
        not _UNFINISHED.match(last)
        and words_in(thought) >= _ENOUGH_FOR_A_THOUGHT
        and (not _NEEDS_A_VERB.match(last) or _says_something(thought))
    )


def _says_something(text: str) -> bool:
    return bool(_SOMEONE.match(text) or _HAS_A_VERB.search(text))


def _breaks_a_row(before: str, after: str) -> bool:
    """Whether a cut before an "and" leaves half of what belongs together."""
    if not _AND_OR.match(after):
        return False
    shares = _SHARES_A_WORD.search(before) and _TWO_WORDS.match(after)
    return bool(shares or _IN_A_LIST.search(before))


def _ended(text: str) -> str:
    text = text.strip(" ,;:")
    return f"{text[:1].upper()}{text[1:].rstrip('.')}."
