"""Finding what makes a letter sound like a machine wrote it, or like nobody in particular.

The rules come from the project's writing guide and from the phrases that recruiters see in
every other letter. Each finding says in plain words what to do about it. They're advice: a
person can keep a sentence as it is.
"""

import re
from collections.abc import Iterable, Sequence, Set
from dataclasses import dataclass

from landswell.letters.text import words_in, written_out
from landswell.llm.grounding import in_stems
from landswell.reading.skills import find_skills
from landswell.voice.measure import SHORT_FORM
from landswell.voice.voice import Voice

# As many words in a row as an ad and a letter share by accident.
COPIED = 8
# When so many of them are on the profile too, they're the person's own.
THEIR_OWN = 6
SAME_START = 3


@dataclass(frozen=True)
class Habit:
    """Something people and models write out of habit."""

    # "“robust”", or None when it's about the whole sentence.
    what: str | None
    say: str

    def __str__(self) -> str:
        return f"{self.what}: {self.say}" if self.what else self.say


def _any(*words: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{'|'.join(words)})\b", re.IGNORECASE)


_AM = r"(?:i am|i'm|i have been|i've been)"
_VERY = r"(?:very |truly |really |genuinely |deeply |particularly |especially |so )?"
_GOOD = (
    r"(?:perfect|ideal|great|good|strong|excellent|natural|right|exceptional|outstanding|valuable)"
)

