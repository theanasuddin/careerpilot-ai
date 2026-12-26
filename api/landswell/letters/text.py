"""A letter or an answer as plain text, taken apart into lines and sentences.

People edit the whole text in one box, so nothing here depends on how it was written. The
greeting and the lines at the end are told apart from the rest, because there's nothing in
them to check.
"""

import re
from dataclasses import dataclass
from typing import Literal

from landswell.sources.text import fold

LineKind = Literal["greeting", "text", "closing"]

_GREETING = re.compile(
    r"^(?:dear|hi|hello|hey|good (?:morning|day|afternoon)|to whom|"
    r"hei|moi|hyvä|arvoisa|hej|bästa|hallo|liebe[rs]?|sehr geehrte[rs]?)\b[^.?]{0,80}$",
    re.I,
)
_CLOSING = re.compile(
    r"^(?:(?:with )?(?:kind|best|warm|warmest|many|all the)?\s*(?:regards|wishes|thanks|best)|"
    r"(?:yours )?(?:sincerely|truly|faithfully)(?: yours)?|cheers|thank you|"
    r"(?:ystävällisin |parhain )?terveisin|ystävällisesti|"
    r"(?:med )?(?:vänlig |vänliga |bästa )?hälsning(?:ar)?|"
    r"(?:mit freundlichen|freundliche|viele|beste|herzliche) grüßen?)[,.!]?$",
    re.I,
)
MAX_CLOSING_LINES = 5
# A full stop after these doesn't end a sentence, and neither does the one in "J. Lind".
_ABBREVIATED = re.compile(
    # With their capitals, because "It takes 300 ms." is a whole sentence.
    r"\b(?:e\.g|i\.e|etc|approx|incl|vs|b\.sc|m\.sc|ph\.d|(?-i:Dr|Mr|Mrs|Ms|Prof|St|No|[A-Z]))\.$",
    re.I,
)
_QUOTE = r"\"'\u201c\u201d\u2018\u2019"
_SENTENCE_END = re.compile(
    rf"(?<![.!?])[.!?]++[){_QUOTE}]*+\s++(?=[({_QUOTE}]?[A-Z\u00c0-\u00de\d])"
)
_WORD = re.compile(r"\w+(?:[-'\u2019./+#&]+\w+)*[+#]*")

# "Oy Kuura Ab" has one at each end, and "Kuura Oy Ab" two in a row.
_LEGAL_FORM = re.compile(
    r"(?:[,.]?(?<!\s)\s++(?:oyj?|abp?|as|a/s|asa|aps|o\u00fc|gmbh(?: & co\.? kg)?|ag|se|ltd|"
    r"limited|inc|llc|plc|corp|[bn]\.?v|s\.?a|s\.?p\.?a|s\.?r\.?l|pty|group)\b\.?+){1,4}+$|"
    r"^oy\s++(?=\S)",
    re.I,
)
_LINE_OF_WORK = re.compile(
    r"(?:(?<!\s)\s++(?:ai|analytics|bank|consulting|digital|energy|entertainment|finland|games|"
    r"global|health|interactive|international|labs?|networks?|payments|retail|robotics|security|services|"
    r"software|solutions|space|studios?|systems|tech|technology|technologies|&|and)){1,8}$",
    re.I,
)
# Too common to be a company's name on their own: "Nordic Solutions" isn't Nordic.
_SAY_LITTLE = {
    "baltic", "best", "cloud", "data", "digital", "european", "finnish", "first", "global",
    "helsinki", "new", "nordic", "north", "northern", "open", "smart", "the",
}  # fmt: skip


@dataclass(frozen=True)
class TextLine:
    kind: LineKind
    sentences: tuple[str, ...]
    # Whether an empty line comes before it, as between two paragraphs.
    gap: bool


