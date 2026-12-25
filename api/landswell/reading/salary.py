"""What a job pays, when its ad says so.

Ads write it in many ways: "€5,500-6,500/month", "4 919 zł—6 149 zł PLN", "In Ireland, the
compensation range for this role is EUR 137,000 - EUR 172,000", "6000-8000€/kk". They also name
other amounts, such as a lunch benefit, a budget for courses or what investors paid. So an amount
only counts when its sentence is about pay, and when it's as much as somebody could earn.
"""

import re
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from typing import Literal

from landswell.reading.blocks import Block
from landswell.sources.locations import place

Per = Literal["hour", "day", "month", "year"]

MAX_TEXT = 200


@dataclass(frozen=True)
class Salary:
    """From `low` to `high`. Only one of them is there for "from 3,000" and "up to 5,000", and
    none for words without a number, such as "by the collective agreement"."""

    low: float | None
    high: float | None
    currency: str
    per: Per
    # The ad's own words.
    text: str

    def __str__(self) -> str:
        """ "€5,500 to €6,500 a month" """
        low, high = (self._amount(value) for value in (self.low, self.high))
        if self.low is None and self.high is None:
            return self.text
        if self.low is None:
            said = f"up to {high}"
        elif self.high is None:
            said = f"from {low}"
        else:
            said = low if self.low == self.high else f"{low} to {high}"
        return f"{said} {_A[self.per]}"

    def _amount(self, value: float | None) -> str:
        if value is None:
            return ""
        number = f"{value:,.0f}" if value == int(value) else f"{value:,.2f}"
        sign = _SIGNS.get(self.currency)
        return f"{sign}{number}" if sign else f"{number} {self.currency}"


_A: dict[Per, str] = {"hour": "an hour", "day": "a day", "month": "a month", "year": "a year"}
_SIGNS = {"EUR": "€", "GBP": "£", "USD": "$"}