# In this order, because one sentence gets at most one finding of each kind.
_PHRASES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        _any(
            rf"{_AM} (?:writing|reaching out)(?: to you)?(?: to| about| in| regarding)",
            r"(?:would|'d) like to (?:apply|express|submit)",
            r"express(?:ing)? my (?:\w+ )?interest",
            r"with (?:great|much|keen) (?:interest|enthusiasm|excitement)",
            r"please (?:accept|find|consider) (?:this|my|attached)",
            r"came across (?:your|this|the)",
        ),
        "Many letters open like this. Start with something you've done.",
    ),
    (
        _any(
            rf"{_AM} {_VERY}(?:excited|thrilled|delighted|eager|enthusiastic|passionate|honou?red)",
            r"(?:my )?passion(?:ate)?(?: for| about)?",
            r"excite[sd]? (?:me|by|about)",
            r"thrill(?:ed|s)?",
        ),
        "Say what interests you instead of how excited you are.",
    ),
    (
        _any(
            rf"{_GOOD} (?:fit|match|candidate|addition|asset)",
            r"well[- ](?:suited|positioned|equipped|placed)",
            r"align(?:s|ed|ing|ment)?(?: \w+)? with",
            r"lin(?:e|es|ed|ing) up (?:\w+ )?with",
            r"(?:match(?:es|ed|ing)?|fit(?:s|ted|ting)?|mirror(?:s|ed|ing)?|serv(?:e|es|ing)|"
            r"address(?:es|ed|ing)?|support(?:s|ed|ing)?|answer(?:s|ed|ing)?) "
            r"(?:[\w'-]+ ){0,4}?(?:needs?|requirements?|focus|goals|expectations|call for)",
            r"(?:maps?|mapped|translat(?:es?|ed|ing)|carr(?:y|ies|ied)) (?:\w+ly |well |right )?"
            r"(?:over )?(?:to|onto|into)",
            r"(?:exactly|precisely|just) what (?:you|the \w+|[\w'-]+) "
            r"(?:need|want|ask|describe|do|are|is|look)s?",
            r"(?:match(?:es|ed)?|fits?|suits?|mirrors?|echoes) "
            r"(?:that|this|your|my|well|nicely|perfectly|closely|directly)",
            r"(?:the |a )?(?:very )?same (?:kind|sort|type) of (?:\w+ )?"
            r"(?:work|problems?|things?|challenges?|tasks?)",
            r"relevant(?: (?:to|for))?|transferable",
            r"feels? (?:familiar|natural|right at home)",
            r"resonate[sd]?",
            r"(?:confident|certain|convinced)(?: that)? (?:i|my)",
            r"i believe (?:that )?(?:i|my)",
            r"makes? me (?:a|an|the)",
            r"meets? (?:all )?(?:of )?your requirements",
        ),
        "Leave it to them to judge how well you fit. Say what you did instead.",
    ),
    (
        _any(
            r"proven (?:track record|ability|experience|expertise)",
            r"track record",
            r"(?:extensive|vast|deep|broad|rich|solid|strong|robust|comprehensive|significant)"
            r"(?: \w+)? (?:experience|expertise|knowledge|understanding|background|skills?"
            r"|foundation|command|grasp|proficiency)",
            r"(?:highly|deeply) (?:skilled|motivated|experienced|proficient|qualified|organi[sz]ed"
            r"|committed)",
            r"seasoned",
            r"(?:results|detail|goal|solution)s?[- ](?:driven|oriented|focused)",
            r"self[- ](?:starter|motivated|driven)",
            r"team player",
            r"(?:quick|fast) learner",
            r"hit the ground running",
            r"wealth of",
            r"hands[- ]on (?:experience|expertise|knowledge)",
            r"strong (?:communicator|communication)",
            r"adept(?: at| in)?",
            # Not Excel, where reports come from.
            r"(?-i:excel(?:s|led)?)(?: at| in)?",
            r"thrive[sd]?(?: at| in| on)?",
            r"think outside the box",
        ),
        "Anyone could say this about themselves. Name the work that shows it.",
    ),
    (
        _any(
            r"(?:world|best)[- ](?:class|in[- ]class)",
            r"industry[- ]leading",
            r"renowned",
            r"esteemed",
            r"prestigious",
            r"(?:impressed|inspired) by",
            r"(?:i|deeply|greatly) admire",
            r"your (?:\w+ )?(?:commitment|dedication|passion)",
            r"(?:innovative|exciting|dynamic) (?:company|team|organi[sz]ation|environment|work"
            r"|projects?)",
            r"fast[- ]paced",
        ),
        "This flatters them. Say what in the work itself interests you.",
    ),
    (
        _any(
            r"(?:meaningful|real|lasting|positive|significant|immediate|tangible|direct) "
            r"(?:impact|difference|contribution)",
            r"make (?:an?|the) (?:impact|difference)",
            r"driv(?:e|es|ing) (?:\w+ )?(?:innovation|impact|value|results|growth|success|change)",
            r"(?:add|bring|deliver|create|generat)(?:s|e|es|ing)? (?:\w+ )?(?:value|expertise)",
            r"(?:continued|ongoing|future|overall|mutual) success",
            r"(?:to )?(?:the )?next level",
            r"push(?:ing)? (?:the )?boundaries",
            r"at the (?:forefront|intersection|heart) of",
            r"unique (?:opportunity|blend|combination|perspective|set)",
        ),
        "Big words that say little. Name what you'd do for them.",
    ),
    (
        _any(
            r"(?:welcome|appreciate|relish|value) the (?:opportunity|chance)",
            r"(?:opportunity|chance) to (?:discuss|contribute|bring|leverage|further|join)",
            r"at your (?:earliest )?convenience",
            r"look(?:ing)? forward to (?:discussing|contributing|the (?:opportunity|possibility))",
            r"thank you for (?:your )?(?:time and )?consider(?:ation|ing)(?: my application)?",
            r"discuss how (?:i|my)",
        ),
        "A stock ending. Offer something concrete, such as when you can talk.",
    ),
)

