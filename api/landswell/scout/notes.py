"""What stands next to a job that the daily round picked: what the work is, what someone has done
that comes closest, and what they lack for it.

A model writes the first two. The third is arithmetic, so it's ours. Models say "you lack
explicit Kafka experience", or name something that's on the profile. When all a model has to say
about the person is a list of skills, ours is shorter and keeps to what the ad asks for.
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import replace

from landswell.agent.answer import JobNote
from landswell.agent.desk import Desk
from landswell.cv.rules import listing, missing_skills
from landswell.jobs.search import JobRow
from landswell.letters.text import sentences_of
from landswell.matching.evidence import years_label
from landswell.matching.score import Fit
from landswell.matching.words import explain_limit
from landswell.reading.skills import LINES_OF_WORK, catalog, in_a_sentence, is_plural
from landswell.sources.text import fold

MOST_SKILLS = 3
# The scorer forgives a missing quarter too.
FORGIVEN = 0.25

_ABOUT_YOU = re.compile(r"\byour?\b", re.IGNORECASE)
# "You lack explicit Kafka experience", "Kubernetes isn't on your profile".
_LACKS = re.compile(
    r"\b(?:lack(?:s|ing)?|missing|short of|without|not|no|nor|never|gaps?)\b|n't\b", re.IGNORECASE
)
# "They ask for five years, and you have three."
_YEARS_ASKED = re.compile(
    r"^(?=.*\byears?\b).*\b(?:ask|asks|need|needs|want|wants|requires?|threshold|minimum)\b",
    re.IGNORECASE,
)
# "You have TypeScript experience, PostgreSQL expertise and LLM evaluation work."
_OWNS = re.compile(
    r"^You(?:'ve| have| bring| offer| hold)?\b.*"
    r"\b(?:experience|expertise|skills?|knowledge|background|proficiency|familiarity)\b",
    re.IGNORECASE,
)


def finish(note: JobNote, row: JobRow, desk: Desk, new: Collection[int]) -> JobNote:
    """The note with our own words where they're better than the model's."""
    fit = desk.viewer.fit(row)
    if fit is None:
        return replace(note, new=row.job.id in new)
    kept = _kept(note, desk)
    said = [*kept]
    if not any(map(_ABOUT_YOU.search, kept)):
        said.append(what_you_have(fit, desk))
    text = " ".join(filter(None, [*said, what_you_lack(row, fit, desk)]))
    return replace(note, text=text or note.text, by_model=bool(kept), new=row.job.id in new)


def has_a_reason(note: JobNote, row: JobRow, desk: Desk) -> bool:
    """Whether anything can be said for a job that's about the person. If all we know is what the
    work is and what they lack for it, it isn't worth their time today."""
    fit = desk.viewer.fit(row)
    if fit is None or any(map(_ABOUT_YOU.search, _kept(note, desk))):
        return True
    return bool(what_you_have(fit, desk))


def _kept(note: JobNote, desk: Desk) -> list[str]:
    written = sentences_of(note.text) if note.by_model else ()
    return [sentence for sentence in written if not _is_ours_to_say(sentence, desk)]


def _is_ours_to_say(sentence: str, desk: Desk) -> bool:
    if not _ABOUT_YOU.search(sentence):
        return False
    if _LACKS.search(sentence) or _YEARS_ASKED.search(sentence):
        return True
    return bool(_OWNS.search(sentence)) and not _names_their_work(sentence, desk)


def _names_their_work(sentence: str, desk: Desk) -> bool:
    """Whether it says where they did it, such as "two years of Java experience at Example Oy"."""
    said = f" {fold(sentence)} "
    names = (name for item in desk.parts.items for name in (item.title, item.organization))
    return any(f" {fold(name)} " in said for name in names if name)


def what_you_have(fit: Fit, desk: Desk) -> str:
    """ "You have Python, SQL and Docker, which they ask for." """
    asks = [ask for ask in fit.skills.asks if ask.must]
    met = [ask for ask in asks if ask.credit >= 1]
    known = catalog().skills
    # One skill can meet two of them: AWS, where they ask for EC2 and S3.
    mine = dict.fromkeys(
        next((slug for slug in ask.skills if slug in desk.viewer.skills), ask.met_by[0])
        for ask in met
    )
    names = [
        in_a_sentence(known[slug].name)
        for slug in mine
        if slug in known and slug not in LINES_OF_WORK
    ]
    if not names:
        return ""
    shown = listing(names[:MOST_SKILLS])
    if len(names) > MOST_SKILLS:
        many = f"all {len(asks)}" if len(met) == len(asks) else f"{len(met)} of the {len(asks)}"
        return f"You have {many} skills they ask for, such as {shown}."
    return f"You have {shown}, which they ask for."


def what_you_lack(row: JobRow, fit: Fit, desk: Desk) -> str:
    """ "They ask for 5 years of experience, and you have 3. Kubernetes isn't on your profile." """
    said: list[str] = []
    asked, years = fit.experience.years_asked or 0, fit.experience.years
    too_few = asked - years > FORGIVEN
    limit = fit.limits[0].name if fit.limits else None
    # "The job is a big step up" says less than the years do.
    if limit in ("language", "role") or (limit == "level" and not too_few):
        said.append(explain_limit(fit.limits[0], fit))
    if too_few:
        want = "a year" if asked == 1 else f"{asked} years"
        have = years_label(years).removesuffix(" years")
        said.append(f"They ask for {want} of experience, and you have {have}.")
    person = desk.viewer.matcher.person if desk.viewer.matcher else None
    if row.found and person:
        said.append(_not_on_your_profile(missing_skills(row.found, person)))
    return " ".join(filter(None, said))


def _not_on_your_profile(missing: Sequence[tuple[str, ...]]) -> str:
    known = catalog().skills
    alone = [known[choice[0]].name for choice in missing if len(choice) == 1][:MOST_SKILLS]
    if alone:
        [first, *others] = alone
        names = listing([first, *map(in_a_sentence, others)])
        return f"{names} {'are' if others or is_plural(first) else 'is'}n't on your profile."
    if not missing:
        return ""
    # "Kubernetes, and Azure or AWS" is hard to read, so a choice only comes up by itself.
    choice = [in_a_sentence(known[slug].name) for slug in missing[0]]
    shown = choice if len(choice) <= MOST_SKILLS else [*choice[:MOST_SKILLS], "something similar"]
    none = "neither" if len(choice) == 2 else "none of them"
    return f"They want {listing(shown, 'or')}, and {none} is on your profile."
