"""What kind of work a job title stands for, and how close two kinds are.

"Senior Data Engineer, Frederiksberg" and "Data Engineer" are the same kind of work, and a
backend job is closer to both than a sales job is. The titles that people look for and the
titles of ads go through the same rules.
"""

import re
from collections.abc import Iterable
from functools import lru_cache

# Every kind of work, with the name people see.
ROLES: dict[str, str] = {
    "software": "Software",
    "backend": "Backend",
    "frontend": "Frontend",
    "fullstack": "Full stack",
    "mobile": "Mobile",
    "games": "Games",
    "embedded": "Embedded and systems",
    "data_engineering": "Data engineering",
    "data_science": "Data science",
    "analytics": "Analytics",
    "ml": "AI and machine learning",
    "research": "Research",
    "architecture": "Architecture",
    "cloud": "Cloud and DevOps",
    "security": "Security",
    "testing": "Testing",
    "it": "IT and technical support",
    "solutions": "Solutions and consulting",
    "tech_lead": "Engineering management",
    "hardware": "Hardware",
    "engineering": "Other engineering",
    "product": "Product",
    "project": "Project and delivery",
    "design": "Design and writing",
    "sales": "Sales",
    "marketing": "Marketing",
    "customers": "Customer service",
    "operations": "Business and operations",
    "people": "People and recruiting",
    "finance": "Finance",
    "legal": "Legal",
}

# The kinds in the order the Jobs page offers them, a few to a choice.
KINDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "software": (
        "Software",
        (
            "software",
            "backend",
            "frontend",
            "fullstack",
            "mobile",
            "games",
            "architecture",
            "engineering",
        ),
    ),
    "data": ("Data and AI", ("data_engineering", "data_science", "analytics", "ml", "research")),
    "cloud": ("Cloud and DevOps", ("cloud",)),
    "security": ("Security", ("security",)),
    "testing": ("Testing", ("testing",)),
    "hardware": ("Embedded and hardware", ("embedded", "hardware")),
    "solutions": ("Solutions and support", ("solutions", "it")),
    "leading": ("Product and leadership", ("product", "project", "tech_lead")),
    "design": ("Design and writing", ("design",)),
    "business": (
        "Business roles",
        ("sales", "marketing", "customers", "operations", "people", "finance", "legal"),
    ),
}