_WORDS = _any(
    r"delv(?:e|es|ed|ing)",
    r"leverag(?:e|es|ed|ing)",
    r"utili[sz](?:e|es|ed|ing)",
    r"spearhead(?:s|ed|ing)?",
    r"harness(?:es|ed|ing)?",
    r"foster(?:s|ed|ing)?",
    r"empower(?:s|ed|ing|ment)?",
    r"elevat(?:e|es|ed|ing)",
    r"enhanc(?:e|es|ed|ing|ement|ements)",
    r"streamlin(?:e|es|ed|ing)",
    r"underscor(?:e|es|ed|ing)",
    r"showcas(?:e|es|ed|ing)",
    r"facilitat(?:e|es|ed|ing)",
    r"embark(?:s|ed|ing)?",
    r"orchestrat(?:ed|ing) (?:a|an|the|cross)",
    r"garner(?:s|ed|ing)?",
    r"bolster(?:s|ed|ing)?",
    r"robust(?:ly|ness)?",
    r"seamless(?:ly)?",
    r"cutting[- ]edge",
    r"state[- ]of[- ]the[- ]art",
    r"groundbreaking",
    r"transformative",
    r"innovative",
    r"pivotal",
    r"crucial(?:ly)?",
    r"vital",
    r"holistic(?:ally)?",
    r"multifaceted",
    r"nuanced",
    r"intricate",
    r"meticulous(?:ly)?",
    r"paramount",
    r"invaluable",
    r"testament",
    r"tapestry",
    r"realm",
    r"synerg(?:y|ies|istic)",
    r"ecosystems?",
    r"cross[- ]functional(?:ly)?",
    r"end[- ]to[- ]end",
    r"best practices",
    r"actionable",
    r"impactful",
    r"vibrant",
    r"keen(?:ly)?",
    r"furthermore",
    r"moreover",
    r"additionally",
    r"notably",
    r"thereby",
    r"myriad",
    r"plethora",
)
# Words from reports. They're no mistake in somebody's own letter. In the place of an everyday word
# they make a sentence sound like nobody.
_OFFICE = _any(
    r"identif(?:y|ies|ied|ying)",
    r"optimi[sz](?:e|es|ed|ing|ations?)",
    r"bottlenecks?",
    r"implement(?:s|ed|ing|ations?)?",
    r"integrat(?:e|es|ed|ing|ions?)",
    r"functionalit(?:y|ies)",
    r"demonstrat(?:e|es|ed|ing)",
    r"initiat(?:e|es|ed|ing|ives?)",
    r"perform(?:s|ed|ing|ance)?",
    r"simultaneous(?:ly)?",
    r"numerous",
    r"various",
    r"multiple",
    r"obtain(?:s|ed|ing)?",
    r"achiev(?:e|es|ed|ing)",
    r"regarding",
    r"prior to",
    r"in order to",
)
_NOT_ONLY = _any(
    r"not (?:only|just|merely|simply)\b.{3,120}?\b(?:but|it's|they're)",
    r"(?:isn't|wasn't|aren't|weren't) (?:just|only|merely|simply)",
    r"more than (?:just|simply|merely)",
    r"rather than (?:just|simply|merely)",
)
_TAIL = re.compile(
    r",\s+(?:and |thereby |thus |while |further |ultimately |directly |effectively )?"
    # "Automating deployment and ensuring reliability" has two of them.
    r"(?:\w+ing (?:[\w-]+ ){1,4}?and )?"
    r"(ensuring|enabling|allowing|highlighting|showcasing|demonstrating|reflecting|underscoring|"
    r"automating|streamlining|simplifying|optimi[sz]ing|boosting|increasing|deepening|"
    r"emphasi[sz]ing|fostering|contributing|making|helping|providing|giving|driving|improving|"
    r"enhancing|reinforcing|strengthening|supporting|resulting|leading|paving|proving|showing|"
    r"keeping|letting|bringing|adding|meaning|gaining|building on|laying)\b",
    re.IGNORECASE,
)
# "So the code stays stable" is a guess as well.
_SO_IT_IS = re.compile(
    r",?\s(so (?:that )?(?:[\w']+ ){1,4}?(?:stays?|stayed|keeps?|kept|remains?|remained|is|are|was|"
    r"were|becomes?|became) (?:more |always )?(?:stable|reliable|robust|clean|safe|secure|smooth|"
    r"maintainable|consistent|efficient|scalable|high))\b",
    re.IGNORECASE,
)
_ABOUT_THE_PROFILE = _any(
    r"(?:on|in|from|per|to) my profile",
    r"my profile (?:shows?|lists?|says?|has|doesn't|does not)",
    r"(?:listed|shown|mentioned|described) (?:on|in) my (?:profile|cv|r[e\u00e9]sum[e\u00e9])",
)
# "(2024-08 onward)" and "(2022-2024)".
_DATES = re.compile(r"\((?:[^()]*\b)?(?:19|20)\d\d\b[^()]*\)|\b(?:19|20)\d\d-(?:0[1-9]|1[0-2])\b")
_DASH = re.compile(r"\u2014|\s\u2013\s|\s--?\s|--")
_PRAISED = (
    r"(?:scalable|reliable|efficient|robust|secure|fast|clean|maintainable|innovative|stable|"
    r"flexible|modern|dynamic|collaborative|resilient|performant|accurate|high[- ]quality|"
    r"user[- ]friendly|seamless|effective|consistent|timely|motivated|creative|curious|proactive)"
)
_THREE = re.compile(
    rf"\b{_PRAISED},\s+(?:\w+,?\s+(?:and|yet|but)\s+\w+)|\b\w+,\s+{_PRAISED},?\s+and\s+\w+",
    re.IGNORECASE,
)
_WORD = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)?")
GUESSES = "This tail repeats or guesses. Cut it, or give it a sentence with a fact in it."


