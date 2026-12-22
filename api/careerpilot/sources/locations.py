"""Placing a job: which countries and cities, and whether someone in Europe can take it.

Boards write locations every way imaginable ("Helsinki, Uusimaa, Finland", "Home based -
EMEA", "Remote, United States", "Espoo | Warsaw"). We look for known country names, city
names, US states and region words in each string, so "Remote - Finland" and "Finland
(Remote)" end up the same.
"""

import re
from dataclasses import dataclass, field
from typing import Literal

from careerpilot.sources.text import fold

Scope = Literal["europe", "global", "outside", "unknown"]

# ISO code -> names, in English and the local language where it differs.
EUROPE: dict[str, tuple[str, ...]] = {
    "FI": ("finland", "suomi", "uusimaa", "pirkanmaa", "varsinais suomi"),
    "SE": ("sweden", "sverige"),
    "NO": ("norway", "norge"),
    "DK": ("denmark", "danmark"),
    "IS": ("iceland",),
    "EE": ("estonia", "eesti"),
    "LV": ("latvia",),
    "LT": ("lithuania",),
    "DE": ("germany", "deutschland"),
    "NL": ("netherlands", "the netherlands", "holland"),
    "BE": ("belgium",),
    "LU": ("luxembourg",),
    "FR": ("france",),
    "IE": ("ireland", "republic of ireland"),
    "GB": ("united kingdom", "uk", "great britain", "england", "scotland", "wales"),
    "CH": ("switzerland", "schweiz"),
    "AT": ("austria", "osterreich"),
    "PL": ("poland", "polska"),
    "CZ": ("czechia", "czech republic"),
    "SK": ("slovakia",),
    "HU": ("hungary",),
    "RO": ("romania",),
    "BG": ("bulgaria",),
    "GR": ("greece",),
    "CY": ("cyprus",),
    "MT": ("malta",),
    "IT": ("italy", "italia"),
    "ES": ("spain", "espana"),
    "PT": ("portugal",),
    "SI": ("slovenia",),
    "HR": ("croatia",),
    "RS": ("serbia",),
    "BA": ("bosnia and herzegovina", "bosnia"),
    "ME": ("montenegro",),
    "MK": ("north macedonia",),
    "AL": ("albania",),
    "XK": ("kosovo",),
    "UA": ("ukraine",),
    "MD": ("moldova",),
    "LI": ("liechtenstein",),
    "MC": ("monaco",),
    # Georgia has no name entry: "Atlanta, Georgia" is far more common on these boards.
    "GE": (),
}

OUTSIDE_EUROPE: dict[str, tuple[str, ...]] = {
    "US": ("united states", "united states of america", "usa", "u s a", "u s", "us"),
    "CA": ("canada",),
    "MX": ("mexico",),
    "BR": ("brazil", "brasil"),
    "AR": ("argentina",),
    "CL": ("chile",),
    "CO": ("colombia",),
    "PE": ("peru",),
    "CR": ("costa rica",),
    "UY": ("uruguay",),
    "IN": ("india",),
    "PK": ("pakistan",),
    "BD": ("bangladesh",),
    "LK": ("sri lanka",),
    "CN": ("china",),
    "HK": ("hong kong",),
    "TW": ("taiwan",),
    "JP": ("japan",),
    "KR": ("south korea", "korea"),
    "SG": ("singapore",),
    "MY": ("malaysia",),
    "ID": ("indonesia",),
    "PH": ("philippines",),
    "VN": ("vietnam", "viet nam"),
    "TH": ("thailand",),
    "AU": ("australia", "new south wales", "queensland"),
    "NZ": ("new zealand",),
    "IL": ("israel",),
    "AE": ("united arab emirates", "uae"),
    "SA": ("saudi arabia", "ksa"),
    "QA": ("qatar",),
    "EG": ("egypt",),
    "MA": ("morocco",),
    "ZA": ("south africa",),
    "NG": ("nigeria",),
    "KE": ("kenya",),
    "TR": ("turkey", "turkiye"),
    "KZ": ("kazakhstan",),
    "AM": ("armenia",),
    "AZ": ("azerbaijan",),
    "RU": ("russia",),
    "BY": ("belarus",),
}

