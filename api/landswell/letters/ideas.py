"""The same thing in other words: "make it faster" in an ad, and "from 2 s to 300 ms" on a CV.

Two lines about the same work often share no word that says much. These pairs name what an ad may
want or be about, and how people talk about it.
"""

import re
from collections.abc import Iterable

Pair = tuple[re.Pattern[str], re.Pattern[str]]


def _any(words: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{words})", re.IGNORECASE)


def _pairs(*pairs: tuple[str, str]) -> tuple[Pair, ...]:
    return tuple((_any(ad), _any(mine)) for ad, mine in pairs)


# What there is to do.
WORK = _pairs(
    (
        r"fast(?!api|ly\b)|speed|latenc|performan|slow|optimi|nopea|nopeu",
        r"faster|speed|latenc|performan|optimi|"
        r"(?:to|under|below) [\d.,]+ ?(?:ms|milli\w+|s|sec\w*|min\w*|h|hours?)\b",
    ),
    (
        r"on[- ]call|incident|monitor|operat|maintain|look after|reliab|uptime|ylläpi|drift",
        r"on[- ]call|incident|monitor|alert|outage|maintain|uptime|nightly|kept .{0,40}running",
    ),
    (
        r"mentor|coach|junior|guide|support (?:your )?colleagues|mentoroi",
        r"mentor|coach|taught|teach|onboard|supervis|help(?:ed)? .{0,40}(?:start|learn)",
    ),
    (
        r"stakeholder|present|communicat|business|customers?|asiaka|kund",
        r"present|explain|workshop|customers?|clients?|stakeholder|reports? (?:for|to)",
    ),
    (r"test|quality|laatu|kvalitet", r"tests?\b|testing|quality|checks?\b"),
    (r"automat|deploy|release|deliver", r"automat|deploy|release|ci/cd|pipeline"),
    (r"migrat|moderni|legacy|refactor|replac", r"migrat|moved|moderni|rewrote|replaced|legacy"),
    (r"lead (?!to)|team lead|ownership|manage", r"led|lead|headed|managed|in charge"),
)
# What people like about their work, and where an ad promises it.
_USERS = r"(?:customers?|users?|clients?|people who use|end[- ]users?)"
REASONS = _pairs(
    (
        rf"(?:talk|speak|listen|close|closely|directly|contact|interview\w*|visit\w*|meet\w*|"
        rf"work|working)\b[^.;]{{0,20}}\b(?:to|with|from)\b[^.;]{{0,20}}\b{_USERS}\b|"
        rf"(?:{_USERS}|user) (?:feedback|interviews?|research|visits?)|customer[- ]facing",
        rf"(?:talk\w*|speak\w*|listen\w*|sit|sat|hear\w*|see|seeing|watch\w*|meet\w*|visit\w*|"
        rf"ask\w*|answer\w*|close|closer)\b[^.;]{{0,40}}\b(?:{_USERS}|people|someone|residents?|"
        r"patients?|students?|colleagues)\b[^.;]{0,30}\b(?:us(?:e|es|ing)|need\w*|want\w*|"
        r"questions?)\b|"
        rf"(?:talk\w*|speak\w*|listen\w*|hear\w*)\b[^.;]{{0,25}}\b{_USERS}\b|"
        r"(?:answer\w*)\b[^.;]{0,30}\bquestions?\b",
    ),
    (
        r"(?:a|our|the) (?:\w+[ ,]+){0,2}small(?:er)?,? (?:\w+[ ,]+){0,2}(?:team|company|group)|"
        r"team is small|(?:like|in) a start-?up|early[- ]stage (?:company|start)|"
        r"founding (?:engineer|team)|team of (?:two|three|four|five|six|seven|eight|nine|ten|\d)\b",
        r"small(?:er)? (?:\w+ ){0,2}(?:teams?|company|companies|groups?|office)|start-?ups?|"
        r"handful of|know everyone|everyone knows",
    ),
    (
        r"(?:love|eager|keen|willing\w*|desire|hunger|curious|curiosity) (?:to|of|for|about) "
        r"(?:\w+ )?(?:learn\w*|new|technolog\w*)|always learning|learn(?:ing)? new|"
        r"natural(?:ly)? curio\w*|you(?:'re| are) curious",
        r"curious|learn(?:ing)? (?:\w+ )?new|(?:like|love|enjoy)\w* (?:to )?learn|"
        r"never (?:used|tried|done) before|(?:taught|teach) myself",
    ),
    (
        r"end[- ]to[- ]end (?:ownership|responsib)|own\w* (?:\w+ ){0,3}end[- ]to[- ]end|"
        r"from (?:idea|concept|discovery|design) to (?:\w+ )?(?:production|launch|release)|"
        r"full ownership",
        r"end to end|from (?:the )?(?:idea|first|start|beginning)\b[^.;]{0,40}\bto\b|"
        r"(?:the )?whole thing|see (?:it|things|something|a feature) through|start to finish",
    ),
    (r"open[- ]source (?!data)", r"open[- ]source|pull requests? (?:to|for) "),
    (
        r"(?:latency|response times?)\b|low[- ]latency|high[- ]performance (?!team|cultur|environ)|"
        r"performance (?:optimi|tun|engineer|bottleneck|issue|problem)|"
        r"(?:optimi[sz]|improv|debug)\w* (?:\w+ ){0,3}performance (?:of|and|for)",
        r"slow|fast(?:er)?\b|speed|latency|milliseconds?|performance",
    ),
    (
        r"mentor|coach(?:ing)? (?:junior|colleagues|engineers|developers|others|team ?mates)|"
        r"(?:explain|present|communicate)\w* (?:\w+ ){0,4}(?:non-technical|to (?:people|others))|"
        r"non-technical|(?:run|hold|give|lead)\w* (?:trainings?|workshops?|talks)|knowledge shar",
        r"explain|teach|taught (?!me\b|myself\b)|tutor|study group|mentor|"
        r"help(?:ed|ing)? (?:others|new|junior|younger)",
    ),
    (
        r"on[- ]call|incident (?:response|manage)|under pressure|stay(?:ing)? calm|calm\b|"
        r"stressful|hectic",
        r"calm|on[- ]call|under pressure|stress|hectic|rush\b",
    ),
    (
        r"code quality|high[- ]quality (?:code|software)|clean,? (?:\w+,? )?(?:\w+ )?code|"
        r"craft(?:smanship)?\b|maintainable|test[- ]driven|tdd\b|well[- ]tested|"
        r"attention to detail",
        r"tests? first|clean|tidy|careful|craft|still works|half done|polish\w*|details?\b",
    ),
    (
        r"debug|troubleshoot|root causes?|get to the bottom",
        r"debug|(?:hunt|chas|track)\w* (?:down )?(?:a |the )?bugs?|find(?:ing)? out why|"
        r"why (?:it|something|things) (?:breaks?|broke|fails?|failed|(?:doesn|didn)'t)",
    ),
    (
        r"accessib|wcag",
        r"accessib|screen readers?|(?:blind|deaf|older|elderly) (?:people|users?)",
    ),
    (
        r"grow into (?:a |the )?(?:\w+ )?(?:lead|manage)|path to (?:\w+ )?(?:lead|manage)|"
        r"(?:lead|build|grow) (?:a|your own) (?:\w+ )?team",
        r"lead (?:a|my own) (?:\w+ )?team|(?:manager|lead) one day|"
        r"become a (?:\w+ )?(?:lead|manager)",
    ),
)
# What an employer is about, and what someone may have to do with it.
FIELDS = _pairs(
    (
        r"(?<!customer )(?<!account )(?<!pipeline )(?<!system )(?<!service )"
        r"health(?!y| checks?| scores?| metrics?| insurance| benefits?)|hospital|patients?|clinic|"
        r"medic(?:al|ine)|care home|terveys|sairaala",
        r"hospital|nurs(?:e|es|ing)|patients?|clinic|health ?care|doctors?|medic(?:al|ine)|"
        r"care home|(?:was|been|fell) ill\b",
    ),
    (
        r"energy|climate|emission|carbon|(?:solar|wind) (?:power|energy|farm|park|turbine)|"
        r"renewable|electricity|heat pump|ilmasto|energia",
        r"energy|climate|emissions?|solar|wind (?:power|farm|turbine)|renewable|electricity|"
        r"heat(?:ing)? (?:pump|bill)|recycl",
    ),
    (
        r"schools?\b|pupils?|teachers?|students?|e-?learning|edtech|koulu|classroom",
        r"schools?\b|pupils?|teachers?|teach(?:ing)?\b|taught (?!me\b|myself\b)|tutor",
    ),
    (
        r"transport|(?:road|air|rail|city) traffic|public transit|buses\b|trains\b|"
        r"rail(?:way)?\b|logistics|freight|fleet|mobility|vehicles?|liikenne|kuljet",
        r"bus(?:es)?\b|trains\b|trams?\b|traffic|timetables?|logistics|warehouse|trucks?|"
        r"lorr(?:y|ies)|commut",
    ),
    (
        r"maritime|marine|harbou?rs?|vessels?|ships\b|seafar|boats?",
        r"harbou?rs?|ships?\b|boats?|sail(?:ing|ed)?|the sea\b|ferr(?:y|ies)|archipelago",
    ),
    (r"games?\b|gaming|players\b|esports|peli", r"games?\b|gaming|gamer|modd(?:ing|ed)"),
    (
        r"music|audio|podcast|musiikki",
        r"music|band\b|guitar|piano|cello|violin|choir|orchestra|sing(?:ing)?\b|concerts?|audio|"
        r"podcasts?",
    ),
    (
        r"sports?\b|fitness|athletes?|workouts?|wearable|urheilu",
        r"sports?\b|run(?:ning)? (?:a |marathons?|clubs?)|marathon|football|hockey|skiing|"
        r"climb(?:ing)?|(?:coach|train)\w* (?:a |the )?(?:junior|team|kids|children)",
    ),
    (
        r"food|restaurants?|grocer(?:y|ies)|meals?|kitchen|recipes?|ruoka",
        r"food|restaurants?|kitchen|cook(?:ing|ed)?|bak(?:ing|ery)|wait(?:er|ress|ing tables)|"
        r"barista|grocer",
    ),
    (
        r"bank(?:s|ing)?\b|payments?|fintech|insurers?|insurtech|accounting|invoic|pankki",
        r"bank\b|payments?|invoices?|accounting|accounts department|bookkeep|cashier",
    ),
    (
        r"real estate|propert(?:y|ies)|housing|construction|buildings\b|kiinteist|rakenn",
        r"housing|construction (?:site|worker|company)|carpent|renovat|building sites?",
    ),
    (
        r"public sector|municipal|citizens?\b|government|public services?|kunta|julkis",
        r"municipal|public (?:sector|services?|library)|city (?:hall|council)",
    ),
    (
        r"retail|e-?commerce|webshops?|online stores?|fashion|kauppa",
        r"shops?\b|store\b|retail|webshop|sold (?:shoes|clothes|furniture)",
    ),
    (
        r"travell?ers|travel (?:industry|compan|book|tech|app)\w*|airlines?|airports?|aviation|"
        r"hotels?|tourism|matka",
        r"travel(?:led|ling|s)? (?:to|through|across|around)|hotel|(?:tour|tourist) guide|"
        r"flights?|airport",
    ),
    (
        r"agricultur|farm(?:s|ing|ers?)\b|forest(?:ry|s)?\b|timber|maatalous|metsä",
        r"farm(?:s|ing)?\b|forest(?:s|ry)?\b|cows\b",
    ),
    (
        r"news(?:paper|room)?\b|journalis|publishers?|editorial|uutis",
        r"news(?:paper|room)?\b|journalis|student (?:paper|magazine|radio)|wrote for",
    ),
    (r"satellites?|spacecraft|orbit|astro", r"satellites?|astronom|telescope|spacecraft"),
    (
        r"translation|locali[sz]ation|language learning",
        r"translat(?:e|ed|ing|or)\b|learn(?:ing|ed)? languages",
    ),
)
# A field that an ad names less often than this isn't what the employer is about.
OF_THEIR_FIELD = 2


def in_other_words(ad: str, mine: str, ideas: Iterable[Pair]) -> int:
    """How many things both lines are about."""
    return sum(1 for theirs, ours in ideas if theirs.search(ad) and ours.search(mine))


def fields_of(ad: Iterable[str]) -> list[Pair]:
    """What an employer is about, as far as the lines of an ad say it again and again."""
    lines = list(ad)
    return [
        (theirs, ours)
        for theirs, ours in FIELDS
        if sum(len(theirs.findall(line)) for line in lines) >= OF_THEIR_FIELD
    ]
