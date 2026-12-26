"""What a form asks, and what only the person can say about it.

A model would have to make up a salary or a day to start, so those questions never go to one.
The person types the answer, and gets it back when another form asks the same. A quarrel or a
plan for the years to come isn't on a CV either, so a model hears about it first, unless they've
told such a story on their profile.
"""

import re
from collections.abc import Collection, Mapping
from typing import Literal

from landswell.letters.text import words_in
from landswell.llm.grounding import stems_of
from landswell.profile.shapes import StoryTopic

Topic = Literal["salary", "start", "permit", "place", "source", "personal"]

WHY_ONLY_YOU: dict[Topic, str] = {
    "salary": "Only you know what you'd like to earn.",
    "start": "Only you know when you could start.",
    "permit": "Only you can say this, and it has to match your papers.",
    "place": "Only you know what works for you.",
    "source": "Only you know how you found them.",
    "personal": "This one is about you, so it's yours to answer.",
}

_PAY = r"(?:salar(?:y|ies)|compensation|remuneration|wages?|pay|(?:hourly|daily|day|monthly) rate)"
_WISHED = (
    r"(?:expect\w*|desir\w+|request\w*|wish\w*|requirements?|hop(?:e|es|ing)|target|ideal|current|"
    r"demands?|claims?|indication|range|level|in mind)"
)
_A_FEW_BETWEEN = r"\W+(?:[\w\u20ac$]+\W+){0,4}?"
_OFFICE = r"(?:office|on-?site|in[- ]person|hybrid|days? (?:a|per) week|commut\w+)"
_THEM = r"(?:us|this|our|the (?:ad|company|job|position|role))"
# Finnish forms ask these a lot, and Swedish and German ones now and then.
_TOPICS: dict[Topic, tuple[str, ...]] = {
    "salary": (
        rf"{_WISHED}{_A_FEW_BETWEEN}{_PAY}\b",
        rf"\b{_PAY}{_A_FEW_BETWEEN}{_WISHED}",
        r"\b(?:like|want|expect|hope) to (?:earn|be paid)\b",
        r"\bpalkka(?:toi|pyyn|vaati)\w+|\bl\u00f6neanspr\w+|\bgehaltsv\w+",
    ),
    "start": (
        r"\bnotice period|\bstart(?:ing)? date\b|\bearliest\b[^.?]{0,30}\bstart",
        r"\b(?:when|how soon) (?:can|could|would|are|will) you\b[^.?]{0,40}"
        r"\b(?:start|begin|join|available)",
        r"\bavailab(?:le|ility) (?:to|for) (?:start|begin|join|work)|\byour availability\b",
        r"\birtisanomisai\w+|\bmilloin voi\w+ aloittaa|\baloitus(?:p\u00e4iv|ajan)\w+",
    ),
    "permit": (
        r"\bwork (?:permit|visa|authori[sz]ation)|\bright to work\b|\bresidence permit",
        r"\b(?:authori[sz]ed|eligible|allowed|entitled|permitted) to (?:live and )?work\b",
        r"\b(?:need|require|have|hold)\b[^.?]{0,40}\bvisa\b",
        r"\bvisa (?:status|sponsorship|support)|\bsponsorship\b",
        r"\b(?:eu|eea)(?:/eea)? citizen|\bcitizenships?\b|\bnationality\b",
        r"\bty\u00f6lup\w+|\boleskelulup\w+|\bty\u00f6skentelyoikeu\w+",
    ),
    "place": (
        r"\brelocat\w+|\bhours (?:a|per) week can you\b",
        r"\b(?:willing|able|open|happy|ready|possible(?: for you)?) to "
        r"(?:move|travel|commute|work (?:from|at|in|on))",
        rf"\b(?:(?:can|could) you|comfortable)\b[^.?]{{0,40}}\b{_OFFICE}",
        rf"\b{_OFFICE}\b[^?]{{0,60}}\b(?:work for you|suit you|ok(?:ay)?|fine)\b",
    ),
    "source": (
        r"\b(?:how|where) did you (?:first )?(?:hear (?:about|of)|find out about)\b",
        r"\b(?:how|where) did you (?:first )?(?:find|see|learn (?:about|of)|come across)\b"
        rf"[^.?]{{0,10}}\b{_THEM}\b",
        r"\bwere you referred\b|\bwho (?:referred|recommended)\b|\breferred by\b",
        r"\bmist\u00e4 (?:kuulit|l\u00f6ysit|sait tie)",
    ),
    "personal": (
        r"\bpronouns\b|^gender\b|\byour gender|\bgender identity|\bethnicity\b",
        r"^disabilit\w+|\b(?:have|your) (?:a |any )?(?:\w+ )?disabilit\w+",
        r"\bdate of birth|\bhow old are you|\byour age\b",
        r"\bdriv(?:er'?s|ing) licen[cs]e|\bnon-?compete|\bbackground check",
        r"\byour references\b|\b(?:provide|list|give)\b[^.?]{0,20}\breferences\b",
        r"\bother (?:job )?(?:offers|(?:recruitment |interview |hiring )?processes)\b",
    ),
}
_ONLY_THEY_KNOW: dict[Topic, re.Pattern[str]] = {
    topic: re.compile("|".join(patterns), re.IGNORECASE) for topic, patterns in _TOPICS.items()
}
# "Salary (EUR/month)" is a field in a form, however little it says.
_ONLY_PAY = re.compile(rf"\b(?:{_PAY}|palkka)\b", re.IGNORECASE)
A_FEW_WORDS = 4
# Two questions that share this much ask for the same thing.
ALIKE = 0.6