# How much of one kind of work carries over to another, from 0 to 1. Pairs that aren't here
# have nothing in common. Each pair is written once.
_CLOSENESS: dict[str, dict[str, float]] = {
    "software": {
        "backend": 1, "fullstack": 1, "frontend": 0.9, "architecture": 0.7, "mobile": 0.7,
        "data_engineering": 0.65, "ml": 0.65, "cloud": 0.65, "embedded": 0.45, "games": 0.45,
        "testing": 0.45, "solutions": 0.45, "security": 0.45, "tech_lead": 0.4, "it": 0.35,
        "data_science": 0.35, "research": 0.3, "analytics": 0.25, "product": 0.2, "project": 0.2,
        "hardware": 0.1, "design": 0.1, "engineering": 0.55,
    },
    "backend": {
        "fullstack": 0.9, "data_engineering": 0.65, "architecture": 0.65, "cloud": 0.65,
        "ml": 0.6, "frontend": 0.5, "mobile": 0.5, "testing": 0.4, "embedded": 0.4,
        "games": 0.4, "security": 0.45, "solutions": 0.45, "tech_lead": 0.4, "it": 0.3,
        "data_science": 0.3, "research": 0.25, "analytics": 0.2, "product": 0.15, "project": 0.15,
        "engineering": 0.5,
    },
    "frontend": {
        "fullstack": 0.9, "mobile": 0.7, "design": 0.35, "testing": 0.4, "games": 0.4,
        "architecture": 0.4, "solutions": 0.35, "tech_lead": 0.4, "cloud": 0.25, "product": 0.2,
        "it": 0.25, "data_engineering": 0.2, "ml": 0.2, "analytics": 0.2, "project": 0.15,
    },
    "fullstack": {
        "mobile": 0.65, "architecture": 0.65, "cloud": 0.55, "data_engineering": 0.5, "ml": 0.5,
        "testing": 0.45, "solutions": 0.45, "tech_lead": 0.4, "security": 0.4, "games": 0.4,
        "embedded": 0.35, "it": 0.35, "data_science": 0.25, "analytics": 0.2, "design": 0.15,
        "product": 0.2, "project": 0.15, "engineering": 0.5,
    },
    "mobile": {"games": 0.5, "testing": 0.35, "embedded": 0.35, "tech_lead": 0.35, "design": 0.2},
    "games": {"design": 0.3, "embedded": 0.35, "product": 0.2, "project": 0.2, "ml": 0.2},
    "embedded": {
        "hardware": 0.5, "security": 0.35, "cloud": 0.35, "testing": 0.35, "research": 0.25,
        "architecture": 0.35, "it": 0.25, "engineering": 0.55,
    },
    "data_engineering": {
        "ml": 0.7, "data_science": 0.6, "analytics": 0.6, "architecture": 0.6, "cloud": 0.55,
        "solutions": 0.45, "tech_lead": 0.35, "testing": 0.3, "research": 0.3, "it": 0.3,
        "security": 0.25, "product": 0.15, "project": 0.15, "engineering": 0.45,
    },
    "data_science": {
        "ml": 0.85, "analytics": 0.75, "research": 0.65, "solutions": 0.3, "finance": 0.15,
        "product": 0.2, "architecture": 0.25, "tech_lead": 0.25,
    },
    "analytics": {
        "product": 0.3, "finance": 0.3, "operations": 0.25, "solutions": 0.35, "ml": 0.4,
        "research": 0.35, "marketing": 0.2, "project": 0.2, "it": 0.25, "architecture": 0.25,
    },
    "ml": {
        "research": 0.65, "architecture": 0.55, "solutions": 0.45, "cloud": 0.45, "tech_lead": 0.35,
        "testing": 0.25, "security": 0.25, "product": 0.2, "it": 0.25, "engineering": 0.45,
    },
    "research": {"hardware": 0.3, "solutions": 0.15, "product": 0.15},
    "architecture": {
        "solutions": 0.75, "tech_lead": 0.65, "cloud": 0.7, "security": 0.5, "project": 0.3,
        "product": 0.3, "it": 0.4,
    },
    "cloud": {
        "security": 0.55, "it": 0.6, "solutions": 0.55, "tech_lead": 0.4, "testing": 0.35,
        "engineering": 0.5,
    },
    "security": {"it": 0.45, "solutions": 0.4, "testing": 0.35, "tech_lead": 0.3, "legal": 0.15},
    "testing": {"it": 0.45, "hardware": 0.25, "solutions": 0.3, "project": 0.3, "tech_lead": 0.25},
    "it": {"solutions": 0.6, "customers": 0.4, "operations": 0.3, "project": 0.25},
    "solutions": {
        "sales": 0.4, "project": 0.45, "product": 0.35, "customers": 0.35, "tech_lead": 0.35,
    },
    "tech_lead": {"project": 0.5, "product": 0.45},
    "hardware": {"project": 0.15, "tech_lead": 0.2, "it": 0.15, "engineering": 0.6},
    "engineering": {"testing": 0.4, "solutions": 0.4, "it": 0.4, "tech_lead": 0.3, "research": 0.3},
    "product": {
        "project": 0.65, "design": 0.45, "marketing": 0.35, "operations": 0.35, "sales": 0.2,
    },
    "project": {"operations": 0.5, "customers": 0.25, "people": 0.15},
    "design": {"marketing": 0.35},
    "sales": {"marketing": 0.45, "customers": 0.55, "operations": 0.35},
    "marketing": {"customers": 0.25, "operations": 0.3, "people": 0.15},
    "customers": {"operations": 0.5, "people": 0.2},
    "operations": {"people": 0.4, "finance": 0.45, "legal": 0.2},
    "finance": {"legal": 0.3, "people": 0.2},
    "people": {"legal": 0.2},
}  # fmt: skip