def habits_in(
    sentence: str,
    *,
    ad: Iterable[str] = (),
    own: Iterable[str] = (),
    voice: Voice = Voice(),  # noqa: B008
) -> list[Habit]:
    """What to change about one sentence. `ad` has the ad's own lines, to spot copied ones, and
    `own` has the person's. What belongs to the `voice` is no habit."""
    plain = sentence.replace("\u2019", "'")
    found: list[Habit] = []
    if _DASH.search(plain) and not voice.uses_dashes:
        found.append(Habit("the dash", "Use a comma, or make it two sentences."))
    if "!" in plain and not voice.exclaims:
        found.append(Habit("the exclamation mark", "A full stop will do."))
    found += worn_out(plain, voice.familiar)
    found += _never_theirs(plain, voice)
    if match := _NOT_ONLY.search(plain):
        first = " ".join(match[0].split()[:2])
        found.append(Habit(_quoted(first), "Say what it is, and skip what it isn't."))
    if match := _TAIL.search(plain) or _SO_IT_IS.search(plain):
        found.append(Habit(_quoted(f"{match[1]} \u2026"), GUESSES))
    if match := _THREE.search(plain):
        found.append(Habit(_quoted(match[0]), "Three words of praise in a row. Keep one."))
    if match := _ABOUT_THE_PROFILE.search(plain):
        say = "Nobody talks like this. Say the thing itself, as in \u201cI haven't used X\u201d."
        found.append(Habit(_quoted(match[0]), say))
    if match := _DATES.search(plain):
        say = "Dates like this belong in a CV. Say when in words, or leave it out."
        found.append(Habit(_quoted(match[0]), say))
    if (count := words_in(plain)) > voice.longest:
        found.append(Habit(None, f"{count} words is long for one sentence. Make it two."))
    if voice.is_own and (copied := copied_from(plain, voice.passages)):
        say = "That's word for word from the sample you gave us, where it was about something else."
        found.append(Habit(_quoted(copied), say))
    if copied := copied_from(plain, ad, own):
        say = "These words come straight from the ad. Use your own."
        found.append(Habit(_quoted(copied), say))
    return found


def _never_theirs(plain: str, voice: Voice) -> list[Habit]:
    """Words that the person says they never use, and "I've" in a letter that writes words out."""
    found: list[Habit] = []
    for word in voice.avoided:
        if match := re.search(rf"\b{re.escape(word)}(?:e?s|e?d|ing)?\b", plain, re.IGNORECASE):
            found.append(Habit(_quoted(match[0]), "You said that you never use this."))
    if voice.writes_out and (match := SHORT_FORM.search(plain)):
        say = f"This letter writes words out, so it's \u201c{written_out(match[0])}\u201d."
        found.append(Habit(_quoted(match[0]), say))
    return found