# What to ask someone before a model may answer. Nobody's CV has these.
_STORIES: Mapping[StoryTopic, tuple[str, tuple[str, ...]]] = {
    "conflict": (
        "What was it about, what did you do, and how did it end?",
        (
            r"\bdisagree\w*|(?<!merge )(?<!version )\bconflicts?\b(?! of interest)",
            r"\bdifficult (?:colleague|co-?worker|team ?mate|client|customer|person|people|"
            r"conversation|stakeholder)s?\b",
        ),
    ),
    "mistake": (
        "What went wrong, and what did you do then?",
        (
            r"\byour (?:\w+ ){0,2}(?:mistakes?|failures?)\b",
            r"\b(?:mistakes?|failures?) (?:that )?you\b",
            r"\b(?:time|situation|moment|occasion|project|something)\b[^.?]{0,60}"
            r"\b(?:fail(?:ed|ure)|mistakes?|wrong|regret\w*)\b",
            r"\byou (?:have )?(?:ever )?(?:failed|regret\w*)\b",
        ),
    ),
    "hard": (
        "What do you still find hard, and what do you do about it?",
        (
            r"\byour\b[^.?]{0,40}\b(?:weakness|shortcoming)",
            r"\byour\b[^.?]{0,40}\b(?:weak(?:er)? (?:side|point|spot|area)|development area|"
            r"areas? (?:for|of) (?:improvement|development))s?\b",
        ),
    ),
    "next": (
        "What would you like to be doing in a few years?",
        (
            r"\bsee yourself\b|\bcareer (?:goal|plan|aspiration|ambition|objective)s?\b",
            r"\blong[- ]term (?:goal|plan|ambition)s?\b",
        ),
    ),
    "feedback": (
        "What have people you worked with said about you?",
        (
            r"\b(?:colleagues?|co-?workers?|manager|supervisor|boss|team|friends?)\b[^.?]{0,30}"
            r"\b(?:say about|describe|think of|tell (?:us|me) about) you\b",
            r"\bfeedback (?:that )?you(?:'ve| have)?\b",
        ),
    ),
    "leaving": (
        "Why do you want a new job?",
        (
            r"\bwhy (?:are|did|do|would|have) you (?:(?:want|wish|decided?) to )?"
            r"(?:leav\w+|left|quit\w*|chang\w+ (?:jobs?|roles?|careers?))\b",
            r"\breasons? (?:for|behind) (?:leaving|changing)\b",
            r"\blooking for (?:a )?(?:new|another|change|different)\b",
        ),
    ),
    "free_time": (
        "What do you like to do when you don't work?",
        (r"\bhobb(?:y|ies)\b|\b(?:free|spare) time\b|\boutside (?:of )?work\b|\bfun facts?\b",),
    ),
}
_NEEDS_A_STORY: Mapping[StoryTopic, re.Pattern[str]] = {
    topic: re.compile("|".join(patterns), re.IGNORECASE)
    for topic, (_, patterns) in _STORIES.items()
}
# What a profile can answer too, and the stories that say more than it does.
_SAYS_MORE: tuple[tuple[tuple[StoryTopic, ...], tuple[str, ...]], ...] = (
    (("proud",), (r"\bproud\w*|\bachievements?\b|\baccomplish\w*|\bsuccess\w*",)),
    (
        ("asked_for", "feedback", "proud"),
        (
            r"\bstrengths?\b|\bgood at\b|\bbest at\b|\bsuper ?powers?\b|\bstand out\b",
            r"\bwhy (?:should|would) we\b|\b(?:friends?|colleagues?|manager) (?:would )?say\b",
        ),
    ),
    (
        ("path", "enjoys", "next"),
        (
            r"\b(?:about|introduce|describe) yourself\b|\bwho (?:are you|you are)\b",
            r"\bhow did you (?:get|end up|become|come|start)\b|\byour (?:story|journey|path)\b",
            r"\bwhy did you (?:become|choose|study|start)\b",
        ),
    ),
    (
        ("enjoys", "next", "path"),
        (
            r"\bmotivat\w+|\bpassion\w*|\bexcit\w+|\binterests? you\b|\binterested in\b",
            r"\b(?:drives|attract(?:s|ed)|appeal(?:s|ed)|dr(?:aws|ew)) (?:to )?you\b",
            r"\b(?:do|did|would) you (?:most )?(?:like|enjoy|love|want)\b",
            r"\bwhy\b[^.?]{0,40}\b(?:us|join\w*|apply\w*|applied|you want)\b",
        ),
    ),
    (("next", "enjoys"), (r"\blooking for\b|\bnext (?:job|role|step|position)\b",)),
)
_IS_ABOUT = tuple(
    (re.compile("|".join(patterns), re.IGNORECASE), topics) for topics, patterns in _SAYS_MORE
)


