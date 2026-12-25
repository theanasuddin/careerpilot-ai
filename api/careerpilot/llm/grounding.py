"""Holding a sentence to the lines it rests on.

Asked why a job suits someone, models like to describe the person in the ad's words: an ad
that wants "production systems" turns a hobby project into one. So every sentence we ask for
is about one side only, the employer or the person, and may only say what that side's lines
say. Skills and numbers have to be there. Other words may be the model's own, as long as
they weren't taken from the other side.
"""

import re
from collections.abc import Collection, Iterable, Sequence, Set
from dataclasses import dataclass
from functools import lru_cache

from careerpilot.reading.dates import NamedDay, days_in
from careerpilot.reading.degrees import degrees_in
from careerpilot.reading.numbers import digits_of, numbers_in, written_in_digits
from careerpilot.reading.requirements import title_skills
from careerpilot.reading.skills import find_skills, with_implied
from careerpilot.sources.text import fold


@dataclass(frozen=True)
class Line:
    """A numbered line that a model may point at, as it's shown to people."""

    text: str
    where: str | None = None

    def __str__(self) -> str:
        return f"{self.where}: {self.text}" if self.where else self.text


@dataclass(frozen=True)
class Basis:
    # The lines a sentence named, and those it should have named.
    lines: tuple[Line, ...]
    # What it says that its side doesn't.
    unfounded: tuple[str, ...]


def basis_of(
    sentence: str,
    named: Sequence[Line],
    own: Sequence[Line],
    other: Sequence[Line],
    *,
    known_skills: frozenset[str] = frozenset(),
    also_plain: Set[str] = frozenset(),
    about: frozenset[str] = frozenset(),
) -> Basis:
    """Look up a sentence on its own side. `known_skills` count even when no line has them, and
    `also_plain` has stems of more words that nobody could have borrowed. `about` are the skills
    that have come up, for a short name such as Go: those of the lines when it's empty."""
    lines = list(dict.fromkeys(named))
    unfounded: list[str] = []

    def look_up(what: str, lines_with: list[Line]) -> None:
        if not lines_with:
            unfounded.append(what)
        elif not set(lines_with) & set(lines):
            # Models lose count of their lines. The right one is worth more than the number.
            lines.append(lines_with[0])

    left = stems_of(sentence).copy()
    about = about or all_skills([*own, *other])
    for found in find_skills(sentence, about=about):
        words = stems_of(sentence[found.start : found.end]).keys()
        # "Automated tests" is there when a line says "test strategy and automation".
        lines_with = [
            line
            for line in own
            if found.skill.slug in skills_in(str(line), about)
            or (len(words) > 1 and words <= stems_of(str(line)).keys())
        ]
        if lines_with or found.skill.slug not in known_skills:
            look_up(found.skill.name, lines_with)
        for word in words:
            left.pop(word, None)
    if (found := _AI.search(sentence)) and not known_skills & _KINDS_OF_AI:
        look_up(found[0], [line for line in own if _has_ai(line)])
    without_days = sentence
    for day in _days(sentence):
        said = sentence[day.start : day.end].rstrip(".")
        look_up(said, [line for line in own if any(map(day.same_as, days_in(str(line))))])
        without_days = without_days.replace(said, "")
    for number in written_in_digits(without_months(without_days)):
        digits = digits_of(number)
        look_up(number, [line for line in own if digits in numbers_in(without_months(str(line)))])
    ours, theirs = all_words(own), all_words(other)
    for stem, word in left.items():
        if stem in PLAIN or stem in also_plain:
            continue
        if has_stem(theirs, stem) and not has_stem(ours, stem):
            unfounded.append(word)
    return Basis(tuple(lines), tuple(dict.fromkeys(unfounded)))


# Too short for a stem and too wide for a skill, and still a claim.
_AI = re.compile(r"\b(?:AI|ML)\b")
_KINDS_OF_AI = frozenset(
    {
        "ai-agents", "ai-coding-assistants", "azure-machine-learning", "azure-openai",
        "computer-vision", "crewai", "deep-learning", "generative-ai", "langchain",
        "large-language-models", "llamaindex", "llm-evaluation", "machine-learning", "mlops",
        "natural-language-processing", "openai-agents-sdk", "openai-api", "prompt-engineering",
        "rag", "recommender-systems", "reinforcement-learning", "vertex-ai", "vllm",
    }
)  # fmt: skip


def _has_ai(line: Line) -> bool:
    return _AI.search(str(line)) is not None or bool(skills_in(str(line)) & _KINDS_OF_AI)


# A job that ended in "2022-12" doesn't make it twelve years of anything.
_MONTH = re.compile(r"(?<=\b(?:19|20)\d\d)-(?:0[1-9]|1[0-2])\b")


def _days(sentence: str) -> list[NamedDay]:
    """The days in an English sentence. "Of these, 3 may suit you" and "Python 3.12." have none."""
    return [day for day in days_in(sentence) if _IS_A_DAY.search(sentence, day.start, day.end)]


_IS_A_DAY = re.compile(r"[A-Z]|20\d\d")


def without_months(text: str) -> str:
    return _MONTH.sub("", text)


@lru_cache(maxsize=4096)
def skills_in(text: str, about: frozenset[str] = frozenset()) -> frozenset[str]:
    """The skills a line shows, with what they bring along."""
    found = {match.skill.slug for match in find_skills(text, about=about)}
    return frozenset(with_implied(found | {*title_skills(text)}))


