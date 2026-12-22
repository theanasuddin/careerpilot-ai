"""The answer at the end of a run, held to what the tools and the profile say.

The model writes a few plain sentences, then a line for each job: "#123: They want ... You
have ...". Every sentence is looked up before anyone reads it. One that names a skill or a
number nobody mentioned is left out, and so is one that gives the person the ad's experience.
When nothing the model said about a job is left, our own rules say how well it fits.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from careerpilot.agent.desk import Desk
from careerpilot.agent.jobs import read_jobs
from careerpilot.agent.plain import has_link, without_marks
from careerpilot.jobs.search import JobRow, Viewer
from careerpilot.llm.grounding import Line, basis_of, skills_in
from careerpilot.matching.explain import read_sources
from careerpilot.matching.service import ad_of
from careerpilot.matching.words import explain_limit, explain_part
from careerpilot.reading.skills import find_skills

MAX_JOBS = 12
MAX_NOTE, MAX_TEXT = 360, 1_500

_JOB_LINE = re.compile(r"^[\s>*\u2022.)\d-]*#(\d{1,12})\b[\s*:.,)\]\u2013\u2014-]*(.*)$")
_JOB_ID = re.compile(r"#(\d{1,12})\b")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\u00c4\u00d6\u00c5#\"'(])")
# "They want Python, which you use every day" says one thing about each side.
_THEIRS = r"they|their|the\s+(?:ad|role|job|work|employer|company|position|team)"
_JOINED = r"(?:and|but|so|while|which|whereas|though|although|yet)\s+"
_NEXT_CLAUSE = re.compile(
    rf"[,;]\s+(?=(?:{_JOINED})?(?:you|your|{_THEIRS})\b)|\s+(?={_JOINED}(?:you|your|{_THEIRS})\b)",
    re.IGNORECASE,
)
_WHOSE = re.compile(rf"^(?:\w+\s+)?(you|your|{_THEIRS})\b", re.IGNORECASE)
_MISSING = re.compile(r"\b(?:not|no|never|without|lacks?|lacking|missing|nor)\b|n't\b", re.I)
# "You have strong Python skills" praises someone we only know a CV of. Without the praise
# it's a fact.
_PRAISE = re.compile(
    r"\b(?:very |really )?(?:strong|solid|extensive|deep|excellent|proven|great|good|impressive|"
    r"significant|substantial|robust|expert|advanced|rich|vast|hands-on|direct|clear)\s+"
    r"(?=(?:[\w./+#-]+\s+){0,5}(?:skills?|experience|knowledge|background|expertise|foundation|"
    r"track record|grasp|command|understanding))",
    re.IGNORECASE,
)
_ADVICE = re.compile(
    r"\b(?:could|can|may|might|should|would|if|try|consider|learn|learning)\b", re.IGNORECASE
)


@dataclass(frozen=True)
class JobNote:
    job_id: int
    text: str
    # False when our rules wrote it, because nothing the model said held up.
    by_model: bool = True


@dataclass(frozen=True)
class Answer:
    # A few sentences, or paragraphs with an empty line between them.
    text: str
    jobs: tuple[JobNote, ...] = ()
    # What the model wrote, and what the checks took out. For whoever looks after the app.
    said: str = ""
    dropped: tuple[str, ...] = ()


async def check_answer(desk: Desk, said: str, goal: str) -> Answer:
    """What's left of a model's answer after looking up each sentence."""
    lines: list[str] = []
    named: dict[int, str] = {}
    dropped: list[str] = []
    for line in without_marks(said).splitlines():
        found = _JOB_LINE.match(line)
        if found is None:
            lines.append(line.strip().lstrip("#").strip())
        elif int(found[1]) not in desk.seen:
            dropped.append(line.strip())
        elif len(named) < MAX_JOBS:
            named.setdefault(int(found[1]), found[2])
    notes, left_out = await check_notes(desk, named.items())
    text, also_out = _check_text(desk, lines, goal)
    if not text:
        text = "These fit you best of what I found." if notes else NOTHING_LEFT
    return Answer(text, tuple(notes), said, tuple([*dropped, *left_out, *also_out]))


NOTHING_LEFT = "I couldn't find an answer that I can back up. Try asking in another way."


def jobs_named(desk: Desk, said: str) -> list[int]:
    """The jobs that have a line of their own in an answer."""
    lines = (_JOB_LINE.match(line) for line in without_marks(said).splitlines())
    ids = dict.fromkeys(int(line[1]) for line in lines if line)
    return [job_id for job_id in ids if job_id in desk.seen]


async def check_notes(
    desk: Desk, named: Iterable[tuple[int, str]]
) -> tuple[list[JobNote], list[str]]:
    """What the model says about each job, or our rules when it says nothing true."""
    texts = dict(named)
    async with desk.sessions() as session:
        rows = await read_jobs(session, desk.viewer, texts)
    notes: list[JobNote] = []
    dropped: list[str] = []
    for row in rows:
        kept, left_out = _check_note(row, _without_title(texts[row.job.id], row), desk)
        dropped += [f"#{row.job.id} {sentence}" for sentence in left_out]
        notes.append(JobNote(row.job.id, kept or rules_say(row, desk.viewer), bool(kept)))
    return notes, dropped


def _check_note(row: JobRow, text: str, desk: Desk) -> tuple[str, list[str]]:
    if row.found is None or desk.viewer.matcher is None:
        return "", [text] if text else []
    person = desk.viewer.matcher.person
    sources = read_sources(row.job, row.found, person, desk.parts)
    kept: list[str] = []
    dropped: list[str] = []
    for sentence in _sentences(text):
        if sentence.lower().startswith(row.job.title.lower()[:12]):
            # The title is on the card already.
            continue
        sentence = _without_praise(sentence)
        room = MAX_NOTE - sum(map(len, kept)) - len(sentence)
        good = room >= 0 and _holds(sentence, sources.ad, sources.profile, person.skills)
        (kept if good else dropped).append(sentence)
    if not any(_WHOSE.match(sentence) for sentence in kept):
        # "It's a good match." on its own says nothing.
        return "", [*kept, *dropped]
    return " ".join(kept), dropped


def _without_praise(sentence: str) -> str:
    """Only in what's said of the person. An employer may want strong skills."""
    start, clauses = 0, []
    for clause in _NEXT_CLAUSE.split(sentence):
        at = sentence.index(clause, start)
        whose = _WHOSE.match(clause)
        yours = whose is not None and whose[1].lower() in ("you", "your")
        clauses += [sentence[start:at], _PRAISE.sub("", clause) if yours else clause]
        start = at + len(clause)
    return "".join([*clauses, sentence[start:]])


