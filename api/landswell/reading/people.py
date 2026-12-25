"""The people an ad names for questions, with their email address and phone number.

"Lisätietoja antaa Team Manager Annika Ignatius, p. 040 123 4567", or "reach out to our recruiter
Neea Turunen (neea.turunen@example.com)". Some put a card at the end of the ad instead, with the
name, the role, the number and the address each on a line. The address for people who need help
with the form isn't one for questions about the job, so it's left out.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

from landswell.reading.blocks import Block
from landswell.sources.text import fold

MOST_CONTACTS = 4


@dataclass(frozen=True)
class Contact:
    name: str | None = None
    role: str | None = None
    email: str | None = None
    phone: str | None = None


_AT = r"\s?(?:@|\(at\)|\[at\]|\(ät\)|\(a\))\s?"
_EMAIL = re.compile(rf"(?<![\w.+-])([\w.+-]*\w){_AT}((?:[\w-]+\.)+[a-z]{{2,12}})\b", re.IGNORECASE)
_PHONE = re.compile(
    r"(?<![\w/.,-])(?:\+\s?\d{1,3}[\s.\u00a0-]?(?:\(0\)\s?)?|0)\d(?:[\s.\u00a0-]?\(?\d\)?){5,11}"
    r"(?![\w/]|[.,]\d)"
)
# "08.00-00.00"
_HOURS = re.compile(r"\d\d[.:]\d\d\s?-")
_CALLS = re.compile(
    r"\bp(?:uh)?\.|\b(?:puh|tel|tlf|tfn|phone|call|mob|cell|gsm|numero|soita|ring|telefon|kontakt|"
    r"contact|lisätietoja|tiedustelu|whatsapp)",
    re.IGNORECASE,
)
_LETTER = r"[^\W\d_]"
_CAPITAL = r"[A-ZÀ-ÖØ-ÞĀĂĄĆČĎĐĒĖĘĚĢĪĮĶĹĻĽŁŃŅŇŐŒŔŘŚŞŠŢŤŪŮŰŲŹŻŽ]"
# "AI" and "SVP" aren't names, so there's a small letter in it.
_WORD = rf"{_CAPITAL}['\u2019]?{_LETTER}?[a-zà-öø-ÿāăąćčďđēėęěģīįķĺļľłńņňőœŕřśşšţťūůűųźżž]"
_WORD += rf"(?:{_LETTER}|['\u2019])*(?:-{_CAPITAL}{_LETTER}+)?"
_GAP = "[ \u00a0]"
_BETWEEN = r"(?:van|von|de|der|den|af|di|da|la|le|del)"
# "Annika Ignatius", "Lise Bach Vestergaard", "Jan van der Berg", "Matti J. Virtanen"
_CAPITALS = re.compile(
    rf"(?<!\w){_WORD}(?:{_GAP}(?:{_BETWEEN}{_GAP})*(?:{_CAPITAL}\.{_GAP})?{_WORD})*(?!\w)"
)
_WORDS_BETWEEN = re.compile(rf"\s(?:{_BETWEEN}|{_CAPITAL}\.)$", re.IGNORECASE)
_ROLE_WORD = (
    r"(?:manager|director|lead(?:er)?|head|recruiter|partner|specialist|officer|coordinator|"
    r"president|vp|svp|evp|c[eotfip]o|ciso|professor|dean|founder|owner|advisor|consultant|"
    r"engineer|architect|developer|assistant|"
    r"\w*päällikkö|\w*johtaja|\w*rekrytoija|\w*esihenkilö|\w*esimies|\w*asiantuntija|"
    r"\w*koordinaattori|\w*vetäjä|professori|dekaani|"
    r"\w*chef|\w*ledare|rekryterare|\w*ansvarig|\w*leder|\w*leiter(?:in)?|recruiterin)"
)
_ROLE = re.compile(rf"\b{_ROLE_WORD}\b", re.IGNORECASE)
# Words with a capital letter that stand next to a name, or look like one.
_NOT_NAMES = set(
    """
    team senior junior chief talent acquisition people hiring human resources hr ta engineering
    product software data business development project sales service services customer operations
    public private sector country unit vice principal associate doctor dr research group department
    design marketing finance technical it scrum master area regional global delivery solutions
    solution cloud key account strategic digital financial general
    lisätietoja yhteystiedot yhteyshenkilö yhteyshenkilöt tiedustelut ota kysymyksiä kysyttävää
    contact contacts kontakt kontaktperson kontaktpersoner please email mail the our your we you if
    for and or more information at questions question apply send application linkedin phone tel vid
    frågor kontakta har om hör any got need have feel reach out write call ask to with in on by
    additional further recruitment recruiting process best kind regards about dear tlf puh gsm
    monday tuesday wednesday thursday friday january february march april may june july august
    september october november december
    oy oyj ab ltd inc gmbh university yliopisto finland suomi sweden denmark norway helsinki espoo
    vantaa tampere turku oulu stockholm copenhagen oslo berlin london
    """.split()  # noqa: SIM905
)
# Up to the name: "our Talent Acquisition Specialist", "SVP of Customer Operations,"
_ROLE_BEFORE = re.compile(
    rf"(?:(?:{_CAPITAL}[\w&/-]*|of|and|&|for|(?i:hiring|rekryterande|ansvarig|{_ROLE_WORD}))"
    r",?\s+){1,6}$"
)
# After it: "(Head of Professional Services)", ", Director, Talent Acquisition - tlf."
_ROLE_AFTER = re.compile(
    r"(?:\s*+\((?P<inside>[^()@\d]{3,60})\)|"
    r"[^\S\n]*+[,\n]\s*+(?P<next>[^()@\d\n\u2013\u2014|]{2,70}?)"
    r"(?=\s*(?:[-\u2013\u2014|(:\n]|[\s,]++(?:p(?:uh)?\.|(?:tel|tlf|at|via|by|on|email)\b|"
    r"sähköposti|[^\s,@]++@)|[,.]?\s*$)))",
    re.IGNORECASE,
)
# Not for questions about the job.
_FOR_OTHERS = re.compile(
    r"accommodat|accessib|disabilit|adjustment|impairment|privacy|personal data|data protection|"
    r"tietosuoja|henkilötieto|fraud|scam|phishing|impersonat|agenc(?:y|ies)\b|unsolicited|"
    r"(?:press|media|belonging|privacy|dpo|gdpr|security|legal|support)@",
    re.IGNORECASE,
)
# What stands for a name in "firstname.lastname@example.com"
_LIKE_THIS = re.compile(
    r"(?:etunimi|firstname|first|förnamn|fornavn|vorname|name)[._-](?:sukunimi|surname|lastname|last|"
    r"efternamn|etternavn|efternavn|nachname)",
    re.IGNORECASE,
)
# Finnish endings for "to someone".
_TO_SOMEONE = re.compile(r"(?:aan|ään|een|iin|oon|öön|uun|yyn|lle)$")
_SENTENCE = re.compile(
    r"(?<=[.!?])(?<!\bp\.)(?<!\bpuh\.)(?<!\btel\.)(?<!\btlf\.)(?<!\btfn\.)(?<!\bdr\.)(?<!\b[A-Z]\.)"
    r"\s+(?=[A-ZÄÖÅ+\u2022(])"
)
_SHORT = 80
# So far from the name an address can be.
_NEAR = 90
_LONGEST_SENTENCE = 3_000
# How far around a name we look for what the person does.
_AROUND = 160


def read_people(blocks: Sequence[Block]) -> list[Contact]:
    """Up to four, in the order the ad names them."""
    found: list[Contact] = []
    for piece in _pieces(blocks):
        for contact in contacts_in(piece):
            _add(found, contact)
    # A bare address is only worth something when there's nobody to write to.
    return ([each for each in found if each.name] or found)[:MOST_CONTACTS]


def _pieces(blocks: Sequence[Block]) -> Iterator[str]:
    """The sentences with an address or a number in them. Short lines in a row are cards."""
    lines: list[str] = []
    for block in [*blocks, Block("paragraph", "")]:
        if 0 < len(block.text) <= _SHORT and not block.text.endswith((".", "!", "?")):
            lines.append(block.text)
            continue
        yield from _cards(lines)
        lines = []
        yield from filter(_reaches, _SENTENCE.split(block.text))


def _cards(lines: Sequence[str]) -> Iterator[str]:
    """What stands under a name belongs to that person, up to the next name."""
    card: list[str] = []
    for line in lines:
        if any(True for _ in names_in(line)):
            if _reaches("\n".join(card)):
                yield "\n".join(card)
            card = []
        card.append(line)
    if _reaches("\n".join(card)):
        yield "\n".join(card)


def _reaches(text: str) -> bool:
    return bool(_EMAIL.search(text) or _PHONE.search(text))


@dataclass(frozen=True)
class Name:
    text: str
    start: int
    end: int


def names_in(text: str) -> Iterator[Name]:
    """Two to four words with capital letters in a row, without the roles and other words."""
    for run in _CAPITALS.finditer(text):
        start: int | None = None
        end = 0
        for word in [*re.finditer(r"\S+", run[0]), None]:
            if word and not _is_other(word[0]):
                start = word.start() if start is None else start
                end = word.end()
                continue
            if start is not None:
                name = _WORDS_BETWEEN.sub("", run[0][start:end])
                if 2 <= len(name.split()) <= 4:
                    yield Name(name, run.start() + start, run.start() + start + len(name))
            start = None


def _is_other(word: str) -> bool:
    return word.lower() in _NOT_NAMES or _ROLE.fullmatch(word) is not None


def contacts_in(text: str) -> Iterator[Contact]:
    if len(text) > _LONGEST_SENTENCE or _FOR_OTHERS.search(text):
        return
    names = list(names_in(text))
    for match in _EMAIL.finditer(text):
        local, domain = match[1], match[2].lower()
        if _LIKE_THIS.fullmatch(local):
            name = _nearest(names, match.start(), match.end())
            if name is None or _TO_SOMEONE.search(name.text):
                continue
            words = [fold(word).replace(" ", "") for word in name.text.split()]
            yield _contact(text, name, name.text, email=f"{words[0]}.{words[-1]}@{domain}")
            continue
        email = f"{local}@{domain}"
        if whose := next((each for each in names if _spelled_like(each.text, local)), None):
            yield _contact(text, whose, _spelled_like(whose.text, local), email=email)
            continue
        name = _nearest(names, match.start(), match.end())
        # "julia.oksa@" isn't the address of someone else who is named there.
        if name and not re.fullmatch(r"[a-z]{2,}\.[a-z]{2,}", local.lower()):
            yield _contact(text, name, name.text, email=email)
        else:
            yield Contact(email=email)
    for match in _PHONE.finditer(text):
        if _HOURS.match(match[0]):
            continue
        name = _nearest(names, match.start(), match.end())
        phone = " ".join(match[0].split())
        phone = phone if phone.count("(") == phone.count(")") else phone.rstrip(")")
        if name:
            yield _contact(text, name, _nominative(name.text, text), phone=phone)
        elif _CALLS.search(text[max(0, match.start() - 40) : match.start()]):
            yield Contact(phone=phone)


def _nearest(names: Sequence[Name], start: int, end: int) -> Name | None:
    """The last name before an address, or the first one right after it."""
    before = [name for name in names if name.end <= start and start - name.end <= _NEAR]
    after = [name for name in names if 0 <= name.start - end <= 30]
    return before[-1] if before else after[0] if after else None


def _spelled_like(name: str, local: str) -> str | None:
    """The name behind an address such as "maki.liisa" or "liisa.maki", as the ad spells it.
    Finnish changes the end of a name ("Liisa Mäkeen"), and there the address knows better."""
    parts = [part for part in re.split(r"[._+-]", local.lower()) if part]
    words = name.split()
    if len(parts) == 1:
        folded = [fold(word).replace(" ", "") for word in words]
        first, last = folded[0], folded[-1]
        likely = {first + last, last + first, first[:1] + last, last + first[:1], first + last[:1]}
        return name if parts[0] in likely else None
    if len(parts) != 2 or len(words) < 2:
        return None
    for first, last in (parts, reversed(parts)):
        spelled = [_as_address(words[0], first), _as_address(words[-1], last)]
        if all(spelled):
            return " ".join([str(spelled[0]), *words[1:-1], str(spelled[1])])
    return None


def _as_address(word: str, part: str) -> str | None:
    """ "Mäkeen" and "maki" make "Mäki", and "Turuseen" and "turunen" make "Turunen"."""
    folded = [fold(letter) for letter in word]
    if "".join(folded) == part:
        return word
    same = 0
    while same < min(len(word), len(part)) and folded[same] == part[same]:
        same += 1
    if same < 2 or same < len(part) - 3 or len(word) - same > 5:
        return None
    return word[:same] + part[same:] if _TO_SOMEONE.search(word) else None


def _nominative(name: str, text: str) -> str:
    """The name as an address in the same text has it, if there's one."""
    for match in _EMAIL.finditer(text):
        if spelled := _spelled_like(name, match[1]):
            return spelled
    return name


