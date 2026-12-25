"""The answer at the end of a run, held to what the tools and the profile say.

The model writes a few plain sentences, then a line for each job: "#123: They want ... You
have ...". Every sentence is looked up before anyone reads it. One that names a skill or a
number nobody mentioned is left out, and so is one that gives the person the ad's experience.
What it says about applications has to be how they stand, and what it says it did has to be
among the steps. When nothing the model said about a job is left, our own rules say how well it
fits, or how it stands.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from landswell.agent.desk import Desk
from landswell.agent.jobs import (
    NEW_DAYS,
    age_label,
    listed_label,
    place_label,
    read_jobs,
)
from landswell.agent.stages import closing_label, tell_them
from landswell.agent.steps import Step
from landswell.cv.rules import listing
from landswell.jobs.search import JobRow
from landswell.llm.grounding import Line, all_skills, basis_of, unknown_names
from landswell.llm.plain import has_link, without_marks
from landswell.matching.explain import read_sources
from landswell.matching.service import ad_of
from landswell.matching.words import explain_limit, explain_part, strength
from landswell.reading.skills import find_skills

MAX_JOBS = 12
MAX_NOTE, MAX_TEXT = 360, 1_500

_JOB_LINE = re.compile(r"^[\s>*\u2022.)\d-]*#(\d{1,12})\b[\s*:.,)\]\u2013\u2014-]*(.*)$")
_JOB_ID = re.compile(r"#(\d{1,12})\b")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\u00c4\u00d6\u00c5#\"'(])")
# "They want Python, which you use every day" says one thing about each side.
_THEIRS = r"they|their|the\s+(?:ad|role|job|work|employer|company|position|team)"
_JOINED = r"(?:and|but|so|while|which|whereas|though|although|yet)\s+"
_NEXT_CLAUSE = re.compile(
    rf"[,;]\s+(?=(?:{_JOINED})?(?:you|your|{_THEIRS})\b)|"
    rf"(?<!\s)\s++(?={_JOINED}(?:you|your|{_THEIRS})\b)|"
    rf"[,;]\s+(?=(?:{_JOINED})?(?:missing|lacking|no|not|without)\b)",
    re.IGNORECASE,
)
_WHOSE = re.compile(rf"^(?:\w+\s+)?(you|your|{_THEIRS})\b", re.IGNORECASE)
# Where "Backend Engineer at Oura, you have ..." stops being the title.
_AFTER_TITLE = re.compile(
    rf"[,:;]\s+(?=(?:you|your|{_THEIRS}|applied|saved|missing|lacking|no|add)\b)", re.IGNORECASE
)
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
# "You set up CI, matching the platform focus." The fact is enough, and the rest often isn't so.
_VERDICT = re.compile(
    r",? (?:(?:and|which|that) )?(?:perfectly |closely |directly |well )?"
    r"(?:match(?:ing|es)|fit(?:ting|s)|align(?:ing|s) (?:\w+ )?with|suit(?:ing|s)|"
    r"(?:making|makes) you|(?:is |are )?relevant (?:to|for)) [^.;]*(?=[.;]|$)",
    re.IGNORECASE,
)
_ADVICE = re.compile(
    r"\b(?:could|can|may|might|should|would|if|try|consider|learn|learning)\b", re.IGNORECASE
)


# "No missing skills" is easy to say. The ad and the profile know better.
_NOTHING_MISSING = re.compile(
    r"\b(?:no|nothing|without|zero) (?:[\w-]+ ){0,2}?(?:missing|gaps?|lacking)\b|"
    r"\bno (?:[\w-]+ ){0,2}?(?:skills?|requirements?) (?:is |are )?"
    r"(?:missing|lacking|needed|required)\b|"
    r"\byou (?:\w+ )?(?:meet|have|match|cover|tick) (?:all|every|everything)\b",
    re.IGNORECASE,
)
_JOBS = r"(?:jobs?|roles?|positions?|openings?|postings?|listings?|ads?|matches|vacanc(?:y|ies))"
# Calling jobs new, and since how many days they'd have to be there for that.
_CALLED_NEW: tuple[tuple[re.Pattern[str], int], ...] = tuple(
    (re.compile(words, re.IGNORECASE), days)
    for words, days in (
        (rf"\b(?:today's (?:\w+ ){{0,3}}?{_JOBS}|{_JOBS} (?:\w+ ){{0,4}}?today)\b", 1),
        (rf"\b(?:this week's (?:\w+ ){{0,3}}?{_JOBS}|{_JOBS} (?:\w+ ){{0,4}}?this week)\b", 7),
        (
            rf"\b(?:new|newest|latest|recent|fresh)(?:ly \w+)? (?:[\w-]+ ){{0,3}}?{_JOBS}\b|"
            rf"\b{_JOBS} (?:\w+ ){{0,4}}?(?:this month|recently|just (?:listed|posted|opened))\b",
            NEW_DAYS,
        ),
    )
)
_ASKS_FOR_NEW = re.compile(
    r"\b(?:today|this week)(?:'s)?\b|"
    r"\b(?:new|newest|latest|recent|recently|fresh|this month)\b(?!.*\b(?:today|this week)\b)",
    re.IGNORECASE | re.DOTALL,
)
_SINCE = {"today": (1, "today"), "this week": (7, "this week")}
_SAYS_OLD = re.compile(
    r"\b(?:old|older|oldest|ago|none|nothing new|no new|not new)\b|"
    r"(?:\b(?:no|not|nothing|never|without)|n't)\b(?: [\w'-]+){0,4}? "
    r"(?:new|newer|recent|recently|fresh|today|this (?:week|month))\b",
    re.IGNORECASE,
)
# "Five recent roles" without the "recent" is still an answer. "A roles" isn't.
_NEW_WORD = re.compile(
    rf"(?<!\ba )(?<!\ban )\b(?:new|newest|latest|recent|fresh)(?:ly \w+)? "
    rf"(?=(?:[\w-]+ ){{0,3}}?{_JOBS}\b)",
    re.IGNORECASE,
)
_NUMBERS = ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
# "Five strong backend roles", which is only right when five of them are.
_SO_MANY_STRONG = re.compile(
    rf"\b(?P<many>\d{{1,2}}|{'|'.join(_NUMBERS)}|all|both|these|the)\s+strong\s+"
    rf"(?=(?:[\w-]+\s+){{0,3}}?{_JOBS}\b)",
    re.IGNORECASE,
)


# "All strong or possible fits", "both are weak matches".
_GRADE = {
    "strong": {"strong"},
    "excellent": {"strong"},
    "great": {"strong"},
    "solid": {"strong"},
    "good": {"strong", "possible"},
    "decent": {"strong", "possible"},
    "possible": {"possible"},
    "weak": {"weak"},
    "poor": {"weak"},
}
_ALL_GRADED = re.compile(
    rf"\b(?:all|both|each|every one|these|they(?:'re)?)\b[^.;:]{{0,160}}?"
    rf"\b(?P<grades>(?:{'|'.join(_GRADE)})(?:,? (?:(?:or|and) )?(?:{'|'.join(_GRADE)}))*)\s+"
    r"(?:\w+\s+)?(?:match(?:es)?|fits?)\b[^.;:,]*",
    re.IGNORECASE,
)


# What only the board can say, and the word it has for that.
_ON_THE_BOARD = (
    (re.compile(r"\byou(?:'ve| have| had)?(?: already)? applied\b", re.I), "applied"),
    (
        re.compile(r"\byou(?:'ve| have| had)?(?: got| have)? an? (?:\w+ )?interview\b", re.I),
        "interview",
    ),
    (
        re.compile(r"\b(?:you|they)(?:'ve| have)?(?: got| made| have)?(?: you)? an offer\b", re.I),
        "offer",
    ),
    (
        re.compile(r"\bthey(?:'ve| have)? (?:said no|turned you down|rejected)\b", re.I),
        "they said no",
    ),
)
# "I've saved three of them" is only true when a tool did that. Nothing here can send anything,
# so "I sent it to them" never is.
_I_DID = re.compile(r"\bI(?:'ve| have| had)?(?: also| just| now| then| already)* (\w+)\b", re.I)
_IT_WENT = re.compile(
    r"\b(?:letter|application|cv|e-?mail|message)s?\b[^.,;]{0,40}\b(?:is|was|were|been|got) "
    r"(?:sent|submitted|e-?mailed)\b",
    re.IGNORECASE,
)
_NOBODY_DID = {
    "sent",
    "submitted",
    "applied",
    "emailed",
    "mailed",
    "contacted",
    "messaged",
    "called",
}
_DEEDS = {
    "add_job": {"added"},
    "save_jobs": {"saved", "shortlisted", "bookmarked"},
    "draft_cover_letter": {"drafted", "wrote", "written"},
    "suggest_cv_changes": {"suggested", "tailored"},
    "prepare_interview": {"prepared"},
    "update_application": {
        "updated",
        "moved",
        "marked",
        "noted",
        "changed",
        "wrote",
        "written",
        "added",
        "put",
        "planned",
    },
    "change_preferences": {"updated", "changed", "hid", "hidden"},
}


@dataclass(frozen=True)
class JobNote:
    job_id: int
    text: str
    # False when our rules wrote it, because nothing the model said held up.
    by_model: bool = True
    # In a daily round: whether the job came in lately.
    new: bool = False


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
            if int(found[1]) <= MAX_JOBS:
                # "#1: Go is in 7 ads" numbers a list.
                lines.append(found[2].strip())
            else:
                dropped.append(line.strip())
        elif len(named) < MAX_JOBS:
            named.setdefault(int(found[1]), found[2])
    if not named:
        named = dict.fromkeys(_named_in_passing(desk, lines), "")
    rows = await _open_jobs(desk, named)
    notes, left_out = _check_notes(desk, rows, named)
    text, also_out = _check_text(desk, lines, goal, rows)
    undone = " ".join(_NOT_DONE[tool] for tool in not_done(desk))
    if any(map(_ALL_GRADED.search, also_out)):
        text = " ".join(filter(None, [text, _in_grades(desk, rows)]))
    if not text and notes:
        saved = {job for step in _done(desk, "save_jobs") for job in step.jobs}
        there = saved.issuperset(note.job_id for note in notes)
        also = ", and they're on your board now" if there else ""
        text = f"These fit you best of what I found{also}."
        if all(row.application and row.application.stage != "saved" for row in rows):
            text = "This is how they stand."
    older = None if _SAYS_OLD.search(text) else _how_old(rows, goal)
    text = _and_then(text, older, undone) or NOTHING_LEFT
    return Answer(text, tuple(notes), said, tuple([*dropped, *left_out, *also_out]))


def _and_then(text: str, *more: str | None) -> str:
    """With what we have to add. After that, "Here are five:" doesn't lead to the jobs any more."""
    also = " ".join(filter(None, more))
    if also and text.endswith(":"):
        text = f"{text[:-1]}."
    return " ".join(filter(None, [text, also]))


