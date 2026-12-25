"""Finding known skills in text, whichever way they're written."""

import re
from collections.abc import Set
from dataclasses import dataclass
from functools import cache
from typing import Literal

from careerpilot.reading.skill_catalog import CATALOG

Care = Literal["any case", "exact", "in company"]

MAX_WORDS = 5
# How many words to look either side of "Go" for another skill.
NEARBY = 4

_TOKEN = re.compile(r"[^\W_]+(?:\.[^\W_]+)*[+#]*|[^\w\s]")
# These confirm that "Go", "C" or "R" just before them is a programming language.
_CODE_WORDS = {
    "backend", "code", "codebase", "developer", "developers", "development", "engineer",
    "engineers", "language", "microservices", "programmer", "programming", "service", "services",
    "kehittäjä", "utvecklare", "udvikler", "entwickler",
}  # fmt: skip
_CASE_ENDINGS = (
    "lla", "llä", "lta", "ltä", "lle", "ssa", "ssä", "sta", "stä", "ksi", "en", "n", "t", "a", "ä",
)  # fmt: skip
# Longest first, each also after the "i" that Finnish puts between: "Kotlinilla".
_FINNISH_ENDINGS = sorted(
    (link + ending for ending in _CASE_ENDINGS for link in ("", "i")),
    key=len,
    reverse=True,
)
# "Go is new to me", and "Go ahead".
_SAYS_OF_IT = {"is", "was", "isn", "wasn", "would"}
# Everyday phrases that hold a skill's name.
_NOT_SKILLS = re.compile(
    r"\b(?i:go[- ]to[- ]market|too good to go|go[- ]live|go[- ]getter|on the go|series C|"
    r"vitamin C|C[- ](?:level|suite))\b|\bR\s?&\s?D\b|"
    r"\b[Rr]eact (?:to|quickly|fast)\b|\bExcel (?:in|at|as)\b|"
    r"\bSpark (?:joy|curiosity|interest|conversations)\b|\bprivacy,? data protection\b"
)


# These say what a job is. Nobody can put "learn data engineering" on a list for next week, or
# "data engineering" among the skills on a CV.
LINES_OF_WORK = frozenset({
    "back-end-development", "front-end-development", "full-stack-development", "web-development",
    "data-engineering", "data-science", "platform-engineering", "site-reliability-engineering",
})  # fmt: skip


@dataclass(frozen=True)
class Skill:
    slug: str
    name: str
    group: str
    implies: tuple[str, ...]


@dataclass(frozen=True)
class Found:
    skill: Skill
    start: int
    end: int


@dataclass(frozen=True)
class _Form:
    skill: Skill
    care: Care
    written: str  # As in the catalog, for forms whose capitals matter.


@dataclass(frozen=True)
class _Catalog:
    skills: dict[str, Skill]
    forms: dict[str, list[_Form]]
    first_words: frozenset[str]
    # Of the names with more than one word: "framework" in "Robot Framework".
    last_words: frozenset[str]


def slugify(name: str) -> str:
    """ "C++" to "cpp", "Node.js" to "nodejs", "CI/CD" to "ci-cd"."""
    text = name.strip().lower().replace("+", "p").replace("#", "sharp")
    text = re.sub(r"^\.(?=\w)", "dot", text).replace(".", "")
    return re.sub(r"[^\w]+", "-", text).strip("-_")


def _tokens(text: str) -> list[re.Match[str]]:
    return list(_TOKEN.finditer(text))


def _key(words: list[str]) -> str:
    return " ".join(word.lower() for word in words if word != "-")


@cache
def catalog() -> _Catalog:
    skills: dict[str, Skill] = {}
    forms: dict[str, list[_Form]] = {}
    group = ""
    rows: list[tuple[Skill, list[str]]] = []
    for line in CATALOG.strip().splitlines():
        if line.startswith("# "):
            group = line[2:]
            continue
        if not line.strip():
            continue
        names, _, implied = line.partition(" > ")
        name, *others = [part.strip() for part in names.split(" | ")]
        implies = tuple(slugify(part) for part in implied.split(",") if part.strip())
        skill = Skill(slugify(name.lstrip("!")), name.lstrip("!"), group, implies)
        if skill.slug in skills:
            raise ValueError(f"{skill.name} is in the skill catalog twice")
        skills[skill.slug] = skill
        rows.append((skill, others if name.startswith("!") else [name, *others]))
    for skill, written in rows:
        for form in written:
            care: Care = {"=": "exact", "~": "in company"}.get(form[0], "any case")  # type: ignore[assignment]
            bare = form if care == "any case" else form[1:]
            key = _key([token.group() for token in _tokens(bare)])
            forms.setdefault(key, []).append(_Form(skill, care, bare))
    return _Catalog(
        skills,
        forms,
        first_words=frozenset(key.split(" ")[0] for key in forms),
        last_words=frozenset(key.split(" ")[-1] for key in forms if " " in key),
    )