# Cities people write without a country. Ambiguous names (Cambridge, York, Victoria) are
# left out on purpose.
CITIES: dict[str, str] = {
    # Finland
    "helsinki": "FI",
    "helsingfors": "FI",
    "espoo": "FI",
    "esbo": "FI",
    "vantaa": "FI",
    "tampere": "FI",
    "turku": "FI",
    "oulu": "FI",
    "jyvaskyla": "FI",
    "kuopio": "FI",
    "lahti": "FI",
    "joensuu": "FI",
    "seinajoki": "FI",
    "vaasa": "FI",
    "pori": "FI",
    "lappeenranta": "FI",
    "hameenlinna": "FI",
    "kouvola": "FI",
    "kotka": "FI",
    "rovaniemi": "FI",
    "mikkeli": "FI",
    "kajaani": "FI",
    "hyvinkaa": "FI",
    "jarvenpaa": "FI",
    "kerava": "FI",
    "porvoo": "FI",
    "salo": "FI",
    "rauma": "FI",
    "kokkola": "FI",
    # Nordics and Baltics
    "stockholm": "SE",
    "gothenburg": "SE",
    "goteborg": "SE",
    "malmo": "SE",
    "uppsala": "SE",
    "lund": "SE",
    "linkoping": "SE",
    "umea": "SE",
    "oslo": "NO",
    "bergen": "NO",
    "trondheim": "NO",
    "stavanger": "NO",
    "copenhagen": "DK",
    "kobenhavn": "DK",
    "aarhus": "DK",
    "odense": "DK",
    "aalborg": "DK",
    "frederiksberg": "DK",
    "reykjavik": "IS",
    "tallinn": "EE",
    "tartu": "EE",
    "riga": "LV",
    "vilnius": "LT",
    "kaunas": "LT",
    # Rest of Europe
    "london": "GB",
    "manchester": "GB",
    "edinburgh": "GB",
    "glasgow": "GB",
    "bristol": "GB",
    "leeds": "GB",
    "belfast": "GB",
    "oxford": "GB",
    "southampton": "GB",
    "dublin": "IE",
    "cork": "IE",
    "galway": "IE",
    "amsterdam": "NL",
    "rotterdam": "NL",
    "utrecht": "NL",
    "eindhoven": "NL",
    "the hague": "NL",
    "delft": "NL",
    "brussels": "BE",
    "antwerp": "BE",
    "ghent": "BE",
    "leuven": "BE",
    "paris": "FR",
    "lyon": "FR",
    "toulouse": "FR",
    "nantes": "FR",
    "bordeaux": "FR",
    "lille": "FR",
    "marseille": "FR",
    "grenoble": "FR",
    "sophia antipolis": "FR",
    "berlin": "DE",
    "munich": "DE",
    "munchen": "DE",
    "hamburg": "DE",
    "frankfurt": "DE",
    "cologne": "DE",
    "koln": "DE",
    "dusseldorf": "DE",
    "stuttgart": "DE",
    "leipzig": "DE",
    "dresden": "DE",
    "karlsruhe": "DE",
    "heidelberg": "DE",
    "nuremberg": "DE",
    "nurnberg": "DE",
    "bonn": "DE",
    "hanover": "DE",
    "hannover": "DE",
    "aachen": "DE",
    "zurich": "CH",
    "geneva": "CH",
    "basel": "CH",
    "lausanne": "CH",
    "bern": "CH",
    "zug": "CH",
    "vienna": "AT",
    "wien": "AT",
    "graz": "AT",
    "linz": "AT",
    "prague": "CZ",
    "praha": "CZ",
    "brno": "CZ",
    "warsaw": "PL",
    "warszawa": "PL",
    "krakow": "PL",
    "wroclaw": "PL",
    "gdansk": "PL",
    "poznan": "PL",
    "lodz": "PL",
    "katowice": "PL",
    "budapest": "HU",
    "bucharest": "RO",
    "bucuresti": "RO",
    "cluj napoca": "RO",
    "cluj": "RO",
    "iasi": "RO",
    "timisoara": "RO",
    "sofia": "BG",
    "plovdiv": "BG",
    "belgrade": "RS",
    "novi sad": "RS",
    "zagreb": "HR",
    "ljubljana": "SI",
    "bratislava": "SK",
    "athens": "GR",
    "thessaloniki": "GR",
    "nicosia": "CY",
    "limassol": "CY",
    "valletta": "MT",
    "lisbon": "PT",
    "lisboa": "PT",
    "porto": "PT",
    "braga": "PT",
    "madrid": "ES",
    "barcelona": "ES",
    "valencia": "ES",
    "seville": "ES",
    "sevilla": "ES",
    "malaga": "ES",
    "bilbao": "ES",
    "milan": "IT",
    "milano": "IT",
    "rome": "IT",
    "roma": "IT",
    "turin": "IT",
    "torino": "IT",
    "bologna": "IT",
    "florence": "IT",
    "kyiv": "UA",
    "kiev": "UA",
    "lviv": "UA",
    "kharkiv": "UA",
    "tirana": "AL",
    "sarajevo": "BA",
    "skopje": "MK",
    "chisinau": "MD",
    "tbilisi": "GE",
    "batumi": "GE",
    "luxembourg city": "LU",
    # Outside Europe: the hubs that show up on these boards
    "new york": "US",
    "new york city": "US",
    "nyc": "US",
    "san francisco": "US",
    "bay area": "US",
    "palo alto": "US",
    "mountain view": "US",
    "menlo park": "US",
    "sunnyvale": "US",
    "san jose": "US",
    "los angeles": "US",
    "san diego": "US",
    "seattle": "US",
    "austin": "US",
    "boston": "US",
    "chicago": "US",
    "denver": "US",
    "boulder": "US",
    "atlanta": "US",
    "miami": "US",
    "dallas": "US",
    "houston": "US",
    "phoenix": "US",
    "portland": "US",
    "minneapolis": "US",
    "pittsburgh": "US",
    "philadelphia": "US",
    "detroit": "US",
    "raleigh": "US",
    "salt lake city": "US",
    "washington dc": "US",
    "toronto": "CA",
    "vancouver": "CA",
    "montreal": "CA",
    "ottawa": "CA",
    "calgary": "CA",
    "waterloo": "CA",
    "mexico city": "MX",
    "guadalajara": "MX",
    "sao paulo": "BR",
    "rio de janeiro": "BR",
    "belo horizonte": "BR",
    "curitiba": "BR",
    "vitoria": "BR",
    "vitoria gasteiz": "ES",
    "buenos aires": "AR",
    "santiago": "CL",
    "bogota": "CO",
    "medellin": "CO",
    "lima": "PE",
    "bangalore": "IN",
    "bengaluru": "IN",
    "hyderabad": "IN",
    "pune": "IN",
    "chennai": "IN",
    "mumbai": "IN",
    "delhi": "IN",
    "new delhi": "IN",
    "gurgaon": "IN",
    "gurugram": "IN",
    "noida": "IN",
    "tokyo": "JP",
    "osaka": "JP",
    "seoul": "KR",
    "shanghai": "CN",
    "beijing": "CN",
    "shenzhen": "CN",
    "taipei": "TW",
    "manila": "PH",
    "jakarta": "ID",
    "kuala lumpur": "MY",
    "bangkok": "TH",
    "ho chi minh city": "VN",
    "hanoi": "VN",
    "sydney": "AU",
    "melbourne": "AU",
    "brisbane": "AU",
    "auckland": "NZ",
    "tel aviv": "IL",
    "ramat gan": "IL",
    "herzliya": "IL",
    "dubai": "AE",
    "abu dhabi": "AE",
    "riyadh": "SA",
    "doha": "QA",
    "cairo": "EG",
    "cape town": "ZA",
    "johannesburg": "ZA",
    "lagos": "NG",
    "nairobi": "KE",
    "istanbul": "TR",
    "almaty": "KZ",
}