def _named_in_passing(desk: Desk, lines: Sequence[str]) -> list[int]:
    """The jobs that an answer names in its text, when none has a line of its own. Without a card
    there'd be no way to them. What the agent did something for has a link already, but one that
    has just come in is what the answer is about."""
    text = " ".join(lines)
    did = _DEEDS.keys() - {"add_job"}
    linked = {job_id for step in desk.steps.all if step.kind in did for job_id in step.jobs}
    named = desk.named_in(_with_titles(text, desk) or text)
    return [job_id for job_id in named if job_id not in linked][:MAX_JOBS]


# "I haven't saved them yet. Shall I?"
_OF_SAVING = re.compile(r"\b(?:sav(?:e|ed|ing)|shortlisted|bookmarked)\b|\?$", re.IGNORECASE)


def without_saving(said: str) -> str:
    """An answer without its questions and what it says about saving jobs, for when we ask about
    that ourselves."""
    lines = without_marks(said).splitlines()
    return "\n".join(line if _JOB_LINE.match(line) else _on_other_things(line) for line in lines)


def _on_other_things(line: str) -> str:
    return " ".join(each for each in _sentences(line) if not _OF_SAVING.search(each))


def now_saved(answer: Answer, saved: int) -> Answer:
    """The answer to an agent's question that we asked. It was written before they said yes."""
    if not saved or "on your board now" in answer.text:
        return answer
    if saved == len(answer.jobs):
        also = "It's" if saved == 1 else "They're"
    else:
        also = "The one you picked is" if saved == 1 else f"The {saved} you picked are"
    return replace(answer, text=_and_then(answer.text, f"{also} on your board now."))