def all_skills(lines: Iterable[Line]) -> frozenset[str]:
    return frozenset().union(*(skills_in(str(line)) for line in lines))


# Words

_ENDING = re.compile(r"(?:(?<=at)ions?|ings?|ments?|ies|ied|e[ds]|ers?|(?<!s)s|e|y)$")
# "Production" says more than "product", however alike they look.
_WHOLE = {"production"}
_IRREGULAR = {
    "led": "lead", "drove": "drive", "grew": "grow", "won": "win", "sold": "sell",
    "taught": "teach", "oversaw": "oversee",
}  # fmt: skip


def _stem(word: str) -> str:
    word = _IRREGULAR.get(word, word)
    if word in _WHOLE:
        return word
    short = _ENDING.sub("", word)
    return short if len(short) > 2 else word


@lru_cache(maxsize=4096)
def stems_of(text: str) -> dict[str, str]:
    """The words of a text by their stems: {"operat": "operating"}."""
    return {_stem(word): word for word in fold(text).split() if len(word) > 2 and word.isalpha()}


@lru_cache(maxsize=4096)
def in_stems(text: str) -> str:
    """All of its words in order, by their stems. "Fixing it" and "fix it" come out the same."""
    return " ".join(map(_stem, fold(text).split()))


def all_words(lines: Iterable[Line]) -> set[str]:
    stems = {stem for line in lines for stem in stems_of(str(line))}
    if any(degrees_in(str(line)) for line in lines):
        # "MSc" on a CV and "master's degree" in a sentence are the same thing.
        stems |= stems_of("bachelor master degree university graduate studied").keys()
    return stems


def has_stem(stems: set[str], stem: str) -> bool:
    """Whether a word is there, in any of its forms: "secure" for "security"."""
    if stem in stems:
        return True
    if len(stem) < 5 or stem in _WHOLE:
        return False
    long = [other for other in stems if len(other) >= 5 and other not in _WHOLE]
    return any(other.startswith(stem) or stem.startswith(other) for other in long)


_NAME = re.compile(
    r"(?<![\w.])(?!I\b)[A-Z\u00c0-\u00de][\w\u00c0-\u00ff]*(?:[-&'][\w\u00c0-\u00ff]+)*"
)
# Names that say nothing about anyone.
_COMMON_NAMES = frozenset(
    fold(
        """
        i im ive id ill monday tuesday wednesday thursday friday saturday sunday mondays tuesdays
        wednesdays thursdays fridays saturdays sundays january february
        march april may june july august september october november december christmas english
        finnish swedish norwegian danish estonian german french spanish italian dutch polish russian
        bengali bangla hindi urdu arabic chinese finland sweden norway denmark estonia germany
        europe european nordic nordics eu uk us usa cv api apis it ai ml llm llms data msc bsc phd
        master bachelor ba ma mba hr ceo cto ok pdf gdpr readme
        """
    ).split()
)


def unknown_names(
    sentence: str,
    lines: Collection[Line],
    company: str = "",
    about: frozenset[str] = frozenset(),
) -> list[str]:
    """Names from the middle of a sentence that none of these lines has."""
    known = {word for line in lines for word in fold(str(line)).split()}
    known |= _COMMON_NAMES | set(fold(company).split())
    found = find_skills(sentence, about=about or all_skills(lines))
    skills = [(match.start, match.end) for match in found]
    names: list[str] = []
    for match in _NAME.finditer(sentence):
        first = not re.search(r"[\w,;:)\u2019'\"]\s*$", sentence[: match.start()])
        a_skill = any(start <= match.start() < end for start, end in skills)
        if first or a_skill or known.issuperset(fold(re.sub(r"['\u2019]s$", "", match[0])).split()):
            continue
        names.append(match[0])
    return list(dict.fromkeys(names))


# These say nothing that could be made up. "Production", "scale", "lead" and "customers" aren't
# here on purpose, and neither are words of praise.
PLAIN = stems_of(
    """
    the and that this these those with without from into onto for you your they their them has
    have had was were are been being can could may might would should will not nor but also both
    either each every all any some such same other another more most less least many much few
    several one two three first last next new own once only just even still already now today
    then than when where while which who whom whose what how why since until before after during
    between within across along around about over under through per via like similar including
    include includes together well very too here there out off its itself instead rather
    want wants need needs ask asks look looks expect expects hope get gets give gives take takes
    make makes made making put puts keep keeps know knows known use uses used using see show
    shows say says mean means come comes bring brings help helps let set start started fit fits
    match matches cover covers count counts name named hold holds turn turned
    work works worked working build builds built building create created develop developed
    developing write wrote written writing implement implemented add added apply applied solve
    solved handle handled deliver delivered provide provided support supported improve improved
    learn learned study studied understand run ran running join involve involves based part
    experience experienced expertise background knowledge skill skills ability familiarity
    understanding year years month months time day days week job jobs role roles task tasks
    project projects person people someone company employer way ways thing things kind type area
    field example case result problem process practice method level software system systems
    application applications app apps service services feature features solution solutions tool
    tools technology technologies technical code data engineer engineers engineering developer
    developers program programming language languages profile line lines
    didn doesn don isn wasn weren aren haven hasn hadn couldn wouldn shouldn mustn needn
    """
).keys()