_AI = (
    r"(?:gen(?:erative)?[ -]?ai|ai|ml|ai ?/ ?ml|llms?|machine learning|deep learning|nlp|"
    r"agentic|agents?|computer vision|mlops|tekoäly\w*|maskininlärning\w*)"
)
_MAKER = (
    r"(?:\w+ ){0,2}(?:engineer|engineering|developer|programmer|specialist|consultant|lead|"
    r"expert|architect|scientist|researcher)"
)


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w-])(?:{'|'.join(patterns)})(?!\w)", re.IGNORECASE)


# The first of these that fits decides alone: a recruiter for engineers is a recruiter.
_ALONE: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("it", _any(
        r"(?:technical |application |product |it |cloud |site |database )?support "
        r"(?:engineer|developer)\w*", r"technical support(?: \w+)*", r"it support(?: \w+)*",
        r"help ?desk\w*", r"service desk\w*",
        r"it (?:specialist|administrator|manager|engineer|technician|lead|operations|partner)",
        r"corporate (?:it|systems) \w+", r"system administrator\w*", r"systems administrator\w*",
        r"m365\S*", r"it-(?:tuki|asiantuntija)\w*", r"järjestelmäasiantuntija\w*",
        r"workplace (?:technology|systems) \w+", r"it end user services",
        r"(?:jira|atlassian|salesforce|netsuite|sap|crm|erp|business applications?) "
        r"(?:administrator|specialist)\w*",
    )),
    ("solutions", _any(
        r"(?:pre-?)?sales engineer\w*", r"pre-?sales(?: \w+)*",
        r"(?:solutions?|customer|field|implementation|deployment) "
        r"(?:engineer|architect|consultant|specialist|developer)\w*", r"solutions? sales architect",
        r"integrations? (?:engineer|architect|consultant|specialist)\w*",
        r"forward[- ]deployed(?: \w+)*", r"implementation \w+",
        r"(?:(?:technical|technology|tech|software|application|data|bi|cloud|it|analytics|digital|"
        r"atlassian|sap|business process|\w+ management|senior|experienced|lead) )+consultants?",
        r"(?:technical platform|data|technology) advisor\w*", r"professional services(?: \w+)*",
        r"gtm,? (?:ai )?engineer\w*", r"ai gtm engineer\w*", r"(?:business )?value engineer\w*",
        r"(?:technical|customer) (?:account manager|success engineer)\w*", r"tekninen konsultti\w*",
        r"\w*konsult(?:ti|tin)?",
    )),
    ("people", _any(
        r"(?:\w+ )?recruit\w*", r"(?:\w+ )?hiring(?: \w+)*", r"talent(?: \w+)*",
        r"hr(?:is)?(?: \w+)*", r"human resources", r"people technology(?: \w+)*",
        r"payroll(?: \w+)*", r"(?:total )?rewards?(?: \w+)*", r"compensation(?: \w+)*",
        r"people (?:&|and|ops|operations|partner|experience|business|lead|manager|team|"
        r"analy(?:st|tics)|advisors?|associate|services)", r"(?:s?vp|chief) people\w*",
        r"employee relations(?: \w+)*", r"employer brand\w*", r"workforce \w+",
        r"learning (?:&|and) development(?: \w+)*", r"rekrytoi\w*", r"rekryter\w*",
        r"henkilöstö\w*", r"palkanlask\w*",
    )),
    ("legal", _any(
        r"(?:\w+ )?counsel", r"legal(?: \w+)*", r"lawyer\w*", r"paralegal\w*", r"attorney\w*",
        r"jurist\w*", r"lakimies\w*", r"compliance (?:officer|manager|specialist|lead|analyst)",
        r"privacy (?:officer|manager|specialist|lead)", r"contracts? manager",
    )),
    ("finance", _any(
        r"account(?:ant|ing)(?: \w+)*", r"(?:\w+ )?controller", r"finance(?: \w+)*",
        r"financial(?: \w+)*", r"treasury(?: \w+)*", r"tax(?: \w+)*", r"(?:internal )?audit\w*",
        r"accounts? (?:payable|receivable)(?: \w+)*", r"fp&a(?: \w+)*", r"bookkeep\w*",
        r"kirjanpit\w*", r"talous\w*", r"(?:strategic )?procurement(?: \w+)*", r"purchas\w+",
        r"credit (?:risk|analyst|manager)", r"investor relations(?: \w+)*",
        r"billing (?:specialist|manager|analyst|operations)", r"buyer", r"aml(?: \w+)*",
        r"(?:fraud|risk) analyst\w*", r"deal desk(?: \w+)*",
    )),
    ("marketing", _any(
        r"(?:\w+ )*marketing(?: \w+)*",
        r"brand (?:\w+ )?(?:manager|lead|director|designer|strategist)",
        r"communications?(?: \w+)*", r"content(?: \w+)*", r"social media(?: \w+)*", r"seo(?: \w+)*",
        r"public relations", r"pr manager", r"community (?:\w+ )?(?:manager|lead|specialist)",
        r"(?:field |live )?events? (?:\w+ )?(?:manager|lead|specialist|coordinator)",
        r"demand gen\w*(?: \w+)*", r"growth (?:manager|lead|specialist|associate|marketer)",
        r"performance marketer\w*", r"ads specialist", r"copywriter\w*", r"editor\w*",
        r"campaign\w*(?: \w+)*", r"evangelist", r"developer (?:advocate|relations)(?: \w+)*",
        r"markkinoin\w*", r"viestin\w*",
    )),
    ("design", _any(
        r"(?:\w+ )*designer\w*", r"(?:\w+ )*artist\w*", r"ux(?:/ui)?(?: \w+)*", r"ui artist",
        r"animator\w*", r"illustrator\w*", r"art(?:istic)? director", r"creative \w+",
        r"product design(?: \w+)*", r"design (?:lead|manager|director|system\w*)",
        r"head of design", r"technical (?:writer|author)\w*", r"muotoil\w*",
        r"(?:\w+ )*(?:design|user|ux) research\w*(?: \w+)*",
    )),
    ("sales", _any(
        r"(?:\w+ )*sales(?: \w+)*",
        r"(?:\w+ )*account (?:executive|manager|management|director|lead|partner)\w*",
        r"business develop\w*(?: \w+)*", r"[bs]dr",
        r"(?:\w+ )?(?:partnerships?|alliances?)(?: \w+)*",
        r"(?:channel |strategic |technology )?partner (?:manager|development|lead|director|"
        r"success|sales)(?: \w+)*", r"(?:chief )?revenue(?: \w+)*", r"commercial(?: \w+)*",
        r"(?:contract )?renewals?(?: \w+)*", r"gtm(?: \w+)*", r"go[- ]to[- ]market(?: \w+)*",
        r"merchant(?: \w+)*", r"\w*säljare", r"\w*myy(?:nti|jä)\w*", r"asiakkuus\w*",
        r"tele-?sales(?: \w+)*", r"développement des ventes", r"desarrollo de ventas",
        r"\w* ?sprzedaży", r"rvp",
        r"(?:regional|country|area) (?:vice president|director|manager|lead)", r"bid manager",
        r"key account\w*(?: \w+)*",
    )),
    ("customers", _any(
        r"customer (?:success|support|service|experience|care|operations|onboarding)(?: \w+)*",
        r"(?:\w+ )?(?:support|service) (?:specialist|agent|associate|representative|advisor|lead|"
        r"manager)", r"player support(?: \w+)*", r"onboarding(?: \w+)*", r"asiakaspalvel\w*",
        r"kundtjänst\w*", r"support associate\w*",
    )),
    ("tech_lead", _any(
        r"(?:\w+ )?engineering (?:manager|director|lead|team lead)\w*",
        r"(?:manager|director|head|vp|vice president),? (?:of )?(?:\w+ )?(?:engineering|software|"
        r"technology|development)", r"cto", r"chief technology officer",
        r"(?:software |development |engineering |r&d )manager",
        r"(?:head|vp|director) of (?:engineering|technology|development|r&d|platform|"
        r"infrastructure|" r"data|ai)", r"\w+ engineering manager", r"tech(?:nology)? director",
    )),
    ("project", _any(
        r"(?:\w+ )?(?:project|program|programme|delivery|release) (?:manager|lead|director|"
        r"coordinator|management)\w*", r"scrum master\w*", r"agile coach\w*", r"pmo(?: \w+)*",
        r"projekt(?:i|ledare|in)\w*", r"(?:project|program) \w+", r"chief of staff",
    )),
    ("product", _any(
        r"(?:\w+ )?product (?:manager|owner|lead|director|management|specialist|operations|"
        r"strategist)\w*", r"(?:head|director|s?vp|manager) of product\w*",
        r"tuotepäällik\w*", r"tuoteomistaja\w*", r"chief product officer",
        r"produkt(?:chef|ägare)\w*",
    )),
    ("hardware", _any(
        r"(?:mechanical|rf|optical|thermal|electronics?|electrical|satellite|harness|avionics|"
        r"telescopes?|lab|production|propulsion|quality assurance|quantum|ait|aocs)(?: \w+){0,3} "
        r"(?:engineer|technician|specialist|lead|designer|architect)\w*", r"(?:\w+ )*technician\w*",
        r"supplier quality(?: \w+)*", r"electronics(?: \w+)*",
        r"(?:manufacturing|industriali[sz]ation) engineer\w*", r"mechanic\w*",
    )),
    ("testing", _any(
        r"qa(?: \w+)*", r"quality assurance(?: \w+)*",
        r"(?:\w+ )*test(?:er|ing)?s? "
        r"(?:engineer|automation|lead|manager|developer|specialist|analyst)\w*(?: \w+)*",
        r"tester\w*", r"sdet", r"(?:engineer|developer) in test", r"testaaja\w*", r"testi\w*",
        r"testaus\w*", r"testare\w*", r"software quality(?: \w+)*",
    )),
)  # fmt: skip

