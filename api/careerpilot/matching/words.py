"""The score in plain sentences: what each part rests on, and what holds the total down."""

from collections.abc import Sequence
from typing import Literal

from careerpilot.matching.evidence import level_name, years_label
from careerpilot.matching.person import Person
from careerpilot.matching.score import (
    POSSIBLE,
    SPEAKS_IT,
    STRONG,
    Ad,
    Fit,
    Limit,
    Part,
    SkillAsk,
    nearby_city,
)
from careerpilot.reading.language_names import LANGUAGE_NAMES
from careerpilot.reading.roles import ROLES
from careerpilot.reading.skills import catalog
from careerpilot.sources.locations import country_name

Strength = Literal["strong", "possible", "weak"]

_LANGUAGES: dict[str, str] = {**LANGUAGE_NAMES, "other": "another language"}
_LEVELS = (
    (0.0, "An internship"),
    (1.0, "A junior job"),
    (2.0, "A mid-level job"),
    (3.0, "A senior job"),
    (4.0, "A lead job"),
    (4.5, "A job managing engineers"),
    (5.0, "A job at staff level or above"),
)
_DEGREES = {
    "any": "a degree",
    "bachelor": "a bachelor's degree",
    "master": "a master's degree",
    "doctor": "a doctorate",
}
_MODES = {"onsite": "on-site", "hybrid": "hybrid", "remote": "remote"}
_TYPES = {
    "full_time": "full-time",
    "part_time": "part-time",
    "contract": "a contract",
    "internship": "an internship",
    "thesis": "a thesis job",
}


def strength(score: int) -> Strength:
    return "strong" if score >= STRONG else "possible" if score >= POSSIBLE else "weak"


def explain_part(part: Part, fit: Fit, ad: Ad, person: Person) -> str:
    return {
        "skills": _skills,
        "experience": _experience,
        "role": _role,
        "languages": _languages,
        "place": _place,
        "education": _education,
    }[part](fit, ad, person)


def explain_limit(limit: Limit, fit: Fit) -> str:
    """Why a score can't be higher than it is."""
    if limit.name == "language":
        verb = "needs" if limit.certain else "probably needs"
        why = f"The job {verb} {_missing_language(fit)}"
    elif limit.name == "level":
        if _asks_for_more(fit):
            why = "The job is far above your level" if limit.certain else "The job is a big step up"
        else:
            why = "The job is far below your level"
    elif limit.name == "role":
        why = (
            "This is another line of work than the one you look for"
            if limit.certain
            else "This may not be the kind of work you look for"
        )
    else:
        few = "few" if limit.certain else "less than half"
        why = f"Your profile shows {few} of the skills it must have"
    return f"{why}, so the score stays at {limit.cap} or below."


def limit_label(limit: Limit, fit: Fit) -> str:
    """The same in a few words, for a job in a list."""
    if limit.name == "language":
        if limit.certain:
            return "Blocked by language"
        return f"Probably needs {_missing_language(fit)}"
    if limit.name == "level":
        if _asks_for_more(fit):
            return "Far above your level" if limit.certain else "A big step up"
        return "Far below your level"
    if limit.name == "role":
        return "Another line of work" if limit.certain else "May be another line of work"
    return "You have few of its skills" if limit.certain else "You have under half of its skills"


def _missing_language(fit: Fit) -> str:
    asks = [ask for ask in fit.languages.asks if ask.need != "plus"]
    return _any_language(min(asks, key=lambda ask: ask.value).codes)


def _asks_for_more(fit: Fit) -> bool:
    found = fit.experience
    return (found.level_asked or 0) >= found.level or (found.years_asked or 0) > found.years


def _skills(fit: Fit, ad: Ad, person: Person) -> str:
    must = [ask for ask in fit.skills.asks if ask.must]
    more = [ask for ask in fit.skills.asks if not ask.must]
    asks = must or more
    if not asks:
        return "The ad names no skills we know."
    verb = "asks for" if must else "mentions"
    have, close = _count(asks)
    if len(asks) == 1:
        name = catalog().skills[asks[0].skills[0]].name
        said = "you have it" if have else "you know something close" if close else "you don't"
        text = (
            f"It {verb} {name}, and {said}"
            if have or close
            else f"It {verb} {name}. You don't have it"
        )
    elif have == len(asks):
        text = f"You have {'both' if have == 2 else f'all {have}'} skills it {verb}"
    else:
        none = "neither" if len(asks) == 2 else "none"
        text = f"You have {have or none} of the {len(asks)} skills it {verb}"
        if close:
            text += f", and something close to {close} more"
    if must and len(more) > 1 and have == len(must):
        text += f", and {_count(more)[0]} of the {len(more)} it mentions"
    return f"{text}."


def _count(asks: Sequence[SkillAsk]) -> tuple[int, int]:
    """How many of these someone has, and for how many they have something close."""
    have = sum(ask.credit >= 1 for ask in asks)
    return have, sum(0 < ask.credit < 1 for ask in asks)


