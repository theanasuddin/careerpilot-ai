"""What a form asks, and what only the person can say about it.

A model would have to make up a salary or a day to start, so those questions never go to one.
The person types the answer, and gets it back when another form asks the same.
"""

import re
from typing import Literal

from careerpilot.letters.text import words_in
from careerpilot.llm.grounding import stems_of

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