NOTHING_LEFT = "I couldn't find an answer that I can back up. Try asking in another way."
# What they can ask for, by the tool that does it: what to tell the agent while it isn't done,
# and what to tell them when it never was.
STILL_TO_DO = {
    "add_job": "call add_job with the number of their link",
    "save_jobs": "call save_jobs with the jobs you chose",
    "draft_cover_letter": "call draft_cover_letter, and don't write a letter yourself",
    "suggest_cv_changes": "call suggest_cv_changes",
    "update_application": "call update_application",
    "prepare_interview": "call prepare_interview",
}
_NOT_DONE = {
    "add_job": "I haven't opened your link.",
    "save_jobs": "I haven't saved anything.",
    "draft_cover_letter": "I haven't written a letter.",
    "suggest_cv_changes": "I haven't gone through your CV.",
    "update_application": "I haven't changed anything on your board.",
    "prepare_interview": "I haven't prepared any questions.",
}


def _done(desk: Desk, kind: str) -> list[Step]:
    return [step for step in desk.steps.all if step.kind == kind and step.status == "done"]


def not_done(desk: Desk) -> list[str]:
    """The tools for what they asked for, as far as the agent hasn't called them."""
    called = {*desk.tried, *(step.kind for step in desk.steps.all)}
    return [tool for tool in _NOT_DONE if tool in desk.wants - called]


