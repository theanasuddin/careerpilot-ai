"""Splitting a cleaned ad into headings, paragraphs and list items, then into sections.

Nearly every ad follows the same plan: what the company is, what you'd do, what they ask
for, what would be a bonus, what you get. The headings say which is which, so a line under
"What you bring" counts as a requirement and one under "Bonus points" doesn't.
"""

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Literal

from landswell.sources.text import fold

BlockKind = Literal["heading", "paragraph", "item"]
SectionKind = Literal["must", "nice", "duties", "stack", "other"]

# Longer than this and it's a sentence in bold, not a heading, unless it ends in a colon.
MAX_HEADING = 80
MAX_HEADING_WITH_COLON = 130
# The level of a heading that is only a bold paragraph: below every real heading.
BOLD_LEVEL = 7

_BLOCK_TAGS = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "tr"}
_LINE_TAGS = {"br", "ul", "ol", "table", "hr", "td", "th"}
_BOLD_TAGS = {"strong", "b"}
_EMOJI = r"[\u2190-\u21ff\u2300-\u27bf\u2b00-\u2bff\U0001f000-\U0001faff]\ufe0f?\u200d?"
# Typed bullets and leading emoji, for ads that write their lists as plain paragraphs.
_BULLET = re.compile(rf"^\s*(?:[-*•●▪◦‣·\u2013\u2014]|{_EMOJI})+\s+")


@dataclass(frozen=True)
class Block:
    kind: BlockKind
    text: str
    level: int = 0  # Headings only: 1 is the largest.


@dataclass
class Section:
    kind: SectionKind
    heading: str
    level: int
    blocks: list[Block] = field(default_factory=list)


