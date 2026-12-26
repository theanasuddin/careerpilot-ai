"""Someone's own words in LaTeX: every character stands for itself, and none is a command."""

import re
import unicodedata
from urllib.parse import quote

# What means something else in LaTeX.
_COMMANDS = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#",
    "%": r"\%", "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}",
    "`": r"\char0{}", "|": r"\textbar{}",
}  # fmt: skip
# What the typefaces have beside the letters.
_SIGNS = {
    "\u00a0": "~", "\u2009": r"\,", "\u202f": r"\,", "\u2007": "~", "\u2011": r"\mbox{-}",
    "\u2010": "-", "\u2012": "--", "\u2013": "--", "\u2014": "---", "\u2212": r"\textminus{}",
    "\u2018": r"\textquoteleft{}", "\u2019": r"\textquoteright{}", "\u201a": r"\quotesinglbase{}",
    "\u201c": r"\textquotedblleft{}", "\u201d": r"\textquotedblright{}",
    "\u201e": r"\quotedblbase{}", "\u00ab": r"\guillemetleft{}", "\u00bb": r"\guillemetright{}",
    "\u2039": r"\guilsinglleft{}", "\u203a": r"\guilsinglright{}", "\u2026": r"\cvmade{2026}{...}",
    "\u2022": r"\textbullet{}", "\u00b7": r"\textperiodcentered{}", "\u20ac": r"\texteuro{}",
    "\u00a3": r"\textsterling{}", "\u00a5": r"\textyen{}", "\u00a7": r"\S{}", "\u00b6": r"\P{}",
    "\u00a9": r"\textcopyright{}", "\u00ae": r"\textregistered{}", "\u2122": r"\texttrademark{}",
    "\u00b0": r"\textdegree{}", "\u00b1": r"\textpm{}", "\u00d7": r"\texttimes{}",
    "\u00f7": r"\textdiv{}", "\u00b9": r"\textonesuperior{}", "\u00b2": r"\texttwosuperior{}",
    "\u00b3": r"\textthreesuperior{}", "\u00b5": r"\textmu{}", "\u03bc": r"\textmu{}",
    "\u00bd": r"\textonehalf{}", "\u00bc": r"\textonequarter{}", "\u00be": r"\textthreequarters{}",
    "\u2030": r"\textperthousand{}", "\u02bc": r"\textquoteright{}",
    "\u1e9e": r"\cvmade{1E9E}{\SS}", "\u0110": r"\cvmade{0110}{\DJ}",
    "\u2020": r"\textdagger{}", "\u00a1": r"\textexclamdown{}",
    "\u00bf": r"\textquestiondown{}", "\u2264": r"\cvsign{20}", "\u2265": r"\cvsign{21}",
    "\u2248": r"\cvsign{25}", "\u221e": r"\cvsign{49}", "\u2192": r"\cvsign{33}",
    "\u2190": r"\cvsign{32}", "\u2194": r"\cvsign{36}", "\u21d2": r"\cvsign{41}",
}  # fmt: skip
# The other letters that LaTeX's T1 typefaces have. The rest of Latin is put together from
# a letter and its accents.
_LETTERS = frozenset(
    "ĂăĄąĆćČčĎďĐđĘęĚěĞğĲĳİıĹĺĽľŁłŃńŇňŊŋŐőŒœŔŕŘřŚśŞşŠšŢţŤťŮůŰűŸŹźŻżŽž"
    + "".join(chr(code) for code in range(0xC0, 0x100) if code not in (0xD7, 0xF7))
)
_ACCENTS = {
    "\u0300": r"\`", "\u0301": r"\'", "\u0302": r"\^", "\u0303": r"\~", "\u0304": r"\=",
    "\u0306": r"\u", "\u0307": r"\.", "\u0308": r"\"", "\u030a": r"\r", "\u030b": r"\H",
    "\u030c": r"\v", "\u0323": r"\d", "\u0326": r"\textcommabelow", "\u0327": r"\c",
    "\u0328": r"\k", "\u0331": r"\b",
}  # fmt: skip
# Every character that LaTeX can set, for finding the files it needs for them.
EVERY_SIGN = "".join(
    [*map(chr, range(33, 127)), *sorted(_LETTERS), *(sign for sign in _SIGNS if sign.isprintable())]
)
# Two of these in a row would become another character.
_PAIRS = re.compile(r"(?<=-)(?=-)|(?<=,)(?=,)|(?<=<)(?=<)|(?<=>)(?=>)")
# They only matter to a screen: joiners, marks of direction, variants of emoji.
_UNSEEN = re.compile("[\u00ad\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff]")
_LONG_WORD = re.compile(r"\S{30,}")
# "I", "a" and numbers stay with the next word, so that no line ends in one: "40 seconds", "5 %",
# "\u20ac 500". And a short word at the end doesn't stand in a line of its own.
_WITH_THE_NEXT = re.compile(
    r"(?<![^\s(])([IAa]|\d[\d.,]*|[\u20ac$\u00a3]) "
    r"((?:[^\W\d_]|[%\u20ac$\u00a3]|(?<=[\u20ac$\u00a3] )\d)\S{0,20})(?!\S)"
)
_LAST = re.compile(r" (\S{1,8})$")
_UNIT = re.compile(
    r"(?<=\d) (?=[%\u20ac$\u00a3]|(?:[kMGT]?B|[km]?m|[mk]?s|h|min|[kMG]?Wh?|kg|GHz|fps|am|pm)\b)|"
    r"(?<=[\u20ac$\u00a3]) (?=\d)"
)
# "+358 40 123 4567" and "1 200 000" stay in one piece.
_IN_GROUPS = re.compile(r"(?<!\S)(?:\(?\+?\d+\)?[ -]){2,12}\d{2,}(?!\w)")