def _how_old(rows: Sequence[JobRow], goal: str) -> str | None:
    """What to add when they asked for new jobs and got older ones."""
    asked = _ASKS_FOR_NEW.search(goal)
    if not rows or not asked:
        return None
    newest = max(row.job.listed_at for row in rows)
    since = _SINCE.get(asked[0].lower().removesuffix("'s"))
    if _days(newest) <= (since[0] if since else NEW_DAYS):
        return None
    ago = f"listed {age_label(newest)} ago"
    if len(rows) == 1:
        return f"It didn't come up {since[1]}: it was {ago}." if since else f"It was {ago}."
    said = f"came up {since[1]}" if since else "are new"
    return f"None of these {said}: the latest was {ago}."


def _in_grades(desk: Desk, rows: Sequence[JobRow]) -> str | None:
    """ "4 are strong matches and 1 is a weak match." """
    counts = Counter(strength(fit.total) for row in rows if (fit := desk.viewer.fit(row)))
    if not counts:
        return None
    if len(counts) == 1:
        [(word, count)] = counts.items()
        if count == 1:
            return f"It's a {word} match."
        return f"{'Both' if count == 2 else f'All {count}'} are {word} matches."
    said = [
        f"{count} is a {word} match" if count == 1 else f"{count} are {word} matches"
        for word in ("strong", "possible", "weak")
        if (count := counts[word])
    ]
    return f"{listing(said)}."


def jobs_named(desk: Desk, said: str) -> list[int]:
    """The jobs that have a line of their own in an answer."""
    lines = (_JOB_LINE.match(line) for line in without_marks(said).splitlines())
    ids = dict.fromkeys(int(line[1]) for line in lines if line)
    return [job_id for job_id in ids if job_id in desk.seen]


async def check_notes(
    desk: Desk, named: Iterable[tuple[int, str]]
) -> tuple[list[JobNote], list[str]]:
    """What the model says about each job, or our rules when it says nothing true."""
    texts = {job_id: without_marks(text) for job_id, text in named}
    return _check_notes(desk, await _open_jobs(desk, texts), texts)


async def _open_jobs(desk: Desk, ids: Iterable[int]) -> list[JobRow]:
    async with desk.sessions() as session:
        return await read_jobs(session, desk.viewer, ids)


def _check_notes(
    desk: Desk, rows: Sequence[JobRow], texts: Mapping[int, str]
) -> tuple[list[JobNote], list[str]]:
    notes: list[JobNote] = []
    dropped: list[str] = []
    for row in rows:
        kept, left_out = _check_note(row, _without_title(texts[row.job.id], row), desk)
        dropped += [f"#{row.job.id} {sentence}" for sentence in left_out]
        notes.append(JobNote(row.job.id, kept or rules_say(row, desk), bool(kept)))
    return notes, dropped