def find_skills(
    text: str,
    language: str | None = None,
    *,
    title: bool = False,
    about: Set[str] = frozenset(),
) -> list[Found]:
    """Every known skill in the text, in order. The longest name wins: "React Native" is one.

    In a job title, any word about code vouches for "Go", "C" and "R", wherever it stands:
    "Software Engineer (Go)". So does what the text is about: in a letter to someone who asks for
    Go, "I built it in Go" can't be anything else."""
    known = catalog()
    masked = _NOT_SKILLS.sub(lambda match: "\u00b7" * len(match.group()), text)
    tokens = [token for token in _tokens(masked) if token.group() != "-"]
    words = [token.group() for token in tokens]
    if language == "fi":
        words = [_without_ending(word, known) for word in words]
    found: list[Found] = []
    doubtful: list[tuple[int, int, _Form]] = []
    sure: set[int] = set()
    index = 0
    while index < len(tokens):
        taken = 1
        if words[index].lower() in known.first_words:
            for size in range(min(MAX_WORDS, len(tokens) - index), 0, -1):
                span = words[index : index + size]
                matches = known.forms.get(_key(span))
                if not matches:
                    continue
                start, end = tokens[index].start(), tokens[index + size - 1].end()
                written = words[index] if size == 1 else masked[start:end]
                form = _pick(matches, written)
                if form is None:
                    continue
                if form.care == "in company":
                    doubtful.append((index, size, form))
                else:
                    found.append(Found(form.skill, start, end))
                    sure.update(range(index, index + size))
                taken = size
                break
        index += taken
    about_code = title and any(word.lower() in _CODE_WORDS for word in words)
    for index, size, form in doubtful:
        following = words[index + size].lower() if index + size < len(words) else ""
        near = range(index - NEARBY, index + size + NEARBY)
        # Two doubtful names vouch for each other when they stand side by side: "C, Go".
        paired = any(
            other != index and abs(other - index) <= 2 and other_form.skill != form.skill
            for other, _, other_form in doubtful
        )
        vouched = following in _CODE_WORDS or paired or any(position in sure for position in near)
        came_up = form.skill.slug in about and (index > 0 or following in _SAYS_OF_IT)
        if about_code or vouched or came_up:
            start, end = tokens[index].start(), tokens[index + size - 1].end()
            found.append(Found(form.skill, start, end))
    return sorted(found, key=lambda item: item.start)


def _without_ending(word: str, known: _Catalog) -> str:
    """ "Pythonilla" and "Azuressa" are "Python" and "Azure" with a Finnish case ending."""
    lower = word.lower()
    if word[0].isupper() and lower not in known.first_words and lower not in known.last_words:
        for ending in _FINNISH_ENDINGS:
            stem = lower.removesuffix(ending)
            if stem != lower and (stem in known.forms or stem in known.last_words):
                return word[: len(stem)]
    return word


def _pick(forms: list[_Form], written: str) -> _Form | None:
    for form in forms:
        if form.care == "any case" or form.written == written:
            return form
    return None


def skill_named(name: str) -> Skill | None:
    """The catalog's skill for one name, as someone would type it: "react", "K8s", "golang"."""
    known = catalog()
    skill = known.skills.get(slugify(name))
    if skill:
        return skill
    forms = known.forms.get(_key([token.group() for token in _tokens(name)]))
    return forms[0].skill if forms else None


def with_implied(slugs: set[str]) -> set[str]:
    """The skills plus everything they bring along: Next.js brings React and JavaScript."""
    known = catalog().skills
    result: set[str] = set()
    waiting = list(slugs)
    while waiting:
        slug = waiting.pop()
        if slug not in result:
            result.add(slug)
            if skill := known.get(slug):
                waiting.extend(skill.implies)
    return result


# Names in a sentence

# Short names for kinds of work. The longer ones show by their small letters: "Data pipelines".
_KINDS_OF_WORK = {
    "Agile", "CI/CD", "Containers", "Cryptography", "Cybersecurity", "DevOps", "DevSecOps",
    "Embeddings", "ETL", "Fine-tuning", "Firmware", "Generative AI", "GitOps", "Kanban",
    "Microservices", "MLOps", "Networking", "NoSQL", "Observability", "Prototyping", "RAG",
    "REST APIs", "Robotics", "Scrum", "Serverless", "Statistics",
}  # fmt: skip
_KEEP_THEIR_CAPITAL = {"Agile", "Android development", "Kanban", "Linux kernel", "Scrum"}
# They end in an s and there's still only one of them: "statistics is", "DevOps is".
_ONE_OF_THEM = ("analysis", "bus", "ics", "less", "Ops", "series")


def is_a_kind_of_work(name: str) -> bool:
    """Whether a skill is a word for what someone does, rather than a product they use."""
    return name in _KINDS_OF_WORK or re.search(r" [a-z]{3}", name) is not None


def in_a_sentence(name: str) -> str:
    """The way a sentence has it: "data pipelines", but "Apache Airflow" and "CI/CD"."""
    if name in _KEEP_THEIR_CAPITAL or not is_a_kind_of_work(name) or not name[1:2].islower():
        return name
    # "DevOps" and "NoSQL" have more than one capital in the same word.
    return name if re.match(r"\w+[A-Z]", name) else name[0].lower() + name[1:]


def needs_translating(name: str) -> bool:
    """Whether a CV in Finnish has a word of its own for it: "Data pipelines", but not "Docker" or
    "CI/CD"."""
    return in_a_sentence(name) != name or re.search(r" [a-z]{3}", name) is not None


def is_plural(name: str) -> bool:
    """Whether a sentence says "are": "data pipelines aren't", but "Kubernetes isn't"."""
    return name.endswith("s") and is_a_kind_of_work(name) and not name.endswith(_ONE_OF_THEM)