# How the currencies are written, and how much of each is worth about as much as a euro.
_CURRENCIES: dict[str, tuple[str, float]] = {
    # "4600-5300e" is how Finns write it in a hurry.
    "EUR": (r"€|\bEUR\b|\beuro(?:s|a|n)?\b|(?<=\d)e\b", 1),
    "GBP": (r"£|\bGBP\b", 0.9),
    "USD": (r"US\$|\$|\bUSD\b", 1.1),
    "SEK": (r"\bSEK\b", 11),
    "NOK": (r"\bNOK\b", 11.5),
    "DKK": (r"\bDKK\b", 7.5),
    "CHF": (r"\bCHF\b", 0.95),
    "PLN": (r"zł|\bPLN\b", 4.3),
    "CZK": (r"Kč|\bCZK\b", 25),
    "HUF": (r"\bHUF\b", 400),
    "RON": (r"\bRON\b", 5),
    "RSD": (r"\bRSD\b", 117),
    # Three countries write their crowns like this. The rest of the ad says which.
    "KR": (r"\bkr\b\.?", 11),
}
# Whose money isn't the euro.
_MONEY = {
    **{"GB": "GBP", "US": "USD", "SE": "SEK", "NO": "NOK", "DK": "DKK", "CH": "CHF"},
    **{"PL": "PLN", "CZ": "CZK", "HU": "HUF", "RO": "RON", "RS": "RSD"},
}
_CURRENCY = "(?:" + "|".join(written for written, _ in _CURRENCIES.values()) + ")"
# "6 200", "6,200", "6.200", "3,146.27", "912,50", "60k"
_SPACE = "[ \u00a0\u202f\u2009]"
_NUMBER = (
    rf"\d{{1,3}}(?:(?:{_SPACE}|[.,'\u2019])\d{{3}})+(?:[.,]\d{{1,2}})?(?![\d])|"
    r"\d{1,6}(?:[.,]\d{1,2})?(?!\d)"
)
_AMOUNT = rf"(?:{_CURRENCY}\s?)?(?:{_NUMBER})(?:\s?[kK]\b)?(?:,-)?(?:\s?{_CURRENCY})*"
_PAY = re.compile(
    rf"(?<!\d)(?<!\d[.,])(?<![^\W\d_])(?P<low>{_AMOUNT})"
    rf"(?:\s*(?:-|\u2013|\u2014|\bto\b|\band\b|\btill\b|\bbis\b|\bund\b|\boch\b|\bog\b|\bà\b|\bja\b)\s*"
    rf"(?P<high>{_AMOUNT}))?(?!\s*(?:%|\w*billion|\w*million|[mM]\b|[bB]\b|[+]))",
    re.IGNORECASE,
)
_PER_WORDS: tuple[tuple[Per, str], ...] = (
    (
        "hour",
        r"(?:/|\bper |\ban? |\beach )\s?(?:h\b|hr\b|hour)|\bhourly\b|€/t\b|\btunnissa\b|"
        r"\btuntipalk\w+|\btimme\b|\btimlön\w*|\bstunde\b|\bpro stunde\b|\bgodz",
    ),
    ("day", r"(?:/|\bper |\ba )\s?day\b|\bdaily rate\b|\bpäivässä\b|\bpro tag\b"),
    (
        "month",
        r"(?:/|\bper |\ba )\s?(?:mo\b|month|mth)|\bmonthly\b|/\s?kk\b|\bkuukaudessa\b|"
        r"\bkuukausipalk\w+|\bkk\b|\bmånad\w*|\bmån\b|\bmonat\w*|\bmåned\w*|\bmies\w*\b|"
        r"\bmjesečn\w+",
    ),
    (
        "year",
        r"(?:/|\bper |\ba )\s?(?:yr\b|year|annum)|\bannual\w*\b|\byearly\b|\bp\.?\s?a\b|"
        r"\bvuodessa\b|\bvuosipalk\w+|\bper år\b|\bårslön\w*|\bpro jahr\b|\bjahres\w+|"
        r"\bbruttojahres\w+|\bpar an\b|\bannuel\w*",
    ),
)
_PER: list[tuple[Per, re.Pattern[str]]] = [
    (per, re.compile(words, re.IGNORECASE)) for per, words in _PER_WORDS
]
_ABOUT_PAY = re.compile(
    r"\bsalar(?:y|ies)\b|\bpay(?:[ -]?(?:range|rate|scale|band|is|for))?\b|\bpaid\b|"
    r"\bcompensation\b|"
    r"\bwages?\b|\bremuneration\b|\bearn(?:ings?)?\b|\bOTE\b|\bgross\b|\bbrutto\w*|\bstipend\b|"
    r"\bgrant\b|\bhourly rate\b|\bwe offer you\b|"
    r"\b\w*palk\w+|\bansait\w+|\blön\w*|\bmånadslön\w*|\bløn\w*|\blønn\w*|\bgehalt\w*|"
    r"\b\w*vergütung\w*|\bverdien\w+|\bentgelt\w*|\bsalaire\w*|\brémunération\w*|\bsalaris\b|"
    r"\bbruto\b|\bwynagrodzen\w+|\bpensja\b|\bsueldo\b|\bsalario\b|\bstipendio\b|\bretribu\w+|"
    r"\bplaća\w*|\bplat\b|\bmzda\b|\bfizetés\w*",
    re.IGNORECASE,
)
# Money that isn't pay.
_OTHER_MONEY = re.compile(
    r"\bbudget\w*|\bbenefits?\b|\ballowance|\bvoucher|\binsurance|\blunch\w*|\bmeal|\brefer\w*|"
    r"\brais(?:ed|ing)\b|\bfunding\b|\brevenue\b|\bturnover\b|\bARR\b|\bvaluation\b|\bACV\b|"
    r"\bfriskvård\w*|\bwellness\b|\bwellbeing\b|\bpension\w*|\bstipend for\b|\bper diem\b|"
    r"\blearning\b|\btraining\b|\bequipment\b|\bsign(?:ing|-on)\b|\bbonus (?:of|up)|"
    r"\bchèque\w*|\bécochèque\w*|\bmaaltijd\w*|\bgutschein\w*|\bzuschuss\w*|\bfees?\b|"
    r"\blounas\w*|\bliikunta\w*|\bkulttuuri\w*|\betu(?:a|na|ja|us)?\b|\bvirike\w*|\bopex\b|"
    r"\bhome office\b|\bcustomers?\b|\bpipeline\b|\bdeals?\b",
    re.IGNORECASE,
)
_SURELY_PAY = re.compile(r"\bsalary\b|\bcompensation range\b|kuukausipalkka", re.IGNORECASE)
_FROM = re.compile(
    r"\b(?:from|starting (?:at|from)|starts? (?:at|from)|at least|minimum|min\.?|above|over|ab|"
    r"alkaen|vähintään|från|lägst|fra|à partir de|desde|od)\s*(?:of\s+|is\s+)?$",
    re.IGNORECASE,
)
_UP_TO = re.compile(
    r"\b(?:up to|maximum|max\.?|enintään|jopa|upp till|op til|opptil|bis zu|jusqu'à|hasta)\s*"
    r"(?:of\s+)?$",
    re.IGNORECASE,
)
_ALKAEN = re.compile(r"^\s*(?:alkaen|\+|upwards|and up)(?!\w)", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÄÖÅ€£$])|(?<=[A-Z]{3})(?=The\b)")
_MONEY_SIGN = re.compile(_CURRENCY, re.IGNORECASE)


def _has_money(text: str) -> bool:
    return any(map(str.isdigit, text)) and _MONEY_SIGN.search(text) is not None


# What somebody may earn, in euros.
_PLAUSIBLE: dict[Per, tuple[float, float]] = {
    "hour": (5, 250),
    "day": (80, 2_000),
    "month": (700, 25_000),
    "year": (12_000, 450_000),
}


