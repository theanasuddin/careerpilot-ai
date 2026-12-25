"""Where someone works, and for how much and how long, from the sentences of an ad.

Ads are full of words like these that are about something else: the "remote control" of a machine,
"benefits for full-time employees". So a word only counts together with the ones around it.
"""

import re

from landswell.sources.base import EmploymentType, WorkMode
from landswell.sources.text import employment_type_from

_REMOTE = re.compile(
    r"\b(?:fully|completely|entirely|100 ?%) remote(?:ly)?\b|\bremote(?:ly)?[- ]first\b|"
    r"\bremote[- ](?:role|position|job)\b|\bwork (?:fully )?remotely\b|"
    r"\b(?:täysin|kokonaan|100 ?%:?\w*) etä\w*|\betätehtävä\b|\bhelt på distans\b",
    re.IGNORECASE,
)
_HYBRID = re.compile(
    r"\bhybrid[- ](?:work(?:ing|place)?|role|position|set-?up|office|model|schedule|arrangements?|"
    r"environment|capacity|basis|(?:and|or) (?:fully )?remote)\b|"
    r"\b(?:work\w*|is|are) (?:in a |on a )?hybrid\b|"
    # Whoever says how much of it is possible has an office as well.
    r"\bhybridi(?:työ|malli)\w*|\betä(?:työ(?!kalu)|päiv|mahdollisuu)\w*|\bhybridarbet\w*|"
    r"\b(?:jobba|arbeta) (?:hemifrån|på distans)\b|\bdistansarbete\b|\bhjemmekontor\b|"
    r"\bhomeoffice\b|\bmobiles arbeiten\b",
    re.IGNORECASE,
)
_NUMBER = (
    r"(?:[1-4]|one|two|three|four|yh(?:den|tenä)|kah(?:den|tena)|kolmena?|neljänä?|"
    r"en|två|to|tre|fyra|einen?|zwei|drei|vier)"
)
# "At the office three days a week", "etätyö sopii kahtena päivänä viikossa"
_SOME_DAYS = re.compile(
    rf"\b{_NUMBER}(?: ?(?:[-\u2013/]|to|or|tai|eller|bis) ?{_NUMBER})? ?"
    r"(?:days?|päivä(?:n|nä|ä)?|pv|dagar?|tage?)\b[^.!?\n]{0,20}\b"
    r"(?:week|weekly|viiko\w+|vko|vk|veckan?|uge\w*|uke\w*|woche)\b",
    re.IGNORECASE,
)
_AT_THE_OFFICE_OR_NOT = re.compile(
    r"\b(?:office|on-?site|in[- ]person|home|remote(?:ly)?|hybrid\w*|toimisto\w*|etä\w*|lähi\w*|"
    r"paikan päällä|kontor\w*|hemifrån|distans\w*|hjemme\w*|büro|vor ort|homeoffice)\b",
    re.IGNORECASE,
)

_KIND_OF_WORK = (
    r"(?:full[- ]time|part[- ]time|permanent|fixed[- ]term|temporary|vakitui\w+|vakinai\w+|"
    r"kokoaikai\w+|kokopäiväi\w+|osa-aikai\w+|määräaikai\w+|toistaiseksi)"
)
_THE_WORK = (
    r"(?:position|role|job|contract|basis|employment|opportunity|assignment|"
    r"työ|työsuh\w+|tehtävä|paikka|pesti|sopimus)"
)
_MORE = r"(?:[ ,/&]{1,3}[\w-]{1,20}){0,3}"
# "This is a permanent, full-time position", "Työ on vakituinen ja kokoaikainen", "We're looking
# for a full-time developer"
_THE_KIND = re.compile(
    rf"\b{_KIND_OF_WORK}\b{_MORE}[ ,/&]{{1,3}}{_THE_WORK}\b|"
    rf"\b{_THE_WORK} (?:is|will be|on) (?:an? )?{_KIND_OF_WORK}\b{_MORE}|"
    rf"\blooking for (?:an? |our (?:next |new )?)?(?:[\w-]{{1,20}},? )?{_KIND_OF_WORK}\b{_MORE}|"
    # These say it by themselves.
    r"\b(?:tillsvidare(?:anställning|tjänst)|tillsvidare|heltid(?:stjänst)?|deltid(?:stjänst)?|"
    r"visstids?(?:anställning)?|vikariat|fuldtid(?:sstilling)?|heltidsstilling|vollzeit|teilzeit|"
    r"festanstellung)\b",
    re.IGNORECASE,
)


def work_mode_in(text: str) -> WorkMode | None:
    """What an ad says first about it. Some days at the office and some at home are hybrid."""
    found: list[tuple[int, WorkMode]] = []
    if (some_days := _some_days_at_the_office(text)) is not None:
        found.append((some_days, "hybrid"))
    if hybrid := _HYBRID.search(text):
        found.append((hybrid.start(), "hybrid"))
    if remote := _REMOTE.search(text):
        found.append((remote.start(), "remote"))
    return min(found)[1] if found else None


def _some_days_at_the_office(text: str) -> int | None:
    for days in _SOME_DAYS.finditer(text):
        begins = max(text.rfind(end, 0, days.start()) for end in ".!?\n") + 1
        around = text[max(begins, days.start() - 100) : days.end() + 60].split("\n")[0]
        # "We work four days a week, fully remote"
        if _AT_THE_OFFICE_OR_NOT.search(around) and not _REMOTE.search(around):
            return days.start()
    return None


def employment_type_in(text: str) -> EmploymentType | None:
    if not (found := _THE_KIND.search(text)):
        return None
    # Only these words: a "full-time contract manager" may have a permanent job.
    said = re.findall(_KIND_OF_WORK, found.group(), re.IGNORECASE) or [found.group()]
    kinds = {employment_type_from(kind) for kind in said}
    if kinds >= {"part_time", "full_time"}:
        return None  # "Part-time and full-time assistants"
    return next((kind for kind in ("contract", "part_time", "full_time") if kind in kinds), None)