# Several of these can fit one title: "Backend / Data Engineer".
_TOGETHER: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("security", _any(
        r"(?:\w+ )?security(?: \w+)*", r"cyber\w*(?: \w+)*", r"penetration tester", r"pentester",
        r"(?:app|dev|info)sec(?: \w+)*", r"grc(?: \w+)*", r"threat \w+", r"tietoturva\w*",
        r"detection (?:&|and) response(?: \w+)*", r"kyber\w*", r"vulnerability \w+",
        r"cryptograph\w+(?: \w+)*", r"iam(?: \w+)*",
    )),
    ("ml", _any(
        r"(?:ai|ml|tekoäly|koneoppimis)-?(?:kehittäj|insinöör|asiantuntij|utvecklare|ingenjör)\w*",
        rf"{_AI} {_MAKER}\w*", r"prompt engineer\w*", r"(?:applied )?ai (?:principal|research\w*)",
        r"image processing(?: \w+)*",
        rf"(?:engineer|developer|scientist|architect)\w*(?: \w+)?,? {_AI}",
    )),
    ("data_science", _any(
        r"data scien\w+", r"applied scientist\w*", r"decision scientist\w*", r"statistic\w+",
        r"quant(?:itative)? (?:analyst|researcher|developer)\w*", r"datatiet\w*",
    )),
    ("data_engineering", _any(
        r"data(?:[ -]?(?:platform|warehouse|infrastructure|management|integration|ops|pipeline|"
        r"lake))? " r"(?:engineer|developer|architect|specialist|modell?er)\w*",
        r"data engineering(?: \w+)*", r"analytics engineer\w*", r"etl(?: \w+)*",
        r"databricks(?: \w+)*", r"snowflake(?: \w+)*",
        r"data (?:bootcamp|& integrations?(?: \w+)*)",
        r"data-?(?:insinööri|arkkitehti|ingenjör|ingeniør)\w*", r"tietoalusta\w*",
        r"big data(?: \w+)*", r"data (?:platform|infrastructure)\w*",
    )),
    ("analytics", _any(
        r"(?:data|business|bi|product|marketing|growth|insights?|reporting|game|web|"
        r"operations) analy(?:st|tics)\w*(?: \w+)*", r"business intelligence(?: \w+)*",
        r"(?:power )?bi[ -]?(?:developer|engineer|specialist|lead|kehittäj|utvecklare)\w*",
        r"analytics(?: \w+)*",
        r"analyst\w*", r"analyy\w*", r"analytik\w*", r"analyskonsult\w*",
        r"data-?analy\w*",
    )),
    ("mobile", _any(
        r"android(?: \w+)*", r"ios(?: \w+)*", r"mobile(?: \w+)*", r"flutter(?: \w+)*",
        # "Java/Kotlin" is for servers.
        r"react native(?: \w+)*", r"swift(?: \w+)*", r"(?<!java/)kotlin(?!/java)(?: \w+)*",
    )),
    ("games", _any(
        r"game(?:play)?s? (?:programmer|developer|engineer|director|lead)\w*", r"unity(?: \w+)*",
        r"unreal(?: \w+)*", r"(?:game )?server programmer",
        r"(?:game|level|combat|graphics|engine) programmer", r"(?:technical )?producer\w*",
    )),
    ("embedded", _any(
        r"embedded(?: \w+)*", r"firmware(?: \w+)*", r"fpga(?: \w+)*", r"(?:linux )?kernel(?: \w+)*",
        r"device drivers?(?: \w+)*", r"rtos(?: \w+)*",
        r"(?:low[- ]level|systems) (?:software|programmer)(?: \w+)*", r"compiler(?: \w+)*",
        r"bootloader(?: \w+)*", r"sulautet\w*", r"flight software(?: \w+)*",
        r"linux (?:\w+ )?(?:engineer|developer)", r"ubuntu(?: \w+)*",
    )),
    ("cloud", _any(
        r"dev(?:sec)?ops(?: \w+)*", r"sre", r"site reliability(?: \w+)*",
        r"(?:cloud|azure|aws|gcp|google cloud|kubernetes|infrastructure|platform|network|storage|"
        r"observability)"
        r"(?: \w+){0,2} (?:engineer|architect|specialist|developer|administrator|expert|lead)\w*",
        r"(?:cloud|platform|infrastructure) engineering", r"(?:kubernetes|infrastructure)(?: \w+)*",
        r"^platform(?: teams?| org\w*)?$",
        r"finops(?: \w+)*", r"pilvi\w*", r"virtuali[sz]ation(?: \w+)*",
    )),
    ("architecture", _any(
        r"(?:software|enterprise|technical|system|systems|integration|application|chief|lead|it|"
        r"java|\.net) " r"architect\w*", r"\w*arkkitehti\w*", r"\w*arkitekt\w*", r"architect\w*",
    )),
    ("frontend", _any(
        r"front[- ]?end(?: \w+)*", r"web (?:developer|engineer|ui)\w*",
        r"ui (?:engineer|developer)\w*",
        r"(?:react|angular|vue|javascript|typescript)(?:\.?js)?(?: \w+)*", r"webbutvecklare\w*",
    )),
    ("fullstack", _any(r"full[- ]?stack(?: \w+)*")),
    ("backend", _any(
        r"back[- ]?end(?: \w+)*",
        r"(?:java|golang|go|python|rust|elixir|php|ruby|scala|c\+\+|c#|\.net|node(?:\.?js)?|"
        r"server|api|microservices?|distributed systems?|databases?|elasticsearch|storage)"
        r"(?: \w+){0,2} "
        r"(?:engineer|developer|programmer|lead)\w*", r"distributed systems?(?: \w+)*",
        r"(?:java|node\.?js|python|\.net)[- ]?\w*(?:kehittäjä|utvecklare)\w*",
    )),
    ("hardware", _any(
        r"(?:hardware|electronics?|electrical|mechanical|rf|radio frequency|optical|"
        r"optomechanical|thermal|pcb|asic|analog|power|"
        r"manufacturing|process|materials?|antenna|payload|propulsion|avionics|spacecraft|"
        r"satellite|"
        r"quantum|cryogenic\w*|microwave|laser|structural|structures?|radar|sensor|aoc?s|gnc|ait|"
        r"industrial|"
        r"automotive|robotics?|mechatronics?|calibration|assembly|production|quality|system|"
        r"systems|space|field|test)"
        r"(?: \w+){0,3} (?:engineer|technician|designer|architect|specialist|lead|scientist)\w*",
        r"(?:electronics|mechanical|optical|hardware)(?: \w+)*", r"technician\w*", r"mechanic\w*",
        r"supplier quality(?: \w+)*",
    )),
    ("research", _any(
        r"(?:\w+ )*research(?:er)?(?: \w+)*", r"(?<!data )(?<!applied )(?<!decision )scientist\w*",
        r"phd(?: \w+)*", r"post-?doc\w*(?: \w+)*", r"physicist\w*", r"tutkija\w*", r"forskare\w*",
        r"thesis(?: \w+)*",
    )),
    ("software", _any(
        r"(?:\w+ )?software(?: \w+)*", r"(?:\w+ )?developer\w*", r"programmer\w*", r"coder\w*",
        r"product engineer\w*",
        r"(?:founding|lead|staff|principal|applications?|technical|growth|"
        r"automation|tooling|build|release|performance|web|core|systems?) engineer\w*",
        r"\w*ohjelmisto\w*", r"\w*kehittäjä\w*", r"\w*utvecklare\w*", r"\w*udvikler\w*",
        r"\w*entwickler\w*", r"tech(?:nical)? lead\w*", r"charm(?: \w+)*",
    )),
)  # fmt: skip