# How to show a city when the lookup key isn't its usual English spelling.
CITY_DISPLAY: dict[str, str] = {
    "helsingfors": "Helsinki",
    "esbo": "Espoo",
    "jyvaskyla": "Jyväskylä",
    "seinajoki": "Seinäjoki",
    "hameenlinna": "Hämeenlinna",
    "hyvinkaa": "Hyvinkää",
    "jarvenpaa": "Järvenpää",
    "goteborg": "Gothenburg",
    "malmo": "Malmö",
    "umea": "Umeå",
    "linkoping": "Linköping",
    "kobenhavn": "Copenhagen",
    "reykjavik": "Reykjavík",
    "the hague": "The Hague",
    "munchen": "Munich",
    "koln": "Cologne",
    "dusseldorf": "Düsseldorf",
    "nurnberg": "Nuremberg",
    "hannover": "Hanover",
    "zurich": "Zürich",
    "wien": "Vienna",
    "praha": "Prague",
    "warszawa": "Warsaw",
    "krakow": "Kraków",
    "wroclaw": "Wrocław",
    "gdansk": "Gdańsk",
    "poznan": "Poznań",
    "lodz": "Łódź",
    "bucuresti": "Bucharest",
    "cluj": "Cluj-Napoca",
    "cluj napoca": "Cluj-Napoca",
    "vitoria gasteiz": "Vitoria-Gasteiz",
    "iasi": "Iași",
    "timisoara": "Timișoara",
    "lisboa": "Lisbon",
    "sevilla": "Seville",
    "malaga": "Málaga",
    "milano": "Milan",
    "roma": "Rome",
    "torino": "Turin",
    "kiev": "Kyiv",
    "chisinau": "Chișinău",
}