def _experience(fit: Fit, ad: Ad, person: Person) -> str:
    found = fit.experience
    said: list[str] = []
    if found.years_asked is not None:
        asked = "a year" if found.years_asked == 1 else f"{found.years_asked} years"
        said.append(f"It asks for {asked}, and you have {years_label(found.years)}.")
    if found.level_asked is not None:
        kind = max((step for step in _LEVELS if step[0] <= found.level_asked), key=lambda s: s[0])
        gap = found.level_asked - found.level
        if gap > 1.2:
            where = "well above your level"
        elif gap > 0.5:
            where = "one step up from your level"
        elif gap < -1:
            where = "below your level"
        else:
            where = "about your level"
        said.append(f"{kind[1]}, {where}.")
    return " ".join(said) or "The ad doesn't say how much experience it needs."


def _role(fit: Fit, ad: Ad, person: Person) -> str:
    found = fit.role
    said: list[str] = []
    if not person.wanted:
        said.append("Add the job titles you want in Settings, and this part gets sharper.")
    elif found.closeness is None:
        said.append("The title doesn't name a kind of work we know.")
    else:
        if found.closeness >= 0.95:
            fits = "is what you look for"
        elif found.closeness >= 0.5:
            fits = "is close to what you look for"
        elif found.closeness >= 0.25:
            fits = "has a little in common with what you look for"
        else:
            fits = "isn't what you look for"
        kinds = [_kind(role) for role in ad.roles[:2] if role in ROLES]
        kind = f"part {kinds[0]}, part {kinds[1]}" if len(kinds) > 1 else kinds[0]
        said.append(f"It's {kind} work, which {fits}.")
    if found.meaning is not None:
        if found.meaning >= 0.7:
            said.append("The text of the ad is close to your profile.")
        elif found.meaning <= 0.2:
            said.append("The text of the ad has little in common with your profile.")
    return " ".join(said)


def _kind(role: str) -> str:
    """The name of a kind of work, for the middle of a sentence."""
    name = ROLES[role]
    return name if name.startswith(("AI ", "IT ")) else name[0].lower() + name[1:]


def _languages(fit: Fit, ad: Ad, person: Person) -> str:
    asks = fit.languages.asks
    if not asks:
        return "The ad names no language."
    firm = [ask for ask in asks if ask.need != "plus"]
    ask = min(firm or asks, key=lambda ask: ask.value)
    name = _any_language(ask.codes)
    yours = f"your level is {level_name(ask.level)}" if ask.level else "it isn't on your profile"
    joined = "and" if ask.value >= SPEAKS_IT else "but"
    if ask.need == "required":
        return f"It needs {name}, {joined} {yours}."
    if ask.need == "plus":
        return f"{name[0].upper() + name[1:]} is a plus, {joined} {yours}."
    return f"The ad is in {name}, so the job probably needs it. {yours[0].upper() + yours[1:]}."


def _place(fit: Fit, ad: Ad, person: Person) -> str:
    found = fit.place
    cities, countries = list(ad.cities), [country_name(code) for code in ad.countries]
    wanted = person.places
    if found.reason == "city":
        yours = [city for city in cities if city in wanted.cities]
        verb = "are" if len(yours) > 1 else "is"
        said = f"{_join(yours, 'and')} {verb} on your list of places."
    elif found.reason == "nearby":
        near = nearby_city(wanted.cities, cities)
        said = f"{near[0]} is close to {near[1]}." if near else "It's close to one of your places."
    elif found.reason == "country":
        said = f"It's in {_join((cities or countries)[:2], 'and')}, which fits your places."
        if not cities and not countries:
            said = "It's open to people across Europe."
    elif found.reason == "home":
        said = "It's in the country you live in."
    elif found.reason == "remote":
        said = "It's remote, and you can do it from where you are."
    elif found.reason == "elsewhere":
        said = "It's outside the places you picked."
    elif found.reason == "anywhere":
        said = "You haven't picked any places, so this counts a little for every job."
    else:
        said = "The ad doesn't say where the job is."
    if not found.mode_fits and ad.work_mode:
        said += f" It's {_MODES[ad.work_mode]}, which you didn't pick."
    if not found.type_fits and ad.employment_type:
        said += f" It's {_TYPES[ad.employment_type]}, which you didn't pick."
    return said


def _education(fit: Fit, ad: Ad, person: Person) -> str:
    asked = fit.education.asked
    if asked is None:
        return "It doesn't ask for a degree."
    wanted = _DEGREES[asked["level"]]
    have = (
        f"you have {_DEGREES[person.degree]}" if person.degree else "there's none on your profile"
    )
    if fit.education.value == 1:
        return f"It asks for {wanted}, and {have}."
    if not asked["required"]:
        return f"{wanted[0].upper() + wanted[1:]} is a plus, but {have}."
    said = f"It asks for {wanted}, but {have}."
    return f"{said} Experience can make up for it." if asked["or_experience"] else said


def _any_language(codes: Sequence[str]) -> str:
    return _join([_LANGUAGES.get(code, code) for code in codes], "or")


def _join(names: Sequence[str], word: str) -> str:
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} {word} {names[-1]}"


__all__ = ["explain_limit", "explain_part", "limit_label", "strength"]