def worn_out(text: str, familiar: Set[str] = frozenset()) -> list[Habit]:
    """What stands in every other letter and CV: one finding for each kind of phrase. Single words
    that are `familiar` to someone are theirs."""
    plain = text.replace("\u2019", "'")
    found: list[Habit] = []
    phrases: list[re.Match[str]] = []
    for pattern, say in _PHRASES:
        if match := pattern.search(plain):
            found.append(Habit(_quoted(match[0]), say))
            phrases.append(match)
    for match in _WORDS.finditer(plain):
        if (
            not _is_name(plain, match)
            and match[0].lower() not in familiar
            and not any(phrase.start() <= match.start() < phrase.end() for phrase in phrases)
        ):
            say = "Machines are fond of this word. Use a plainer one, or none."
            found.append(Habit(_quoted(match[0]), say))
            break
    return found


def office_words(text: str) -> set[str]:
    return {match[0].lower() for match in (*_OFFICE.finditer(text), *_WORDS.finditer(text))}


def same_starts(sentences: Sequence[str]) -> set[int]:
    """The sentences that are the third in a row, or later, to begin with "I"."""
    found: set[int] = set()
    run = 0
    for index, sentence in enumerate(sentences):
        run = run + 1 if re.match(r"I(?:'\w+|\u2019\w+)?\b", sentence) else 0
        if run >= SAME_START:
            found.add(index)
            run = 0
    return found


SAME_START_HABIT = Habit(
    None,
    "Three sentences in a row begin with \u201cI\u201d. Begin one with when or where it was.",
)
SAID_TWICE = Habit(None, "The letter says this already. Cut it, or tell something new.")
SAME_NUMBERS = Habit(None, "The letter has these numbers already. Once is enough.")
ANOTHER_GAP = Habit(None, "Once is enough for what you haven't done. Cut this one.")
NOT_ASKED = Habit(None, "There's no need to say what you haven't done here. Cut that part.")
LEADS_NOWHERE = Habit(None, "They know what they do. Say what it has to do with you, or cut it.")
MANY_GAPS = Habit(None, "That's a long list of what you haven't done. Name what matters most.")


def says_the_name(company: str) -> Habit:
    return Habit(_quoted(company), "You're writing to them, so say \u201cyou\u201d.")


def says_ours(word: str, instead: str) -> Habit:
    say = f"That's how the ad says it. You're writing to them, so it's \u201c{instead}\u201d."
    return Habit(_quoted(word), say)


def copied_from(sentence: str, ad: Iterable[str], own: Iterable[str] = ()) -> str | None:
    """The longest run of words that's also in the ad, when it's too long to be chance. "Finding
    out why it's slow" is the ad's "find out why it's slow". The names of tools don't count:
    everyone writes those the same way."""
    names = [(match.start, match.end) for match in find_skills(sentence)]
    words = [
        (match[0], not any(start <= match.start() < end for start, end in names))
        for match in _WORD.finditer(sentence)
    ]
    stems = [in_stems(word) for word, _ in words]
    lines = [f" {in_stems(line)} " for line in ad]
    best: tuple[int, int] | None = None
    for start in range(len(words) - COPIED + 1):
        end = start + COPIED
        if best and end <= best[1]:
            continue
        while end <= len(words) and _in_any(stems[start:end], lines):
            own_words = sum(counts for _, counts in words[start:end])
            if own_words >= COPIED - 1 and (best is None or end - start > best[1] - best[0]):
                best = (start, end)
            end += 1
    if best is None:
        return None
    start, end = best
    theirs = [f" {in_stems(line)} " for line in own]
    if any(_in_any(stems[at : at + THEIR_OWN], theirs) for at in range(start, end - THEIR_OWN + 1)):
        return None
    return " ".join(word for word, _ in words[start:end])


def _in_any(words: list[str], lines: list[str]) -> bool:
    wanted = f" {' '.join(words)} "
    return any(wanted in line for line in lines)


def _is_name(sentence: str, match: re.Match[str]) -> bool:
    """Canonical's Landscape is a product, and so is Vital."""
    return match[0][:1].isupper() and match.start() > 0 and sentence[match.start() - 2] not in ".!?"


def _quoted(text: str) -> str:
    return f"\u201c{text}\u201d"