# These only decide when nothing above does.
_LAST: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("operations", _any(
        r"operations?(?: \w+)*",
        r"(?:\w+ )*(?:manager|coordinator|assistant|associate|supervisor|"
        r"administrator|planner|director|president|intern|trainee|officer|specialist|partner|"
        r"advisor|"
        r"representative|owner|strategist|practitioner|lead|leader|head|principal|pilot|rvp|"
        r"svp)\w*", r"(?:head|director) of (?:\w+ ?)+", r"logistic\w*(?: \w+)*", r"supply(?: \w+)*",
        r"warehouse(?: \w+)*", r"store(?: \w+)*", r"grocery(?: \w+)*", r"facilit\w+(?: \w+)*",
        r"workplace(?: \w+)*", r"office(?: \w+)*", r"courier\w*", r"strategy(?: \w+)*",
        r"picker\w*", r"shift(?: \w+)*",
    )),
    ("engineering", _any(
        r"(?:\w+ )*engineer\w*", r"insinööri\w*", r"ingenjör\w*",
    )),
)  # fmt: skip

# A consultant or a solutions engineer works in a field, and the title often names it. So does
# the title of someone who does research on machine learning.
_FIELDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ml", _any(
        r"(?:gen ?)?ai", r"ml(?:ops)?", r"llms?", r"(?:machine|deep|reinforcement|robot) learning",
        r"computer vision", r"nlp", r"tekoäly\w*",
    )),
    ("data_engineering", _any(r"data", r"databricks", r"snowflake")),
    ("analytics", _any(r"analytics", r"(?:power )?bi", r"analyskonsult\w*")),
    ("cloud", _any(r"cloud", r"azure", r"aws", r"kubernetes", r"devops", r"pilvi\w*")),
    ("security", _any(r"(?:cyber)?security", r"tietoturva\w*")),
    ("software", _any(r"software", r"integrations?", r"java", r"\.net", r"ohjelmisto\w*")),
)  # fmt: skip