def lines_of(text: str) -> list[TextLine]:
    """Every line that has something on it, the way it's laid out."""
    raw: list[tuple[str, bool]] = []
    gap = False
    for line in text.splitlines():
        if line.strip():
            raw.append((line.strip(), gap and bool(raw)))
            gap = False
        else:
            gap = True
    closing = _closing_from([line for line, _ in raw])
    lines: list[TextLine] = []
    for index, (line, spaced) in enumerate(raw):
        kind: LineKind = "text"
        if index >= closing:
            kind = "closing"
        elif index == 0 and _GREETING.match(line):
            kind = "greeting"
        lines.append(TextLine(kind, (line,) if kind != "text" else sentences_of(line), spaced))
    return lines


def _closing_from(lines: list[str]) -> int:
    """Where "Kind regards" and the name begin. The number of lines when there's no such thing."""
    for index in range(len(lines) - 1, max(len(lines) - 1 - MAX_CLOSING_LINES, 0), -1):
        if _CLOSING.match(lines[index]):
            return index
    return len(lines)


def sentences_of(line: str) -> tuple[str, ...]:
    """The sentences of a line, each exactly as it stands there."""
    found: list[str] = []
    start = 0
    for end in _SENTENCE_END.finditer(line):
        sentence = line[start : end.end()].strip()
        if _ABBREVIATED.search(sentence):
            continue
        found.append(sentence)
        start = end.end()
    if rest := line[start:].strip():
        found.append(rest)
    return tuple(found)


_DONE = (
    r"(?:been|built|cut|done|got|had|held|kept|led|made|moved|run|seen|set|spent|taken|taught|"
    r"used|worked|written|\w{3,}ed)"
)
_SHORTER: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(words), say)
    for words, say in (
        (r"\b([Cc])an ?not\b", r"\1an't"),
        (r"\b([Ww])ill not\b", r"\1on't"),
        (r"\b((?:[Hh]a(?:ve|s|d)|[Dd](?:o|oes|id)|[Ii]s|[Aa]re|[Ww](?:as|ere|ould)|"
         r"[Cc]ould|[Ss]hould)) not\b", r"\1n't"),
        (rf"\b(I|[Yy]ou|[Ww]e|[Tt]hey) have(?= (?:\w+ly |also |already |just |never )?{_DONE}\b)",
         r"\1've"),
        (r"\b(I|[Yy]ou|[Ww]e|[Tt]hey) would(?= \w)", r"\1'd"),
    )
)  # fmt: skip
_AM_IS_ARE = re.compile(
    r"\b(?:(I) am|([Yy]ou|[Ww]e|[Tt]hey) are|([Ii]t|[Tt]hat|[Ww]hat|[Tt]here) is)(?= \w)"
)
# Nobody says "how hard it's to use".
_LONG_AFTER = re.compile(r"\b(?:how|where|who|what|than|as)(?: \w+)? $", re.IGNORECASE)


def contracted(sentence: str) -> str:
    """ "I haven't used it yet", where a model wrote "I have not used it yet"."""

    def shorter(found: re.Match[str]) -> str:
        if _LONG_AFTER.search(sentence[: found.start()]):
            return found[0]
        who, ending = next(
            (who, how) for who, how in zip(found.groups(), "mrs", strict=True) if who
        )
        return f"{who}'{'re' if ending == 'r' else ending}"

    for words, say in _SHORTER:
        sentence = words.sub(say, sentence)
    return _AM_IS_ARE.sub(shorter, sentence)


