"""Finding known skills in text, whichever way they're written."""

import re
from collections.abc import Iterable, Set
from dataclasses import dataclass
from functools import cache, lru_cache
from typing import Literal

from landswell.reading.skill_catalog import CATALOG

Care = Literal["any case", "exact", "in company"]

MAX_WORDS = 5
# How many words to look either side of "Go" for another skill.
NEARBY = 4
# And how many before "in Go" for a word about code.
IN_REACH = 6

_TOKEN = re.compile(r"[^\W_]+(?:\.[^\W_]+)*[+#]*|[^\w\s]")
# These confirm that "Go", "C" or "R" just before them is a programming language.
_CODE_WORDS = {
    "backend", "backends", "code", "codebase", "codebases", "compiler", "developer", "developers",
    "development", "engineer", "engineers", "language", "libraries", "library", "microservices",
    "programmer", "programming", "scripts", "service", "services",
    "kehittäjä", "utvecklare", "udvikler", "entwickler",
}  # fmt: skip
# And these when they come a little before "in Go": "hands-on coding skills, preferably in Go",
# "the proxy is in Go".
_IN = {"in", "using"}
_CODING = _CODE_WORDS | {
    "algorithms", "api", "apis", "app", "application", "applications", "apps", "bot", "bots",
    "bugs", "build", "building", "built", "cli", "client", "clients", "coding", "develop",
    "developed", "developing", "engineering", "exporter", "firmware", "microservice", "module",
    "modules", "parser", "parsers", "plugin", "plugins", "program", "programs", "prototype",
    "proxy", "script", "server", "servers", "simulator", "software", "tool", "tools", "worker",
    "workers", "write", "writing", "written", "wrote",
}  # fmt: skip
# The same for "to Go": "moved the parser from C to Go".
_TO = {"to", "into", "from"}
_MOVED = {
    "migrate", "migrated", "migrating", "moved", "moving", "port", "ported", "porting", "rewrite",
    "rewriting", "rewritten", "rewrote", "switched", "translated",
}  # fmt: skip
# "Data engineering and science", "data and computer science".
_DATA_SCIENCE = re.compile(
    r"\bdata(?:,? ?(?:(?:and|or|engineering|analytics|analysis|ai|computer|information)\b|[&/]))"
    r"{1,4}+ ?(?P<its_end>science)\b",
    re.IGNORECASE,
)
# "Vue3", "Python3.12", "ISO26262".
_WITH_A_NUMBER = re.compile(r"([^\W\d_]{3,})(\d+(?:\.\d+)*)\+?")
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
    r"\bSpark (?:joy|curiosity|interest|conversations)\b|\bprivacy,? data protection\b|"
    r"\bDORA (?:metrics|KPIs)\b|\bmetrics\b[^.;\n]{0,40}\bDORA\b|"
    # An audit of its own, and how full a battery is.
    r"\bSOC ?1\b|\bstate[ -]of[ -]charge \(SOC\)|\bSOC\b(?=[^\w\n]{1,3}SOH\b)|"
    # The same letters for lists of makers, a Dutch law, and phones that a company looks after.
    r"\bAML/AVL\b|\bWet DBA\b|(?<=device management \()MDM\b|"
    r"\bMDM\b(?=[^.\n]{0,25}\b(?:Jamf|Kandji|Intune|devices?)\b)|"
    # What recruiters write for LinkedIn has their initials in it: "#LI-ML1".
    r"#LI-\w+"
)