def _check_note(row: JobRow, text: str, desk: Desk) -> tuple[str, list[str]]:
    stands = desk.stands.get(row.job.id, "")
    ad: Sequence[Line] = ()
    profile = _as_lines(stands)
    skills: frozenset[str] = frozenset()
    if row.found and desk.viewer.matcher:
        person = desk.viewer.matcher.person
        sources = read_sources(row.job, row.found, person, desk.parts)
        # They may have applied to "Tampere Data", or got an offer from it.
        known = [*sources.profile, *profile, Line(row.job.company_name)]
        ad, profile, skills = sources.ad, known, person.skills
        ad = [*ad, Line(f"{place_label(row.job)}. {listed_label(row.job)}")]
        if row.found.closing_text:
            closing = closing_label(row, desk.today)
            ad = [*ad, Line(row.found.closing_text), Line(closing)]
    elif not stands:
        return "", [text] if text else []
    names = [*ad, *profile, *_with_names(desk), Line(row.job.description_text)]
    kept: list[str] = []
    dropped: list[str] = []
    for sentence in _sentences(text):
        if sentence.lower().startswith(row.job.title.lower()[:12]):
            # The title is on the card already.
            continue
        sentence = _VERDICT.sub("", _without_praise(sentence))
        room = MAX_NOTE - sum(map(len, kept)) - len(sentence)
        good = (
            room >= 0
            and _is_so(sentence, desk, stands)
            and not (_NOTHING_MISSING.search(sentence) and _something_missing(row, desk))
            and _holds(sentence, ad, profile, skills)
            and not unknown_names(sentence, names)
        )
        (kept if good else dropped).append(sentence)
    employer = f"{row.job.company_name.lower()} "
    if any(_WHOSE.match(each) or each.lower().startswith(employer) for each in kept):
        return " ".join(kept), dropped
    if kept and row.application and row.application.stage != "saved":
        # "Ask them how it's going" needs to say since when.
        return " ".join([_told_by_us(row, desk), *kept]), dropped
    # "It's a good match." on its own says nothing.
    return "", [*kept, *dropped]


def _told_by_us(row: JobRow, desk: Desk) -> str:
    return tell_them(row, desk.today, desk.preferences.timezone)


def _with_names(desk: Desk) -> list[Line]:
    """Where an employer, a place or a person in an answer can come from. A name that came up
    nowhere is made up, or it's from the example that the model got."""
    said = [*desk.they_wrote, *desk.told, *desk.preferences.locations]
    said += [f"{job.title} at {job.company}" for job in desk.seen.values()]
    said += [
        f"{item.title} {item.organization or ''} {item.location or ''}" for item in desk.parts.items
    ]
    return [Line(text) for text in said]


def _something_missing(row: JobRow, desk: Desk) -> bool:
    fit = desk.viewer.fit(row)
    if fit is None:
        return True
    return bool(fit.limits) or any(ask.must and ask.credit < 1 for ask in fit.skills.asks)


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


def _check_text(
    desk: Desk, lines: Sequence[str], goal: str, rows: Sequence[JobRow]
) -> tuple[str, list[str]]:
    """The part that isn't about one job. It may say what any of the tools said. `rows` are the
    jobs that the answer goes on to name."""
    skills = desk.viewer.skills
    profile = [Line(skill.name) for skill in desk.parts.skills]
    profile += [Line(text) for item in desk.parts.items for text in (item.title, *item.highlights)]
    done = [text for step in desk.steps.all for text in (step.title, step.found) if text]
    told = [Line(line) for text in (goal, *desk.told, *done) for line in text.splitlines()]
    told += [line for stands in desk.stands.values() for line in _as_lines(stands)]
    names = [*told, *profile, *_with_names(desk)]
    kept: list[str] = []
    dropped: list[str] = []
    room = MAX_TEXT
    for line in lines:
        good: list[str] = []
        for sentence in _sentences(line):
            fair = _graded_right(sentence, desk, rows)
            if fair != sentence:
                dropped.append(sentence)
            fair = _as_new_as_they_are(_as_strong_as_they_are(fair, desk, rows), rows)
            named = _with_titles(fair, desk) if fair else None
            if (
                named is None
                or len(named) > room
                or not _is_so(named, desk, _stands_of(sentence, desk))
                or not _is_as_new(named, rows)
                or not _may_say(_without_counts(named, desk), told, profile, skills)
                or unknown_names(named, names)
            ):
                if sentence not in dropped:
                    dropped.append(sentence)
                continue
            good.append(named)
            room -= len(named)
        kept.append(" ".join(good))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip(), dropped


def _stands_of(sentence: str, desk: Desk) -> str | None:
    """How it stands with the one job that a sentence is about. None when it isn't about one."""
    ids = [int(number) for number in _JOB_ID.findall(sentence)] or desk.meant(sentence, desk.stands)
    return desk.stands.get(ids[0], "") if len(ids) == 1 else None


