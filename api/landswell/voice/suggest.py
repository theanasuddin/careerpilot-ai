"""Which tone suits an ad, and why.

A letter reads best next to the ad when the two sound alike: nobody at a university minds "I have",
and a games studio that jokes in its ad doesn't want to be addressed like a court. The rules look at
the employer, the title and how the ad is written. Whatever they can't tell gets the plain tone.
"""

import re
from collections import Counter
from dataclasses import dataclass

from landswell.letters.text import words_in
from landswell.voice.tones import ToneName


@dataclass(frozen=True)
class Suggestion:
    tone: ToneName
    # For the person: "The ad is formal itself: it speaks of “the applicant”."
    why: str


# With fewer words than this, an ad doesn't say how it wants to sound.
ENOUGH_WORDS = 80

_PUBLIC = (
    (r"universit\w+|yliopisto\w*|ammattikorkeakoulu\w*|h[o\u00f6]gskola\w*|college|academy|school",
     "A school or a university reads it, and they write formally."),
    (r"city of|town of|municipality|kaupunki|kunta|stad|hyvinvointialue\w*|"
     r"wellbeing services county|ministry|ministeri\u00f6|agency|authority|virasto|council|"
     r"parliament|commission|embassy|central bank|suomen pankki|bank of finland|court|police|"
     r"poliisi|customs|tulli|kela|institute|laitos|federation|union of",
     "A public employer reads it, and they write formally."),
)  # fmt: skip
_PUBLIC_EMPLOYER = tuple(
    (re.compile(rf"\b(?:{names})\b", re.IGNORECASE), why) for names, why in _PUBLIC
)
_FORMAL_WORDS = re.compile(
    r"\b(?:the (?:successful |selected |chosen |ideal )?(?:candidate|applicant|appointee|employee)|"
    r"applicants|shall|must be submitted|employment relationship|collective agreement|"
    r"qualification requirements|probationary period|trial period|public office|civil servant|"
    r"hereby|pursuant to)\b",
    re.IGNORECASE,
)
_CONTRACTED = re.compile(
    r"\b(?:\w+n['\u2019]t|I['\u2019]m|(?:we|you|they|it|that|there|what|who|let)['\u2019]"
    r"(?:ve|re|ll|d|s))\b",
    re.IGNORECASE,
)
_EMOJI = re.compile("[\U0001f300-\U0001faff\u2600-\u27bf]")
_LEADS = re.compile(
    r"\b(?:lead|leader|head of|director|principal|chief|vp|vice president|c[a-z]o|staff|"
    r"engineering manager|team manager|senior manager)\b",
    re.IGNORECASE,
)
_SELLS = re.compile(
    r"\b(?:sales|account (?:executive|manager)|business development|partnerships?)\b",
    re.IGNORECASE,
)
_HELPS = re.compile(
    r"\b(?:customer (?:support|success|service)|support (?:associate|specialist|agent)|nurse|"
    r"teacher|coach|recruiter|talent|people (?:partner|operations)|human resources|hr|community)\b",
    re.IGNORECASE,
)
_PEOPLE = re.compile(
    r"\b(?:patients?|children|pupils|students|families|elderly|nurses|teachers|residents|"
    r"clients' lives|empathy|empathetic)\b",
    re.IGNORECASE,
)


def suggested(title: str, company: str, text: str, language: str | None = "en") -> Suggestion:
    for names, why in _PUBLIC_EMPLOYER:
        if names.search(company):
            return Suggestion("formal", why)
    words = words_in(text)
    if language == "en" and words >= ENOUGH_WORDS:
        a_thousand = 1000 / words
        short = len(_CONTRACTED.findall(text)) * a_thousand
        formal = [match[0].lower() for match in _FORMAL_WORDS.finditer(text)]
        if len(formal) >= 2 and len(formal) * a_thousand >= 2.5 and short < 1.5:
            said = Counter(formal).most_common(1)[0][0]
            return Suggestion("formal", f"The ad is formal itself: it says \u201c{said}\u201d.")
        exclaims, emoji = text.count("!"), len(_EMOJI.findall(text))
        if short >= 6 and exclaims >= 3 and exclaims * a_thousand >= 5:
            return Suggestion(
                "lively", f"The ad is lively itself, with {exclaims} exclamation marks."
            )
        if short >= 6 and emoji >= 4:
            return Suggestion("lively", "The ad is lively itself, emojis included.")
    if _SELLS.search(title):
        return Suggestion("confident", "It's a job in sales, where results come first.")
    if _LEADS.search(title):
        return Suggestion("confident", "It's a senior role, where results come first.")
    if _HELPS.search(title):
        return Suggestion("warm", "It's a job with people all day.")
    if language == "en" and words >= ENOUGH_WORDS:
        people = Counter(match[0].lower() for match in _PEOPLE.finditer(text))
        if people.total() >= 4 and people.total() * 1000 / words >= 6:
            named = " and ".join(word for word, _ in people.most_common(2))
            return Suggestion("warm", f"The ad is about people: it keeps coming back to {named}.")
    return Suggestion("plain", "It suits most ads, and nothing in this one asks for another.")
