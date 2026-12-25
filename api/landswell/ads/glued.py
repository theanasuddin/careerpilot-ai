"""Lines that a site has stuck together: "...and qualityYou will design". It took the tags out of
an ad and put nothing in their place, so headings, paragraphs and points became one long line.

Names have capital letters in the middle too: "JavaScript", "LinkedIn", "SmartCraft". So a word is
only cut where both sides are words of their own, and only in a text that has several such places.
"""

import re

from landswell.reading.skills import skill_named
from landswell.reading.spelling import is_word

# A line that's longer than this has lost its ends.
LONG = 600
# So many places make it sure that it wasn't a slip.
ENOUGH = 3

# What new lines in ads begin with. Behind a name that's all there is to go by: "PythonExperience".
_BEGINNINGS = frozenset(
    """
    a about ability also and any apply are as at be benefits bonus build can comfortable
    collaborate contribute create degree deliver design develop do drive english ensure excellent
    experience experienced familiarity fluent for from good great have help here hold how if
    in is it join key knowledge lead location maintain must nice no not on optional opportunity our
    own please plus position preferred proven qualifications read ready requirements
    responsibilities role salary send skills solid some someone start strong support take team that
    the there they this to together understanding us use we what when where who why will willingness
    with work working write you your
    ansökan arbetsuppgifter bra du dina för har hos kvalifikationer med meriterande om som till
    tjänsten vad varför vi vår våra är
    arvostamme edellytämme eduksi etsimme haemme hakemus hae ja jos kokemusta kiinnostuitko
    lisäksi lisätietoja me meillä mitä odotamme olet palkka sinulla sinä sujuva tarjoamme tehtävä
    tehtävään toivomme tule työ työskentelet
    aufgaben dein deine das der die für ihr ihre mit unser unsere was wir
    """.split()  # noqa: SIM905
)
# Names that the list of skills doesn't have, with one of those words in them.
_NAMES = {"linkedin", "cowork", "coworking", "wework", "wechat", "builtin", "howto", "openai"}

# "B.Sc.", "M.Eng." and "B.A."
_DEGREES = {"A", "E", "S", "Sc", "Eng", "Tech", "Ed", "Com"}

_CAPITAL, _SMALL = "A-ZÄÖÅÜÉØÆ", "a-zäöåüéøæß"
_PLACES = re.compile(
    # A sentence without a space behind it
    rf"(?<=[^\W_][.!?:;])(?=[\u201c\u201e]?[{_CAPITAL}])|"
    rf"(?<=[)\]\u201d\"%][.!?:;])(?=[{_CAPITAL}])|(?<=[)\]\u201d%])(?=[{_CAPITAL}][{_SMALL}])|"
    # "qualityYou", "TEAMThe" and "2027We"
    rf"(?<=[{_SMALL}])(?=[{_CAPITAL}])|(?<=[{_CAPITAL}]{{2}})(?=[{_CAPITAL}][{_SMALL}])|"
    rf"(?<=\d)(?=[{_CAPITAL}][{_SMALL}])|"
    # A point in a list, or a number of years
    rf"(?<=[{_SMALL}.!?:;)])(?=[-\u2013] [{_CAPITAL}]|\* ?[{_CAPITAL}])|"
    r"(?<=[^\s\u200d\ufe0f])(?=[\u2022\u25cf\u25aa\u25e6\u2023\U0001f300-\U0001faff\u2705\u2714])|"
    rf"(?:(?<=[{_SMALL}])|(?<=[{_SMALL})][.!?:;]))(?=\d{{1,2}}(?:\+|[-\u2013]\d{{1,2}}\+?)? "
    rf"(?:[Yy]ears?|vuo\w+|år|Jahre)\b)|(?<=[{_SMALL}.!?:;)])(?=#LI-)"
)
_WORD = re.compile(r"[^\W_]{1,40}")
_HUMP = re.compile(rf"[{_CAPITAL}]+(?![{_SMALL}])|[^\W_][{_SMALL}\d]*")
_BEFORE = re.compile(r"([^\W_]{1,40}+)([^\w\s]{0,4}+)$")


def cut_apart(text: str) -> str:
    """The same text with its lines back, if it had lost them."""
    if all(len(line) < LONG for line in text.split("\n")):
        return text
    cuts = ends_in(text)
    if len(cuts) < ENOUGH:
        return text
    pieces = (text[begins:ends] for begins, ends in zip([0, *cuts], [*cuts, None], strict=True))
    return "\n".join(piece.strip() for piece in pieces)


def ends_in(text: str) -> list[int]:
    cuts: list[int] = []
    alone = set(re.findall(r"(?<!\S)[^\W_]+(?=[\s.,;:!?)]|$)", text))
    for found in _PLACES.finditer(text):
        at = found.start()
        if _ends_here(text, cuts[-1] if cuts else 0, at, alone):
            cuts.append(at)
    return cuts


def _ends_here(text: str, begins: int, at: int, alone: set[str]) -> bool:
    """Whether one line ends in front of this letter and the next one begins with it. `begins` is
    where the line does, and `alone` are the words that stand by themselves somewhere."""
    behind = _WORD.match(text, at)
    if behind is None or behind.group()[0].isdigit():
        return True  # A point in a list
    before = _BEFORE.search(text, max(begins, at - 40), at)
    if before is None:
        return False
    first, between, rest = before[1], before[2], behind.group()
    second = _HUMP.match(rest)[0]  # type: ignore[index]
    if not between and _is_a_name(first, rest, second):
        return False
    if between == "." and first[-1].isupper() and rest in _DEGREES:
        return False
    if second.lower() in _BEGINNINGS and not (first.isupper() and len(first) == len(second) == 2):
        return True
    if between and between[-1] in ".!?:;":
        return between[-1] != "." or not second.isupper() or len(second) > 3  # "Node.JS"
    known = second in alone or rest in alone or is_word(second.lower())
    if first.isdigit():
        return False
    if between:
        return known and len(second) > 3
    # "qualityBuild" and "ReactBuild" are two words, and "SmartCraft" may be anybody's name.
    whole = first[0].islower() or (first.isupper() and len(first) > 2) or skill_named(first)
    return bool(whole) and known and len(first) > 2 and len(second) > 2


def _is_a_name(first: str, rest: str, second: str) -> bool:
    """ "LinkedInOwn" has one in front, and "APIs" is more than one of them."""
    together = first + second
    return (
        re.fullmatch(r"[A-Z]{2,}s", together) is not None
        or together.lower() in _NAMES
        or any(skill_named(name) for name in (together, first + rest, f"{first} {second}"))
    )