def _graded_right(sentence: str, desk: Desk, rows: Sequence[JobRow]) -> str:
    """Without "all strong matches" when one of them is weak. Empty when nothing is left."""
    found = _ALL_GRADED.search(sentence)
    if found is None:
        return sentence
    named = set().union(
        *(_GRADE[word] for word in re.findall(r"\w+", found["grades"].lower()) if word in _GRADE)
    )
    if all(strength(fit.total) in named for row in rows if (fit := desk.viewer.fit(row))):
        return sentence
    before, after = sentence[: found.start()].rstrip(), sentence[found.end() :]
    return f"{before[:-1]}." if before.endswith(",") and after == "." else ""


def _as_new_as_they_are(sentence: str, rows: Sequence[JobRow]) -> str:
    """ "Five recent roles" without the "recent", when none of them is."""
    if _is_as_new(sentence, rows):
        return sentence
    said = _NEW_WORD.sub("", sentence)
    return said[:1].upper() + said[1:]


def _is_as_new(sentence: str, rows: Sequence[JobRow]) -> bool:
    """ "The best new roles this week" needs one that is."""
    if not rows or _SAYS_OLD.search(sentence):
        return True
    newest = min(_days(row.job.listed_at) for row in rows)
    return all(newest <= days for says, days in _CALLED_NEW if says.search(sentence))


def _days(since: datetime) -> int:
    return (datetime.now(UTC) - since).days


def _as_strong_as_they_are(sentence: str, desk: Desk, rows: Sequence[JobRow]) -> str:
    """ "Five strong roles" without the "strong", when some of them aren't."""
    fits = [fit for row in rows if (fit := desk.viewer.fit(row))]
    strong = sum(strength(fit.total) == "strong" for fit in fits)

    def so_many(found: re.Match[str]) -> str:
        many = found["many"].lower()
        count = int(many) if many.isdigit() else len(rows)
        if many in _NUMBERS:
            count = _NUMBERS.index(many) + 2
        told = any(f"{count} strong" in text for text in desk.told)
        return found[0] if count <= strong or told else f"{found['many']} "

    return _SO_MANY_STRONG.sub(so_many, sentence) if rows else sentence


def _with_titles(sentence: str, desk: Desk) -> str | None:
    """ "#123" means nothing to a reader, so it becomes the job's title. None when there's no
    such job."""
    if any(int(number) not in desk.seen for number in _JOB_ID.findall(sentence)):
        return None

    def title(found: re.Match[str]) -> str:
        job = desk.seen[int(found[1])]
        # "#123 at Solita" has the employer already.
        named = found.string[found.end() :].lower().startswith(f" at {job.company.lower()}")
        return job.title if named else f"{job.title} at {job.company}"

    return _JOB_ID.sub(title, sentence)