def read_salary(blocks: Sequence[Block], countries: Collection[str] = ()) -> Salary | None:
    """What the ad says this job pays. Some name a salary for each country, and then the one for
    the job's own country counts."""
    first: Salary | None = None
    for text, about_pay in _pieces(blocks):
        for salary in salaries_in(text, countries, about_pay=about_pay):
            named = place([text]).countries
            if not countries or not named or set(named) & set(countries):
                return salary
            first = first or salary
    return first


def salary_from(said: str, countries: Collection[str] = ()) -> Salary | None:
    """What someone typed into a field for the salary, or a page has in one. "4500-5200" is in
    the money of the country."""
    usual = next((_MONEY[country] for country in countries if country in _MONEY), "EUR")
    return next(salaries_in(said, countries, about_pay=True, usual=usual), None)


def salary_said(said: str, countries: Collection[str] = ()) -> Salary:
    """The same for something that has to be kept, with a number in it or not."""
    return salary_from(said, countries) or Salary(None, None, "", "month", _shorten(said))


def _pieces(blocks: Sequence[Block]) -> Iterator[tuple[str, bool]]:
    """The sentences of an ad with an amount in them, and whether the heading is about pay."""
    heading = ""
    for block in blocks:
        if block.kind == "heading":
            heading = block.text
        if not _has_money(block.text):
            continue
        for sentence in _SENTENCE.split(block.text):
            if _has_money(sentence):
                yield sentence.strip(), bool(_ABOUT_PAY.search(heading))


def salaries_in(
    text: str,
    countries: Collection[str] = (),
    *,
    about_pay: bool = False,
    usual: str | None = None,
) -> Iterator[Salary]:
    """`usual` is the currency when an amount comes without one."""
    if _OTHER_MONEY.search(text) and not _SURELY_PAY.search(text):
        return
    if not about_pay and not _ABOUT_PAY.search(text):
        # "5,400 € per month" can't be much else.
        about_pay = any(pattern.search(text) for per, pattern in _PER if per != "day")
        if not about_pay:
            return
    for found in _PAY.finditer(text):
        currency = _currency_in(found[0], countries) or usual
        if currency and (salary := _salary(found, text, currency)):
            yield salary


def _salary(found: re.Match[str], text: str, currency: str) -> Salary | None:
    worth = _CURRENCIES[currency if currency in _CURRENCIES else "KR"][1]
    low = _value(found["low"])
    high = _value(found["high"]) if found["high"] else None
    if high is not None and low < 1_000 <= high and "k" in found["high"].lower():
        low *= 1_000  # "60-80k"
    if high is not None and high < low:
        return None  # a slip of the pen, such as "424,000 - 500,00"
    before, after = text[: found.start()], text[found.end() :]
    per = _per(before, after, (high or low) / worth)
    if per is None:
        return None
    least, most = _PLAUSIBLE[per]
    if not all(least <= value / worth <= most for value in (low, high) if value is not None):
        return None
    if high is None:
        if _UP_TO.search(before):
            return Salary(None, low, currency, per, _shorten(text))
        high = None if _FROM.search(before) or _ALKAEN.match(after) else low
    return Salary(low, high, currency, per, _shorten(text))


def _currency_in(amount: str, countries: Collection[str]) -> str | None:
    for code, (written, _) in _CURRENCIES.items():
        if re.search(written, amount, re.IGNORECASE):
            if code != "KR":
                return code
            crowns = [_MONEY[country] for country in countries if country in ("SE", "NO", "DK")]
            return crowns[0] if crowns else "SEK"
    return None


def _value(amount: str) -> float:
    digits = re.search(_NUMBER, amount)
    assert digits is not None
    number = re.sub(rf"{_SPACE}|['\u2019]", "", digits[0])
    # The last mark stands before the cents when at most two digits follow it.
    whole, mark, cents = number, "", ""
    if tail := re.search(r"[.,](\d{1,2})$", number):
        whole, mark, cents = number[: tail.start()], ".", tail[1]
    value = float(re.sub(r"[.,]", "", whole) + mark + cents)
    return value * 1_000 if re.search(r"\d\s?[kK]\b", amount) else value


def _per(before: str, after: str, euros: float) -> Per | None:
    """What stands closest behind the amount says for how long, then what's before it. When
    nothing does, the amount itself tells a month from a year."""
    for text in (after[:40], before[-80:], after[40:120]):
        for per, pattern in _PER:
            if pattern.search(text):
                return per
    if euros < 80:
        return "hour"
    if 700 <= euros <= 12_000:
        return "month"
    return "year" if euros >= 18_000 else None


def _shorten(text: str) -> str:
    if len(text) <= MAX_TEXT:
        return text
    return text[: MAX_TEXT - 1].rsplit(" ", 1)[0].rstrip(",;:") + "\u2026"