US_STATES = (
    "alabama",
    "alaska",
    "arizona",
    "arkansas",
    "california",
    "colorado",
    "connecticut",
    "delaware",
    "florida",
    "hawaii",
    "idaho",
    "illinois",
    "indiana",
    "iowa",
    "kansas",
    "kentucky",
    "louisiana",
    "maine",
    "maryland",
    "massachusetts",
    "michigan",
    "minnesota",
    "mississippi",
    "missouri",
    "montana",
    "nebraska",
    "nevada",
    "new hampshire",
    "new jersey",
    "new mexico",
    "north carolina",
    "north dakota",
    "ohio",
    "oklahoma",
    "oregon",
    "pennsylvania",
    "rhode island",
    "south carolina",
    "south dakota",
    "tennessee",
    "texas",
    "utah",
    "vermont",
    "virginia",
    "west virginia",
    "wisconsin",
    "wyoming",
)
_US_STATE_CODE = re.compile(
    r",\s*(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|"
    r"NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b"
)

EUROPE_REGIONS = (
    "europe",
    "european union",
    "eu",
    "eea",
    "emea",
    "nordics",
    "nordic",
    "nordic countries",
    "scandinavia",
    "baltics",
    "dach",
    "benelux",
    "cee",
    "cet",
)
GLOBAL_REGIONS = ("worldwide", "global", "anywhere", "world wide", "international")
OUTSIDE_REGIONS = (
    "americas",
    "amer",
    "north america",
    "latam",
    "latin america",
    "south america",
    "apac",
    "asia",
    "asia pacific",
    "anz",
    "oceania",
)


def _build_lookup() -> list[tuple[str, str, str]]:
    """(folded name, kind, value), longest names first so "new york city" beats "york"."""
    entries: list[tuple[str, str, str]] = []
    for code, names in {**EUROPE, **OUTSIDE_EUROPE}.items():
        entries.extend((fold(name), "country", code) for name in names)
    entries.extend((fold(city), "city", code) for city, code in CITIES.items())
    entries.extend((name, "country", "US") for name in US_STATES)
    entries.extend((name, "region", "europe") for name in EUROPE_REGIONS)
    entries.extend((name, "region", "global") for name in GLOBAL_REGIONS)
    entries.extend((name, "region", "outside") for name in OUTSIDE_REGIONS)
    return sorted(entries, key=lambda entry: -len(entry[0]))