def _contact(
    text: str,
    name: Name,
    spelled: str | None,
    *,
    email: str | None = None,
    phone: str | None = None,
) -> Contact:
    return Contact(spelled or name.text, role_of(text, name), email, phone)


def role_of(text: str, name: Name) -> str | None:
    """What they do, from right before the name or right after it."""
    if after := _ROLE_AFTER.match(text[name.end : name.end + _AROUND]):
        said = " ".join((after["inside"] or after["next"]).split()).strip(" ,.")
        said = said.removeprefix("our ").removeprefix("the ")
        first = said.split()[0]
        if _ROLE.search(said) and (first[0].isupper() or _ROLE.fullmatch(first)):
            return said
    before = _ROLE_BEFORE.search(text[max(0, name.start - _AROUND) : name.start])
    if before is None or not _ROLE.search(before[0]):
        return None
    words = before[0].strip(" ,\n").split()
    while words and words[0].lower().strip(",") in _NO_ROLE_STARTS:
        words.pop(0)
    said = " ".join(words)
    return f"{said[0].upper()}{said[1:]}" if said else None


_NO_ROLE_STARTS = {
    *("our", "the", "your", "contact", "please", "by", "to", "for", "and", "of", "lisätietoja"),
    *("ota", "kontakta", "with", "at", "if", "more", "information", "or", "tai"),
}


def _add(found: list[Contact], contact: Contact) -> None:
    """Two lines about the same person make one contact."""
    for index, other in enumerate(found):
        if (contact.email and contact.email == other.email) or (
            contact.name and contact.name == other.name
        ):
            found[index] = replace(
                other,
                name=other.name or contact.name,
                role=other.role or contact.role,
                email=other.email or contact.email,
                phone=other.phone or contact.phone,
            )
            return
    found.append(contact)