class _BlockParser(HTMLParser):
    """Turns HTML into blocks. A short paragraph that is bold throughout is a heading."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self._text: list[str] = []
        self._plain = False  # This line has text outside bold.
        self._bold = 0
        self._heading_level = 0
        self._item_depth = 0

    def _flush(self) -> None:
        text = " ".join("".join(self._text).replace("\xa0", " ").split())
        self._text = []
        plain, self._plain = self._plain, False
        if not text:
            return
        bare = _BULLET.sub("", text)
        bulleted = bare != text
        if not re.search(r"\w", bare):
            return  # A row of dashes or a lone emoji.
        longest = MAX_HEADING_WITH_COLON if bare.endswith(":") else MAX_HEADING
        sentence = len(bare) > 50 and bare.endswith((".", "!"))
        bold_line = not plain and not self._item_depth
        if (self._heading_level or bold_line) and len(bare) <= longest and not sentence:
            self.blocks.append(Block("heading", bare, self._heading_level or BOLD_LEVEL))
            return
        is_item = bool(self._item_depth) or bulleted
        self.blocks.append(Block("item" if is_item else "paragraph", bare))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS or tag in _LINE_TAGS:
            self._flush()
        if tag in _BOLD_TAGS:
            self._bold += 1
        elif re.fullmatch(r"h[1-6]", tag):
            self._heading_level = int(tag[1])
        elif tag == "li":
            self._item_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in _BLOCK_TAGS or tag in _LINE_TAGS:
            self._flush()
        if tag in _BOLD_TAGS:
            self._bold = max(0, self._bold - 1)
        elif re.fullmatch(r"h[1-6]", tag):
            self._heading_level = 0
        elif tag == "li":
            self._item_depth = max(0, self._item_depth - 1)

    def handle_data(self, data: str) -> None:
        self._text.append(data)
        # A colon after the bold part still leaves a heading a heading.
        if not self._bold and re.search(r"\w", data):
            self._plain = True

    def close(self) -> None:
        super().close()
        self._flush()


def parse_blocks(html: str) -> list[Block]:
    parser = _BlockParser()
    parser.feed(html)
    parser.close()
    return parser.blocks


# Matched against folded headings: lowercase, no accents, no punctuation. English first,
# then the other languages our boards use, the Nordic ones and German most of all.
# `classify_heading` tries the patterns in the order below.
_NOT_REQUIREMENTS = re.compile(
    r"not (?:be )?a (?:good|great|right) fit|not for$|you are not your|come as you are|"
    r"hear from you(?! if)|not sure|what you (?:can )?expect from|excited about this opportunity|"
    # "Kehitä osaamistasi" is an offer.
    r"(?:kehit|laajen|syven|kasvat)\w* osaamis"
)
_NICE = re.compile(
    r"(?:nice|good|great|cool|lovely) (?:to haves?|if)\b|\bbonus\b|\bpreferred\b|\bplus(?:es)?\b|"
    r"would be (?:great|nice|an? )|also (?:appreciate|bring|value|like|love)|\bdesirable\b|"
    r"\badvantage(?:s|ous)?\b|even (?:better|happier)|extra (?:credit|points)|\bideally\b|"
    r"stand out|\boptional|additional (?:optional )?skills|added value|"
    r"not (?:strictly |absolutely )?(?:required|needed|necessary|mandatory|essential|a must)\b|"
    r"\b(?:doesn|won|wouldn|can) t hurt\b|\bif you also\b|"
    r"strong signals?$|signals? of (?:\w+ )?fit|^(?:also )?(?:useful|helpful|welcomed?(?! to))\b|"
    r"\bvaluable\b|\bwe (?:also )?appreciate\b|"
    r"\beduksi\b|\bplussaa\b|arvostamme|\bhyody(?:ksi|lli)|\bmeriterande\b|\bfordel\b|"
    r"von vorteil|wunschenswert"
)
_MUST_PHRASES = re.compile(
    r"looking for|we look for|must haves?\b|\brequirements?\b|qualifications?\b|\brequired\b|"
    r"(?:good|great|right|strong|perfect) (?:fit|match)|might be a (?:good )?fit|our person|"
    r"right at home|ideal candidate|consider you|expect you to|(?:humble|our) expectations|"
    r"what we expect|^we expect|^you need|wish for you|sounds like you|hear from you if|"
    r"hop(?:e|ing) (?:for|you (?:have|bring|are|recogni[sz]e))|recogni[sz]e yourself|"
    r"you (?:re|are) someone (?:who|with)|candidates? should|\bif you (?:have|are|can|know)$|"
    r"^essentials?$|non negotiable|"
    r"who you are|is this you|help(?:s)? you (?:to )?(?:thrive|succeed|be successful)|"
    r"thrive in|success factors|"
    r"who are you|excited about you|(?:strong|successful) candidate|^the successful\b|"
    r"\bdesired\b|do we expect|can you contribute|"
    r"odotamme|toivomme|etsimme|edellyt|vaatimukset|osaamis|sinulla on|sina olet|oletko|"
    r"tuot mukanasi|sopisitko|sovitko|tunnistatko|\bmenesty|\bonnistut|"
    r"kanner du igen|vem ar du|vem vi tror|vi tror att du|ar du nagon som|om dig|vi soker|"
    r"\bkrav\b|kvalifika|din profil|\bdu har|forvantar vi oss|egenskaper|"
    r"vi soger|soger vi|leder vi efter|hvem er du|forestiller os|vi forventer|"
    r"\bdin[ae]? kompeten[cs]er|dein profil|ihr profil|bringst|mitbring|"
    r"anforderungen|erwartungen|wir suchen|ton profil|votre profil|wie zoeken|jouw profiel|"
    r"nous recherchons|buscamos|jou zoeken|cerchiamo|ocekujemo|trazimo|ocekavani|varunk toled"
)
_STACK = re.compile(
    r"tech(?:nology|nical)? stack|our stack|^technologies|tools (?:we|that|you)|technologies we|"
    r"our toolset|teknologiat|tekniikat"
)
_OTHER = re.compile(
    r"\bbenefits?\b|\bperks?\b|we (?:can )?offer|offers\b|^why\b|in it for you|^about us\b|"
    r"^who (?:we are|are we)|\bour (?:values|culture|commitment|story|mission|offer|office|process|"
    r"studio)\b|equal opportunit|diversity|inclusion|compensation|salary|remuneration|\bapply\b|"
    r"application|hiring process|recruitment process|interview|how we (?:hire|work)|next steps|"
    r"(?:recruitment|recruiting|hiring|candidate|employee) experience|"
    r"\binterested\b|ready to|^join|welcome to|additional information|privacy|how we support|"
    r"how .* supports?|what you ll get|what you get|you ll love|might love|life at|working at|"
    r"what we have to offer|relocation|"
    r"tarjoamme|kiinnostuitko|kiinnostuitko|hakuprosessi|\bhae\b|^miksi|vi erbjuder|intresserad|"
    r"ansok|processen|vilka ar vi|vi tilbyder|ansogning|wir bieten|bewerbung|nachste schritte"
)
_MUST = re.compile(
    r"about you\b|(?<!impact )you (?:ll |will |should )?bring\b|bring to the|what makes you|"
    r"what you (?:ll |will )?(?:have|need)|^you have|you (?:ll|will) need|you should have|"
    r"you (?:might|may) be|your (?:profile|background|skills|experience|toolkit)|\bskills\b|"
    r"^(?:core |your |relevant )?experience|^(?:core|relevant|required) .*\bexperience$|"
    r"\bexpertise$|proficienc|"
    r"experience in some of these|^background|^education|^languages?$|to succeed|"
    r"succeed in this|what it takes|competenc|important traits|we value|this is you|^are you|"
    r"^you are|"
    r"when you have|^we need|what we need"
)
_DUTIES = re.compile(
    r"what (?:will )?you (?:ll |will )?(?:actually )?(?:do|be|own|work|focus|build|lead|make)|"
    r"will you (?:do|be)|you (?:ll|will)\b|responsibilit|\brole\b|day to day|your day|\bposition\b|"
    r"\bthe (?:job|work|opportunity|team|challenge|impact)\b|\btasks?\b|\bduties\b|your impact|"
    r"your mission|success looks|outcomes|entails|^overview|where you come in|your first|"
    r"problems you|tehtava|roolis?|roolin|tyonkuva|paaset|\btekee\b|tulet tekemaan|"
    r"mita (?:sina )?(?:teet|tekisit)|\btyosi\b|vastuual|arbetsuppgifter|rollen|"
    r"din roll|en dag|uppdrag|opgaver|jobbet|aufgaben|deine rolle|erwartet|missions?\b|missie|"
    r"odgovornosti|raditi|feladat"
)
_ORDER: tuple[tuple[re.Pattern[str], SectionKind], ...] = (
    (_NOT_REQUIREMENTS, "other"),
    (_NICE, "nice"),
    (_MUST_PHRASES, "must"),
    (_STACK, "stack"),
    (_OTHER, "other"),
    (_MUST, "must"),
    (_DUTIES, "duties"),
)


# "Reports to: Head of Data", "Workplace model: Hybrid", "Sijainti: Tampere"
_FACT = re.compile(
    r"\A\W*+(?:(?:"
    r"(?:(?:direct(?:ly)?|dotted line) )?report(?:s|ing)?(?: line| to)?|(?:line |hiring )?manager|"
    r"department|division|business (?:unit|area)|(?:job |official )?title|role|position|"
    r"(?:work(?:place|ing)?|office|employment|contract|job) (?:model|type|form|mode|arrangement|"
    r"family|level|location|hours|time|percentage|id)|(?:type|form) of (?:contract|employment)|"
    r"locations?|workplace|based in|office|employment|contract|duration|seniority|level|"
    r"start(?:ing)?(?: date)?|salary(?: range)?|compensation|pay(?: range)?|working languages?|"
    r"workload|pensum|travel|deadline|apply by|(?:job|req(?:uisition)?|reference) (?:id|number|no)|"
    r"important(?: note)?|note|"
    r"sijainti|osasto|esihenkilö|työsuhde|työn muoto|palkka|aloitus|"
    r"plats|ort|avdelning|chef|anställning(?:sform)?|lön|omfattning|placering|sted|afdeling|løn|"
    r"standort|abteilung|gehalt|vertragsart|arbeitszeit"
    r")\s*+:"
    r"|(?:employment|the (?:role|position)|this (?:role|position)) (?:is|requires) "
    r"(?:subject to|(?:a )?(?:background|security))|please note\b)",
    re.IGNORECASE,
)


def states_a_fact(text: str) -> bool:
    """Ads put facts among the duties, such as who you'd report to. They aren't work."""
    return _FACT.match(text) is not None


def classify_heading(text: str) -> SectionKind | None:
    """What a heading introduces, or None when it doesn't say."""
    words = fold(text)
    if words:
        for pattern, kind in _ORDER:
            if pattern.search(words):
                return kind
    return None