_LOOKUP = _build_lookup()


# What boards write next to a place, or instead of one.
_NOT_PLACES = {
    "remote", "remotely", "home", "based", "office", "offices", "hybrid", "fully", "full",
    "work", "working", "from", "first", "friendly", "flexible", "onsite", "site",
    "headquarters", "hub", "location", "locations", "multiple", "various", "several", "other",
    "any", "and", "the", "within", "only", "etatyo", "distans",
}  # fmt: skip


@dataclass
class Placement:
    countries: list[str] = field(default_factory=list)
    cities: list[str] = field(default_factory=list)
    regions: set[str] = field(default_factory=set)
    # Whether the board named something that isn't on our lists.
    unread: bool = False

    def scope(self, remote: bool) -> Scope:
        if any(code in EUROPE for code in self.countries) or "europe" in self.regions:
            return "europe"
        if "global" in self.regions:
            return "global"
        if self.countries or "outside" in self.regions:
            return "outside"
        return "global" if remote and not self.unread else "unknown"

    @property
    def is_empty(self) -> bool:
        return not self.countries and not self.regions


def _scan(text: str, placement: Placement) -> None:
    padded = f" {fold(text)} "
    found: list[tuple[int, str, str, str]] = []
    for name, kind, value in _LOOKUP:
        needle = f" {name} "
        position = padded.find(needle)
        if position < 0:
            continue
        found.append((position, name, kind, value))
        # Blank out the match so "new york city" doesn't also count as a city called "york".
        padded = padded.replace(needle, " " * len(needle))
    # Keep the order the board wrote places in; the first is usually the main office.
    for _, name, kind, value in sorted(found):
        if kind == "country" and value not in placement.countries:
            placement.countries.append(value)
        elif kind == "city":
            if value not in placement.countries:
                placement.countries.append(value)
            city = CITY_DISPLAY.get(name) or name.title()
            if value in EUROPE and city not in placement.cities:
                placement.cities.append(city)
        elif kind == "region":
            placement.regions.add(value)
    if _US_STATE_CODE.search(text) and "US" not in placement.countries:
        placement.countries.append("US")
    if any(len(word) > 2 and word not in _NOT_PLACES for word in padded.split()):
        placement.unread = True


def place_job(locations: list[str], country_codes: list[str], title: str) -> Placement:
    """Where a job is. When the board only says "Remote", the title may say more: "Support
    Engineer (APAC)"."""
    found = place(locations, country_codes)
    if found.is_empty and (hint := _TITLE_END.search(title)):
        by_title = place([hint.group()])
        by_title.regions.discard("global")
        if not by_title.is_empty:
            return by_title
    return found


_TITLE_END = re.compile(r"(?:[(\[,|]|\s[-\u2013\u2014]\s).+")


def place(locations: list[str], country_codes: list[str] | None = None) -> Placement:
    placement = Placement()
    for code in country_codes or []:
        code = code.upper()
        if (code in EUROPE or code in OUTSIDE_EUROPE) and code not in placement.countries:
            placement.countries.append(code)
    for text in locations:
        if text:
            _scan(text, placement)
    return placement


_NAME_FIXES = {
    "GB": "United Kingdom",
    "US": "United States",
    "NL": "Netherlands",
    "IE": "Ireland",
    "BA": "Bosnia and Herzegovina",
    "AE": "United Arab Emirates",
    "GE": "Georgia",
    "KR": "South Korea",
}


def country_name(code: str) -> str:
    """English name for an ISO code we know, else the code itself."""
    code = code.upper()
    if code in _NAME_FIXES:
        return _NAME_FIXES[code]
    names = EUROPE.get(code) or OUTSIDE_EUROPE.get(code)
    if not names:
        return code
    return " ".join(word.capitalize() for word in names[0].split())