_HAD = r"(?:been|become|got|gone|had|made|taken)"
_WRITTEN_OUT: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(words.replace("'", "['\u2019]")), say)
    for words, say in (
        (r"\b([Cc])an't\b", r"\1annot"),
        (r"\b([Ww])on't\b", r"\1ill not"),
        (r"\b(\w+)n't\b", r"\1 not"),
        (r"\bI'm\b", "I am"),
        (r"\b([Ll])et's\b", r"\1et us"),
        (r"\b(\w+)'re\b", r"\1 are"),
        (r"\b(\w+)'ll\b", r"\1 will"),
        (r"\b(\w+)'ve\b", r"\1 have"),
        (r"\b(I|[Yy]ou|[Ww]e|[Tt]hey|[Hh]e|[Ss]he|[Ii]t)'d"
         rf"(?= (?:\w+ly |already |just |never )?{_DONE}\b)", r"\1 had"),
        (r"\b(\w+)'d\b", r"\1 would"),
        (rf"\b([Ii]t|[Tt]hat|[Ww]hat|[Tt]here|[Hh]e|[Ss]he|[Ww]ho)'s(?= {_HAD}\b)", r"\1 has"),
        (r"\b([Ii]t|[Tt]hat|[Ww]hat|[Tt]here|[Hh]e|[Ss]he|[Ww]ho|[Hh]ere|[Ww]here|[Hh]ow)'s\b",
         r"\1 is"),
    )
)  # fmt: skip


def written_out(sentence: str) -> str:
    """ "I have not used it yet", where someone said "I haven't used it yet"."""
    for words, say in _WRITTEN_OUT:
        sentence = words.sub(say, sentence)
    return sentence


# "The connections to the harbours own systems", where the apostrophe is missing.
_THEIR_OWN = re.compile(
    r"\b((?:to|with|of|for|in|on|from|by|at|into|through) (?:the|your|our|my|their|its) "
    r"(?:\w+ )?\w+[^\Ws]s) (?=own (?!(?:an?|the|one|two|some|many|no|their|its|my|your|our)\b)\w)"
)
# "Since August 2024 I built" goes on until today, so it's "I've built".
_SINCE = re.compile(
    r"\b([Ss]ince (?:[A-Z]\w+ )?(?:19|20)\d\d,? I) (also |mostly |mainly )?"
    r"(was|did|gave|had|ran|saw|took|wrote|been|built|cut|held|kept|led|made|run|set|spent|taught|"
    r"\w{3,}ed)\b"
)
_SINCE_THEN = {
    "was": "been", "did": "done", "gave": "given", "ran": "run", "saw": "seen", "took": "taken",
    "wrote": "written",
}  # fmt: skip


def in_good_english(sentence: str) -> str:
    """With two mistakes put right that models make."""
    sentence = _THEIR_OWN.sub(r"\1' ", sentence)
    return _SINCE.sub(
        lambda said: f"{said[1]}'ve {said[2] or ''}{_SINCE_THEN.get(said[3], said[3])}", sentence
    )


_NEW_THOUGHT = re.compile(
    r"(?:,? (?P<word>and|but|so)|;) (?=(?:I|we|you|it|they|that|this)(?:'\w+)? \w)"
)
# Half a sentence needs this many words to stand on its own.
_ENOUGH = 5


def halved(sentence: str, most: int) -> list[str]:
    """A sentence with more words than `most` as two, where the second thought begins."""
    if words_in(sentence) <= most:
        return [sentence]
    cuts = [
        (abs(words_in(before) - words_in(after)), before, found["word"] or "", after)
        for found in _NEW_THOUGHT.finditer(sentence)
        if words_in(before := sentence[: found.start()]) >= _ENOUGH
        and words_in(after := sentence[found.end() :]) >= _ENOUGH
    ]
    if not cuts:
        return [sentence]
    _, before, word, after = min(cuts)
    after = after if word in ("and", "") else f"{word} {after}"
    return [f"{before.rstrip(' ,;')}.", f"{after[0].upper()}{after[1:]}"]


def words_in(text: str) -> int:
    return len(_WORD.findall(text))


def as_people_say(company: str) -> str:
    """Nobody tells a colleague about their work at Havu Oy."""
    return _LEGAL_FORM.sub("", company.strip())


def names_of(company: str) -> list[str]:
    """What a letter calls a company, the longest first: "Tulva Payments Oy" is also Tulva
    Payments, and Tulva."""
    full, short = company.strip(), as_people_say(company)
    first = _LINE_OF_WORK.sub("", short)
    names = [full, short, first if fold(first) not in _SAY_LITTLE else short]
    return list(dict.fromkeys(name for name in names if len(name) > 1))