def _check_text(desk: Desk, lines: Sequence[str], goal: str) -> tuple[str, list[str]]:
    """The part that isn't about one job. It may say what any of the tools said."""
    skills = desk.viewer.skills
    profile = [Line(skill.name) for skill in desk.parts.skills]
    profile += [Line(text) for item in desk.parts.items for text in (item.title, *item.highlights)]
    told = [Line(line) for text in (goal, *desk.told) for line in text.splitlines()]
    kept: list[str] = []
    dropped: list[str] = []
    room = MAX_TEXT
    for line in lines:
        good: list[str] = []
        for sentence in _sentences(line):
            named = _with_titles(sentence, desk)
            if named is None or len(named) > room or not _may_say(named, told, profile, skills):
                dropped.append(sentence)
                continue
            good.append(named)
            room -= len(named)
        kept.append(" ".join(good))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip(), dropped


def _with_titles(sentence: str, desk: Desk) -> str | None:
    """ "#123" means nothing to a reader, so it becomes the job's title. None when there's no
    such job."""
    if any(int(number) not in desk.seen for number in _JOB_ID.findall(sentence)):
        return None

    def title(found: re.Match[str]) -> str:
        job = desk.seen[int(found[1])]
        return f"{job.title} at {job.company}"

    return _JOB_ID.sub(title, sentence)