def _lead_in(block: Block, following: Block | None) -> bool:
    """A plain line that introduces a list, such as "We're looking for someone who has:"."""
    if block.kind != "paragraph" or following is None or following.kind != "item":
        return False
    return block.text.endswith(":") or (len(block.text) <= 70 and block.text[-1].isalnum())


def split_sections(blocks: list[Block]) -> list[Section]:
    current = Section("other", "", 0)
    sections = [current]
    # What each larger heading above the current one introduces, by level.
    above: dict[int, SectionKind] = {}
    # A heading with nothing under it introduces the ones that follow, whatever their size.
    family: SectionKind | None = None
    for index, block in enumerate(blocks):
        following = blocks[index + 1] if index + 1 < len(blocks) else None
        if block.kind == "heading":
            empty = current.level > 0 and not current.blocks
            kind = classify_heading(block.text)
            above = {level: found for level, found in above.items() if level < block.level}
            if kind is not None:
                family = None
            elif above:
                kind = above[max(above)]
            else:
                family = current.kind if empty else family
                kind = family or "other"
            above[block.level] = kind
            current = Section(kind, block.text, block.level)
            sections.append(current)
        elif _lead_in(block, following) and (kind := classify_heading(block.text)):
            current = Section(kind, block.text, current.level or BOLD_LEVEL)
            sections.append(current)
        else:
            current.blocks.append(block)
    return [section for section in sections if section.blocks]