def latex(text: str) -> str:
    """Text for a paragraph, in one line. What no typeface has is left out."""
    text = curly(re.sub(r"[ \t\r\n\f\v]+", " ", _plain(text)).strip(" "))
    text = _LAST.sub("\u00a0\\1", _WITH_THE_NEXT.sub("\\1\u00a0\\2", text))
    text = _IN_GROUPS.sub(lambda number: number[0].replace(" ", "\u00a0"), text)
    words = re.split(r"( )", text)
    return "".join(_with_breaks(word) if _LONG_WORD.match(word) else _word(word) for word in words)


def with_its_unit(text: str) -> str:
    """A number and its unit on the same line, for files that people's own programs lay out. Only
    where it matters: a search for "5 years" doesn't find a space that no line can end at."""
    return _UNIT.sub("\u00a0", text)


def unprintable(text: str) -> list[str]:
    """The characters that LaTeX leaves out or only comes close to, each once."""
    return list(dict.fromkeys(sign for sign in _plain(text) if _one(sign)[1]))


def link(address: str, text: str) -> str:
    return rf"\href{{{_address(address)}}}{{{latex(text)}}}"


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", _UNSEEN.sub("", text))


def curly(text: str) -> str:
    """Quotation marks the way books have them."""
    text = re.sub(r'(^|[\s(\[/\u2013\u2014-])"', "\\1\u201c", text)
    return text.replace('"', "\u201d")


def _word(word: str) -> str:
    return "".join(_one(sign)[0] for sign in _PAIRS.sub("\0", word))


def _with_breaks(word: str) -> str:
    """A web address or the like may go on in the next line after any sign, and a very long
    row of letters now and then."""
    pieces = re.findall(r"[^\W_]{1,24}[\W_]*|[\W_]+", word)
    return r"\allowbreak{}".join(map(_word, pieces))


def _one(sign: str) -> tuple[str, bool]:
    """The LaTeX for a character, and whether it isn't quite what was meant."""
    if sign == "\0":
        return "{}", False
    if sign in _COMMANDS:
        return _COMMANDS[sign], False
    if sign in _SIGNS:
        return _SIGNS[sign], False
    if " " <= sign <= "~" or sign in _LETTERS:
        return sign, False
    if sign.isspace():
        return " ", False
    letter, *marks = unicodedata.normalize("NFD", sign)
    if letter.isascii() and letter.isalpha() and marks:
        known = [_ACCENTS[mark] for mark in marks if mark in _ACCENTS]
        made = letter
        for accent in known:
            made = f"{accent}{{{made}}}"
        if len(known) == len(marks):
            return rf"\cvmade{{{ord(sign):04X}}}{{{made}}}", False
        return made, True
    alike = unicodedata.normalize("NFKC", sign)
    if alike != sign and all(_one(part)[1] is False for part in alike):
        return "".join(_one(part)[0] for part in alike), False
    return "", True


def _address(address: str) -> str:
    kept = quote(address, safe="%/:=&?~#+!$,;'@()*[]")
    return re.sub(r"([%#&])", r"\\\1", kept).replace("~", r"\string~")
