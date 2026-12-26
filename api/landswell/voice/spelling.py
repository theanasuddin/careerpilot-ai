"""British or American spelling: which one a text has, and a text in the other one.

A letter should keep to one of them. Models mix the two, and people who learnt English in Europe
often write "colour" and "organize" in the same paragraph. Only words with one meaning are here:
"program", "practice" and "license" depend on what's meant, so they stay as they are.
"""

import re
from collections.abc import Iterable, Mapping
from typing import Literal

Spelling = Literal["british", "american"]

_ISE = """
apologise authorise capitalise categorise centralise characterise containerise criticise customise
decentralise digitalise digitise emphasise energise familiarise finalise generalise harmonise
industrialise initialise itemise localise maximise memorise minimise mobilise modernise modularise
monetise normalise optimise organise parallelise penalise personalise prioritise randomise realise
recognise reorganise revolutionise serialise specialise stabilise standardise summarise symbolise
synchronise synthesise tokenise utilise virtualise visualise
""".split()  # noqa: SIM905
_OUR = """
behaviour behaviours behavioural colour colours coloured colouring colourful endeavour endeavours
favour favours favoured favouring favourable favourite favourites flavour flavours flavoured harbour
harbours honour honours honoured honourable humour labour neighbour neighbours neighbouring
neighbourhood neighbourhoods rumour rumours vapour
""".split()  # noqa: SIM905
_ELL = """
cancel channel counsel dial equal fuel label level model signal total travel tunnel
""".split()  # noqa: SIM905
_OTHERS = {
    "aeroplane": "airplane", "ageing": "aging", "aluminium": "aluminum", "anaesthesia":
    "anesthesia", "artefact": "artifact", "artefacts": "artifacts", "calibre": "caliber",
    "centre": "center", "centred": "centered", "centres": "centers", "defence": "defense",
    "enrol": "enroll", "enrolment": "enrollment", "fibre": "fiber", "fibres": "fibers",
    "fulfil": "fulfill", "fulfilment": "fulfillment", "fulfils": "fulfills",
    "grey": "gray", "gynaecology": "gynecology", "haematology": "hematology", "instalment":
    "installment", "instalments": "installments", "judgement": "judgment", "kilometre": "kilometer",
    "kilometres": "kilometers", "litre": "liter", "litres": "liters", "manoeuvre": "maneuver",
    "maths": "math", "metre": "meter", "metres": "meters", "millimetre": "millimeter",
    "millimetres": "millimeters", "offence": "offense", "orthopaedic": "orthopedic",
    "paediatric": "pediatric", "paediatrics": "pediatrics", "sceptical": "skeptical",
    "skilful": "skillful", "theatre": "theater", "theatres": "theaters", "towards": "toward",
    "traveller": "traveler", "travellers": "travelers", "whilst": "while", "wilful": "willful",
}  # fmt: skip


def _pairs() -> Iterable[tuple[str, str]]:
    for verb in _ISE:
        for ending in ("e", "es", "ed", "ing", "ation", "ations", "er", "ers"):
            yield f"{verb[:-1]}{ending}", f"{verb[:-2]}z{ending}"
    for ending in ("e", "es", "ed", "ing", "er", "ers"):
        yield f"analys{ending}", f"analyz{ending}"
        yield f"catalys{ending}", f"catalyz{ending}"
    for word in _OUR:
        yield word, word.replace("our", "or", 1)
    for verb in _ELL:
        for ending in ("ed", "ing", "er", "ers"):
            yield f"{verb}l{ending}", verb + ending
    yield from _OTHERS.items()


_TO_AMERICAN: Mapping[str, str] = dict(_pairs())
# "While" and "meter" are fine in both, so they're no sign of either.
_IN_BOTH = {"analyses", "dialer", "equaled", "math", "meter", "meters", "toward", "while"}
_TO_BRITISH: Mapping[str, str] = {
    american: british for british, american in _TO_AMERICAN.items() if american not in _IN_BOTH
}
_WORD = re.compile(r"[A-Za-z]+")


def spelling_of(text: str) -> Spelling | None:
    """The one that a text has, when it has more of it than of the other."""
    words = [word.lower() for word in _WORD.findall(text)]
    british = sum(word in _TO_AMERICAN and word not in _IN_BOTH for word in words)
    american = sum(word in _TO_BRITISH for word in words)
    if british == american:
        return None
    return "british" if british > american else "american"


def spelled(text: str, spelling: Spelling) -> str:
    """The same in one spelling. Names stay: nobody renames the World Health Organization."""
    other = _TO_BRITISH if spelling == "british" else _TO_AMERICAN

    def right(found: re.Match[str]) -> str:
        word = found[0]
        instead = other.get(word.lower())
        if instead is None or word.isupper():
            return word
        if word[0].islower():
            return instead
        begins = not text[: found.start()].rstrip(" \"'(\u201c\u2018") or re.search(
            r"[.!?:]\s+[\"'(\u201c\u2018]?$", text[: found.start()]
        )
        return instead[0].upper() + instead[1:] if begins else word

    return _WORD.sub(right, text)