def _as_lines(stands: str) -> list[Line]:
    """How an application stands, to look things up in. "19 days ago" is 3 weeks ago too."""
    if not stands:
        return []
    days = [int(number) for number in re.findall(r"\b(\d{1,5}) days ago", stands)]
    weeks = {str(number) for many in days for number in (many // 7, round(many / 7))}
    return [Line(" ".join([stands, *weeks]))]


def _without_counts(sentence: str, desk: Desk) -> str:
    """ "3 of them" without the 3, if there were that many. The agent may count."""

    def counted(found: re.Match[str]) -> str:
        return "" if int(found[0]) <= len(desk.seen) else found[0]

    return re.sub(
        r"\b\d{1,2}(?= (?:of (?:them|these|those|your)|applications?)\b)", counted, sentence
    )


def _is_so(sentence: str, desk: Desk, stands: str | None) -> bool:
    """Whether an application stands as the sentence says, and the agent did what it says it
    did. `stands` is None when the sentence isn't about one job."""
    if _IT_WENT.search(sentence):
        return False
    if did := _I_DID.search(sentence):
        verb = did[1].lower()
        tools = {tool for tool, verbs in _DEEDS.items() if verb in verbs}
        if verb in _NOBODY_DID or (tools and not tools & _did(desk)):
            return False
    if stands is None:
        return True
    words = stands.lower()
    return all(word in words for says, word in _ON_THE_BOARD if says.search(sentence))


def _did(desk: Desk) -> set[str]:
    """The tools that did what they're for. One yes can add a job and save it too."""
    steps = [step for step in desk.steps.all if step.status == "done"]
    saved = any(step.kind == "add_job" and desk.stands.keys() & {*step.jobs} for step in steps)
    return {step.kind for step in steps} | ({"save_jobs"} if saved else set())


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
            theirs = skills | all_skills(profile)
            about = theirs | all_skills(told)
            named = {match.skill.slug for match in find_skills(clause, about=about)}
            if not named <= theirs:
                return False
    return True


def _really_missing(clause: str, lines: Sequence[Line], skills: frozenset[str]) -> bool:
    """ "Kubernetes isn't on your profile" has to be about a skill that came up, and that the
    person doesn't have."""
    about = skills | all_skills(lines)
    named = {match.skill.slug for match in find_skills(clause, about=about)}
    if named and named <= skills:
        return False
    return not basis_of(clause, [], lines, (), known_skills=skills).unfounded


def _without_title(text: str, row: JobRow) -> str:
    """Models like to repeat the title: "#123 Data Engineer at Oura: They want ..."."""
    names = (row.job.title.lower()[:12], row.job.company_name.lower())
    head, colon, rest = text.partition(":")
    if colon and len(head) < 150 and any(name in head.lower() for name in names):
        text = rest
    after = _AFTER_TITLE.search(text)
    if after and after.start() < 150 and not _WHOSE.match(text):
        head = text[: after.start()].lower()
        if any(name in head for name in names) and not re.search(r"[.!?]\s", head):
            text = text[after.end() :]
    text = " ".join(re.sub(r"^\s*\([^)]*\)", "", text).split())
    # "Applied 19 days ago" is about them, and "you know Go" begins a sentence now.
    text = re.sub(r"^(applied|saved)\b", lambda did: f"You {did[0].lower()}", text, flags=re.I)
    text = re.sub(r"^(has|is|was)\b", lambda did: f"It {did[0].lower()}", text, flags=re.I)
    return text[:1].upper() + text[1:]


def _sentences(text: str) -> list[str]:
    return [
        sentence if sentence[-1] in ".!?:" else f"{sentence}."
        for part in _SENTENCE_END.split(text)
        if (sentence := part.strip())
    ]


# What waits for them after these steps, for a job that nothing else is said about.
_WAITS_FOR_YOU = {
    "draft_cover_letter": "Your letter is on its page, for you to read and approve.",
    "suggest_cv_changes": "The suggestions for your CV are on its page, for a yes or no to each.",
    "prepare_interview": "The questions are on the interview's page, where you can practise them.",
}


def rules_say(row: JobRow, desk: Desk) -> str:
    """How well a job fits, or how the application for it stands, without a model."""
    for step in reversed(desk.steps.all):
        if step.kind in _WAITS_FOR_YOU and step.status == "done" and step.jobs == [row.job.id]:
            return _WAITS_FOR_YOU[step.kind]
    if row.application and row.application.stage != "saved":
        first, *more = [*desk.whats_next(row), ""]
        ahead = [f"Next: {first}." if first else "", *(f"Then: {each}." for each in more if each)]
        return " ".join(filter(None, [_told_by_us(row, desk), *ahead]))
    viewer = desk.viewer
    fit = viewer.fit(row)
    if fit is None or row.found is None or viewer.matcher is None:
        return "We haven't compared this one with your profile yet."
    said = [explain_part("skills", fit, ad_of(row.job, row.found), viewer.matcher.person)]
    if fit.limits:
        said.append(explain_limit(fit.limits[0], fit))
    return " ".join(said)


async def best_so_far(desk: Desk, text: str, most: int = 5) -> Answer:
    """An answer from what's there, when a run had to end early."""
    did = [
        f"{step.title[0].lower()}{step.title[1:]}"
        for step in desk.steps.all
        if step.kind in _DEEDS and step.status == "done"
    ]
    if did:
        return Answer(f"{text} Before that it {listing(did)}.")
    ids = desk.read or desk.last_found
    best = sorted(ids, key=lambda job_id: desk.seen[job_id].score or 0, reverse=True)[:most]
    # The board comes in the order in which its jobs need the person.
    on_board = list(desk.stands)[:most] if _done(desk, "list_applications") else []
    async with desk.sessions() as session:
        rows = await read_jobs(session, desk.viewer, best or on_board)
    notes = tuple(JobNote(row.job.id, rules_say(row, desk), False) for row in rows)
    if notes and best:
        text += " These are the best jobs it had found by then."
    elif notes:
        text += " This is how your applications stand."
    return Answer(text, notes)