def _holds(
    sentence: str, ad: Sequence[Line], profile: Sequence[Line], skills: frozenset[str]
) -> bool:
    """Whether a sentence about one job keeps to the ad and to the profile."""
    if has_link(sentence):
        return False
    for clause in _NEXT_CLAUSE.split(sentence):
        whose = _WHOSE.match(clause)
        if _MISSING.search(clause):
            if not _really_missing(clause, [*ad, *profile], skills):
                return False
        elif whose and whose[1].lower() in ("you", "your"):
            if basis_of(clause, [], profile, ad, known_skills=skills).unfounded:
                return False
        elif whose:
            if basis_of(clause, [], ad, profile).unfounded:
                return False
        elif basis_of(clause, [], [*ad, *profile], (), known_skills=skills).unfounded:
            return False
    return True


def _may_say(
    sentence: str, told: Sequence[Line], profile: Sequence[Line], skills: frozenset[str]
) -> bool:
    """Whether a sentence names only skills and numbers that came up, and gives the person
    only skills they have."""
    if has_link(sentence):
        return False
    if basis_of(sentence, [], [*told, *profile], (), known_skills=skills).unfounded:
        return False
    for clause in _NEXT_CLAUSE.split(sentence):
        if _MISSING.search(clause):
            if not _really_missing(clause, [*told, *profile], skills):
                return False
        elif re.match(r"(?:\w+\s+)?you\b", clause, re.I) and not _ADVICE.search(clause):
            named = {match.skill.slug for match in find_skills(clause)}
            if not named <= skills.union(*(skills_in(str(line)) for line in profile)):
                return False
    return True


def _really_missing(clause: str, lines: Sequence[Line], skills: frozenset[str]) -> bool:
    """ "Kubernetes isn't on your profile" has to be about a skill that came up, and that the
    person doesn't have."""
    named = {match.skill.slug for match in find_skills(clause)}
    if not named:
        return True
    return (
        not named <= skills and not basis_of(clause, [], lines, (), known_skills=skills).unfounded
    )


def _without_title(text: str, row: JobRow) -> str:
    """Models like to repeat the title: "#123 Data Engineer at Oura: They want ..."."""
    head, colon, rest = text.partition(":")
    names = (row.job.title.lower()[:12], row.job.company_name.lower())
    if colon and len(head) < 150 and any(name in head.lower() for name in names):
        text = rest
    return " ".join(re.sub(r"^\s*\([^)]*\)", "", text).split())


def _sentences(text: str) -> list[str]:
    return [
        sentence if sentence[-1] in ".!?:" else f"{sentence}."
        for part in _SENTENCE_END.split(text)
        if (sentence := part.strip())
    ]


def rules_say(row: JobRow, viewer: Viewer) -> str:
    """How well a job fits, without a model."""
    fit = viewer.fit(row)
    if fit is None or row.found is None or viewer.matcher is None:
        return "We haven't compared this one with your profile yet."
    said = [explain_part("skills", fit, ad_of(row.job, row.found), viewer.matcher.person)]
    if fit.limits:
        said.append(explain_limit(fit.limits[0], fit))
    return " ".join(said)


async def best_so_far(desk: Desk, text: str, most: int = 5) -> Answer:
    """An answer from what's there, when a run had to end early."""
    ids = desk.read or desk.last_found
    best = sorted(ids, key=lambda job_id: desk.seen[job_id].score or 0, reverse=True)[:most]
    async with desk.sessions() as session:
        rows = await read_jobs(session, desk.viewer, best)
    notes = tuple(JobNote(row.job.id, rules_say(row, desk.viewer), False) for row in rows)
    if notes:
        text += " These are the best jobs it had found by then."
    return Answer(text, notes)