# These say what a job is. Nobody can put "learn data engineering" on a list for next week, or
# "data engineering" among the skills on a CV.
LINES_OF_WORK = frozenset({
    "back-end-development", "front-end-development", "full-stack-development", "web-development",
    "data-engineering", "data-science", "platform-engineering", "site-reliability-engineering",
    "mobile-development", "game-development",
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
                    # "USB-C", and the Vega-C, which is a rocket.
                    before = masked[max(0, start - 2) : start]
                    if len(written) > 1 or not re.match(r"\w-", before):
                        doubtful.append((index, size, form))
                else:
                    found.append(Found(form.skill, start, end))
                    sure.update(range(index, index + size))
                taken = size
                break
        elif form := _with_its_number(words[index], known):
            found.append(Found(form.skill, tokens[index].start(), tokens[index].end()))
            sure.add(index)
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
        if about_code or vouched or came_up or _is_what_they_code_in(words, index):
            start, end = tokens[index].start(), tokens[index + size - 1].end()
            found.append(Found(form.skill, start, end))
    for apart in _DATA_SCIENCE.finditer(masked):
        found.append(Found(known.skills["data-science"], *apart.span("its_end")))
    return sorted(found, key=lambda item: item.start)


def _is_what_they_code_in(words: list[str], index: int) -> bool:
    """ "Software in Go", "programming using Swift", "moved the parser from C to Go"."""
    if not index:
        return False
    just_before = words[index - 1].lower()
    before = {word.lower() for word in words[max(0, index - 1 - IN_REACH) : index - 1]}
    if just_before in _IN:
        return bool(before & (_CODING | _MOVED))
    return just_before in _TO and bool(before & _MOVED)


def _without_ending(word: str, known: _Catalog) -> str:
    """ "Pythonilla" and "Azuressa" are "Python" and "Azure" with a Finnish case ending."""
    lower = word.lower()
    if word[0].isupper() and lower not in known.first_words and lower not in known.last_words:
        for ending in _FINNISH_ENDINGS:
            stem = lower.removesuffix(ending)
            if stem != lower and (stem in known.forms or stem in known.last_words):
                return word[: len(stem)]
    return word


def _with_its_number(word: str, known: _Catalog) -> _Form | None:
    """ "Vue3" is Vue, and "ISO26262" a standard that the list writes with a space."""
    if not (parts := _WITH_A_NUMBER.fullmatch(word)):
        return None
    name, number = parts.groups()
    for written in (f"{name} {number}", name):
        form = _pick(known.forms.get(written.lower(), []), written)
        if form and form.care != "in company":
            return form
    return None


def _pick(forms: list[_Form], written: str) -> _Form | None:
    for form in forms:
        if form.care == "any case" or form.written == written:
            return form
    return None


# What people type


def _form_of(name: str) -> _Form | None:
    known = catalog()
    forms = known.forms.get(_key([token.group() for token in _tokens(name)]), [])
    # "LoRa" is a radio network, and "LoRA" a way to train a model.
    for form in forms:
        if form.written == name:
            return form
    if skill := known.skills.get(slugify(name)):
        return _Form(skill, "any case", skill.name)
    return forms[0] if forms else None


def skill_named(name: str) -> Skill | None:
    """The catalog's skill for one name, as someone would type it: "react", "K8s", "golang"."""
    form = _form_of(name)
    return form.skill if form else None


def _all_named(name: str) -> list[Skill]:
    """Python and pandas for "Python (pandas)", and Java for "Java 17"."""
    if skill := skill_named(name):
        return [skill]
    return [found.skill for found in find_skills(name)]


@lru_cache(maxsize=4_096)
def meant_by(name: str) -> frozenset[str]:
    """What someone's own name for a skill stands for. Nothing when we don't know it."""
    return frozenset(skill.slug for skill in _all_named(name))


def group_of(name: str) -> str | None:
    """The heading it goes under: "Programming languages" for "Java 17"."""
    return next((skill.group for skill in _all_named(name)), None)


def well_written(name: str) -> str:
    """The name with the capitals it should have. A product has one right name, PostgreSQL for
    "postgres". A kind of work has many, so the person's own stays: NLP for "nlp", and "Data
    modeling" for "data modeling"."""
    form = _form_of(name)
    if form is None:
        return name
    if not is_a_kind_of_work(form.skill.name):
        return form.skill.name
    first = form.written.split()[0]
    small = first.islower() and not re.search(r"\d", first)
    return form.written[0].upper() + form.written[1:] if small else form.written


def with_implied(slugs: Iterable[str]) -> set[str]:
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
    "Agile", "Bioinformatics", "Blockchain", "Bootloaders", "CI/CD", "Containers",
    "Conversational AI", "Cryptography", "Cybersecurity", "DevOps", "DevSecOps", "Econometrics",
    "Edge AI", "ELT", "Embedded C", "Embeddings", "ETL", "Explainable AI", "Fine-tuning",
    "Firewalls", "Firmware", "Generative AI", "GitOps", "Headless CMS", "Kanban", "LLMOps",
    "Mainframes", "Mechatronics", "Microcontrollers", "Microservices", "MLOps", "Multimodal AI",
    "Networking", "NoSQL", "Observability", "Prototyping", "RAG", "Responsible AI", "REST APIs",
    "Reverse ETL", "Robotics", "Scrum", "Serverless", "Statistics", "Virtualisation",
    "Wireframing",
}  # fmt: skip
_KEEP_THEIR_CAPITAL = {
    "Agile", "Android development", "Bayesian statistics", "Kanban", "Linux kernel", "Scrum",
}  # fmt: skip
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