# Kinds of software developers.
_DEVELOPERS = frozenset({"backend", "frontend", "fullstack", "mobile", "embedded", "games"})

# "Recruiter, Engineering" is about recruiting: the first part that names a kind decides.
_SELLS = re.compile(r"\bsales\b", re.IGNORECASE)
_BREAK = re.compile(r" (?:[|@:\u2013\u2014-]|at|in|for|to|till|i) |[,(\[|]|: ", re.IGNORECASE)
# Longer than any title, and a guard against texts that are made to keep us busy.
_LONGEST = 300


@lru_cache(maxsize=4096)
def roles_in(title: str) -> tuple[str, ...]:
    """The kinds of work a title names, or nothing when the rules don't know it."""
    # Finnish joins a name of two words with a hyphen after the space: "Power BI -kehittäjä".
    title = re.sub(r"\s-(?=\w)", " ", " ".join(title[:_LONGEST].split()))
    parts = [part.strip() for part in _BREAK.split(title) if part.strip()]
    for index, part in enumerate([*parts, title]):
        found = _match(part, _ALONE)[:1] or _specific(_match(part, _TOGETHER))
        if found == ("solutions",) and not _SELLS.search(title):
            return tuple(dict.fromkeys([*found, *_match(title, _FIELDS)]))
        if found == ("research",) and "ml" in _match(title, _FIELDS):
            return ("research", "ml")
        if found == ("software",):
            # "Software Engineer, Data Platform" says more after the break.
            later = [_specific(_match(other, _TOGETHER)) for other in parts[index + 1 :]]
            more = dict.fromkeys(role for roles in later for role in roles)
            # "Software Engineer (Frontend)" is a frontend job and nothing else.
            return tuple(more) if _DEVELOPERS & more.keys() else tuple({"software": None} | more)
        if found:
            return found
    for part in [*parts, title]:
        if found := _match(part, _LAST):
            return found[:1]
    return ()


def _match(part: str, rules: tuple[tuple[str, re.Pattern[str]], ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(role for role, pattern in rules if pattern.search(part)))


def _specific(roles: tuple[str, ...]) -> tuple[str, ...]:
    """Mobile developers make software too, but "mobile" says more. "Kubernetes Software
    Engineer" and "Systems Engineer" are less clear, so those stay both."""
    if set(roles) <= {"software", "cloud", "hardware"}:
        return roles
    return tuple(role for role in roles if role != "software")


def closeness(wanted: Iterable[str], offered: Iterable[str]) -> float | None:
    """How close the work on offer is to the work someone wants, or None if either is unknown."""
    wanted = tuple(wanted)
    best = [max((_close(ours, theirs) for ours in wanted), default=None) for theirs in offered]
    known = [value for value in best if value is not None]
    if not known:
        return None
    # A title that names two kinds counts for the better one, less if the other is far off.
    return (max(known) + sum(known) / len(known)) / 2


def _close(one: str, other: str) -> float:
    if one == other:
        return 1.0
    return max(_CLOSENESS.get(one, {}).get(other, 0), _CLOSENESS.get(other, {}).get(one, 0))
