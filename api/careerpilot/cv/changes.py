"""One change to a CV for one job: what it was, what it'd be, and what the person said."""

import difflib
import hashlib
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any, Literal, Protocol, get_args

from careerpilot.db.models import ProfileItem
from careerpilot.llm.grounding import Line

ChangeKind = Literal[
    # A text in other words
    "headline",
    "summary",
    "line",
    # The same things in another order. New skills can be among them.
    "skills",
    "points",
    "projects",
    # An entry or a section of their own that this CV does without
    "left_out",
    # One that isn't on their CV otherwise, and is on this one
    "put_on",
]
ChangeState = Literal["open", "accepted", "skipped"]
TextKind = Literal["headline", "summary", "line"]
TEXTS: frozenset[ChangeKind] = frozenset(get_args(TextKind))


@dataclass(frozen=True)
class Change:
    id: str
    kind: ChangeKind
    # One text, or a list in its order. A profile without a headline has nothing before.
    before: tuple[str, ...]
    after: tuple[str, ...]
    # The entry of the profile it's about, by its key.
    entry: str | None = None
    why: str | None = None
    # The lines of the ad it answers.
    ad: tuple[Line, ...] = ()
    # What only the person can tell: whether they did use Kafka there.
    doubts: tuple[str, ...] = ()
    state: ChangeState = "open"
    # Whether the person wrote it or asked for it themselves.
    by_hand: bool = False

    @property
    def text(self) -> str:
        """What a text says after the change. Empty when the CV does without it."""
        return self.after[0] if self.after else ""

    @property
    def was(self) -> str:
        return self.before[0] if self.before else ""


type Place = tuple[ChangeKind, str | None]


def place_of(change: Change) -> Place:
    """What it changes. There's one change for each place at most. A line is known by what it
    says on the profile."""
    return change.kind, change.was if change.kind == "line" else change.entry


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Named(Protocol):
    """What tells a job or a project from the others, in whatever shape it comes."""

    @property
    def kind(self) -> str: ...
    @property
    def title(self) -> str: ...
    @property
    def organization(self) -> str | None: ...
    @property
    def start_date(self) -> str | None: ...


def key_of(item: ProfileItem | Named) -> str:
    """The same for the same job or project, however often the profile is saved. The rows get
    new IDs each time."""
    return _key(item.kind, item.title, item.organization or "", item.start_date or "")


def key_of_own(heading: str) -> str:
    """The same for a section with a heading of their own."""
    return _key("own", heading)


def _key(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).casefold().encode()).hexdigest()[:12]


def as_json(change: Change) -> dict[str, Any]:
    return asdict(change)


def from_json(stored: Mapping[str, Any]) -> Change:
    lists = {name: tuple(stored[name]) for name in ("before", "after", "doubts")}
    return Change(**{**stored, **lists, "ad": tuple(Line(**line) for line in stored["ad"])})


# Before and after in one text

PartKind = Literal["same", "gone", "new"]
# Two texts with less in common than this are easier to read one after the other.
ALIKE = 0.5


@dataclass(frozen=True)
class Part:
    kind: PartKind
    text: str


def diff(before: str, after: str) -> tuple[Part, ...]:
    """What goes and what comes, word by word. The parts are to be joined with spaces."""
    old, new = before.split(), after.split()
    # "Python," and "Python" are the same word with another comma.
    match = difflib.SequenceMatcher(None, _bare(old), _bare(new), autojunk=False)
    if match.ratio() < ALIKE:
        whole: tuple[tuple[PartKind, str], ...] = (("gone", before), ("new", after))
        return tuple(Part(kind, text) for kind, text in whole if text)
    runs: list[tuple[bool, list[str], list[str]]] = []
    for tag, from_old, to_old, from_new, to_new in match.get_opcodes():
        gone, come = old[from_old:to_old], new[from_new:to_new]
        # One word that stayed between two that changed only makes it harder to read.
        inside = from_old > 0 and to_old < len(old)
        same = tag == "equal" and not (inside and len(come) == 1)
        if runs and not same and not runs[-1][0]:
            runs[-1][1].extend(gone)
            runs[-1][2].extend(come)
        else:
            runs.append((same, gone, come))
    parts: list[Part] = []
    for same, gone, come in runs:
        kinds: tuple[tuple[PartKind, list[str]], ...] = (
            (("same", come),) if same else (("gone", gone), ("new", come))
        )
        parts += [Part(kind, " ".join(words)) for kind, words in kinds if words]
    return tuple(parts)


def _bare(words: Sequence[str]) -> list[str]:
    return [re.sub(r"^\W+|[^\w+#]+$", "", word).casefold() or word for word in words]