def story_asked_for(question: str) -> StoryTopic | None:
    """What a question wants to hear that takes the person, such as a mistake they made."""
    question = question.replace("\u2019", "'")
    for topic, pattern in _NEEDS_A_STORY.items():
        if pattern.search(question):
            return topic
    return None


def to_tell_first(question: str, told: Collection[StoryTopic] = ()) -> str | None:
    """What the person has to say before a model can answer, if this is such a question. Not
    when they've `told` about such a thing before."""
    topic = story_asked_for(question)
    return None if topic is None or topic in told else _STORIES[topic][0]


def stories_for(question: str) -> tuple[StoryTopic, ...]:
    """What someone may have told about that has to do with a question, the closest first."""
    if topic := story_asked_for(question):
        return (topic,)
    question = question.replace("\u2019", "'")
    found: dict[StoryTopic, None] = {}
    for pattern, topics in _IS_ABOUT:
        if pattern.search(question):
            found |= dict.fromkeys(topics)
    return tuple(found)


def only_they_know(question: str) -> Topic | None:
    """What a question is about when nothing but the person's own word can answer it."""
    question = question.replace("\u2019", "'")
    for topic, pattern in _ONLY_THEY_KNOW.items():
        if pattern.search(question):
            return topic
    if words_in(question) <= A_FEW_WORDS and _ONLY_PAY.search(question):
        return "salary"
    return None


def alike(question: str, other: str) -> float:
    """How far two questions ask for the same, from 0 to 1."""
    topic = only_they_know(question)
    if topic != only_they_know(other):
        return 0.0
    ours, theirs = (stems_of(each).keys() for each in (question, other))
    shared = len(ours & theirs) / max(len(ours | theirs), 1)
    # "Salary request" and "What would you like to earn?" have no word in common.
    return max(shared, ALIKE) if topic else shared
