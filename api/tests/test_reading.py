"""Reading ads with rules. The sentences are real, from ads on the boards we follow."""

import pytest

from landswell.reading.blocks import (
    Block,
    Section,
    classify_heading,
    parse_blocks,
    split_sections,
)
from landswell.reading.languages import finnish_need, read_languages
from landswell.reading.requirements import read_requirements, read_seniority
from landswell.reading.skills import (
    catalog,
    find_skills,
    in_a_sentence,
    is_plural,
    skill_named,
    slugify,
    with_implied,
)

# A sentence, the kind of section it's in, and the languages it asks for.
LANGUAGE_CASES = [
    ("Finnish Security and Intelligence Service SUPO, where required).", "must", ""),
    ("We were established in 1995 with strong roots in the Finnish demoscene.", "other", ""),
    ("Finnish language skills", "must", "fi:required"),
    (
        "Fluency in Finnish and English, as many of our customer projects require both languages.",
        "must",
        "fi:required en:required",
    ),
    (
        "Finnish language skills are considered an advantage, as some of our projects are conducted in Finnish.",
        "must",
        "fi:plus",
    ),
    ("Finnish or another Nordic language is considered an advantage.", "must", "fi|other:plus"),
    ("Kommunikoit sujuvasti sekä suomeksi että englanniksi.", "must", "fi:required en:required"),
    ("A fluent level of English (Finnish is considered a plus)", "must", "en:required fi:plus"),
    ("We work in English in Tampere.", "other", "en:required"),
    ("Our team mostly works in Finnish.", "other", "fi:required"),
    ("We work in English, but Finnish is a plus.", "other", "en:required fi:plus"),
    ("We work in Finnish healthcare.", "other", ""),
    ("We work in Helsinki and Tampere.", "other", ""),
    (
        "Experience across multiple sites, countries or cultures; a language of your cluster (Finnish, German, Polish, Japanese, Spanish, Portuguese or Greek) is a plus.",
        "must",
        "fi|de|pl|ja|es|pt|el:plus",
    ),
    ("Knowledge of Finnish Accounting Standards", "must", ""),
    (
        "Strong spoken and written English and C2/near-native proficiency in Finnish",
        "must",
        "en:required fi:required",
    ),
    (
        "Working Language: English (Finnish language skills are not required).",
        "other",
        "en:required fi:not_required",
    ),
    (
        "Finnish and English proficiency, both needed for vendor and building-management liaison and internal reporting.",
        "must",
        "fi:required en:required",
    ),
    (
        "Finnish is not required; any other language our customers work in is a plus.",
        "nice",
        "fi:not_required other:plus",
    ),
    ("Fluency in both English and Finnish is preferable", "must", "en:plus fi:plus"),
    (
        "This position requires Finnish citizenship due to client and security regulations.",
        "must",
        "",
    ),
    (
        "A Finnish-born, global-leading procurement analytics SaaS company, and our European sales team is entering its next growth phase.",
        "other",
        "",
    ),
    ("Puhut ja kirjoitat sujuvasti suomea ja englantia.", "must", "fi:required en:required"),
    ("Sujuvaa suomen kielitaitoa.", "must", "fi:required"),
    (
        "Asiakkaita tavataan tarvittaessa myös heidän luonaan, joten työhön kuuluu jonkin verran matkustamista eri puolille Suomea.",
        "duties",
        "",
    ),
    ("Edellytämme sujuvaa suomen kielen taitoa tehtävänkuvasta johtuen.", "must", "fi:required"),
    (
        "We're looking for a Finnish-speaking SAP Lead Integration Consultant to join our SAP community.",
        "other",
        "fi:required",
    ),
    (
        "your focus will be on the Finnish market, with opportunities to contribute to our international expansion as we grow.",
        "duties",
        "",
    ),
    (
        "Excellent Finnish/Polish and English communication skills - written, verbal, and interpersonal.",
        "must",
        "fi|pl:required en:required",
    ),
    (
        "You are fluent in written and spoken English; Finnish language skills are a plus.",
        "must",
        "en:required fi:plus",
    ),
    (
        "Wolt is a Finnish technology company and we're best known for our food delivery platform.",
        "other",
        "",
    ),
    (
        "Huomioithan, että useat asiakasprojektimme edellyttävät sujuvaa suomen kielen taitoa.",
        "must",
        "fi:plus",
    ),
    (
        "Your spoken and written skills in English are in excellent professional level, Finnish skills are an advantage, because it offers you more project opportunities e.g., in public sector",
        "must",
        "en:required fi:plus",
    ),
    (
        "Please note that some of our current projects require fluency in Finnish.",
        "must",
        "fi:plus",
    ),
    ("Danish, Finnish or Swedish is a plus.", "must", "da|fi|sv:plus"),
    ("A good understanding of Finnish accounting and the monthly close", "must", ""),
    (
        "This role requires native-level German and strong professional English language skills.",
        "must",
        "de:required en:required",
    ),
    ("Second language - Spanish or French preferred", "must", "es|fr:plus"),
    ("Join Wolt as a Serbian-Speaking Support Associate", "other", "sr:required"),
    (
        "Communicate confidently in both English and German, with English serving as the primary company language and German required for local market engagement and relationship management.",
        "must",
        "en:required de:required",
    ),
    (
        "Turning what works into reusable methods: playbooks, templates, French-language content and training.",
        "duties",
        "",
    ),
    ("Preferred: Advanced/Bilingual (B2-C2) Swedish/Norwegian/Danish", "must", "sv|no|da:plus"),
    ("Fluency in Dutch and English, or French and English.", "must", "en:required nl|fr:required"),
    (
        "Supporting engagement with the Estonian, Latvian and Lithuanian ministries of defense and armed forces",
        "duties",
        "",
    ),
    ("Fluency in one or more of Estonian, Latvian, or Lithuanian", "must", "et|lv|lt:required"),
    ("German security clearance (Sicherheitsüberprüfung Ü1/Ü2/Ü3)", "must", ""),
    ("Qualified lawyer in Germany (with strong German law expertise).", "must", ""),
    ("Spanish, for working with local suppliers and facilities", "nice", "es:plus"),
    ("Working English (Spanish helps and isn't required)", "must", "en:required es:plus"),
    (
        "Strong communication skills in English (written & spoken), German is considered a plus.",
        "must",
        "en:required de:plus",
    ),
    (
        "Hands-on knowledge of US export rules (ITAR and EAR) as well as German and EU export controls",
        "must",
        "",
    ),
    (
        "Solid familiarity with the German-speaking market (DACH) and a good understanding of its business culture",
        "must",
        "",
    ),
    ("Speak German, French or another EMEA language", "must", "de|fr|other:required"),
    (
        "In addition to French and English, ability to hold discussions in other languages, such as Spanish, Italian or German, is considered as an advantage",
        "must",
        "fr:required en:required es|it|de:plus",
    ),
    ("Knowledge of or connections within the Portuguese energy market", "must", ""),
    ("Polish, polish, and polish.", "must", ""),
    ("Advise on Swedish and EU payments and open banking regulation, including PSD2", "duties", ""),
    (
        "Professional fluency in English (C1 or above); additional languages such as Spanish or Japanese, and experience sharing knowledge through training or enablement, are a plus",
        "must",
        "en:required es|ja:plus",
    ),
    (
        "additional languages such as Spanish or Japanese, and experience sharing knowledge through training or enablement, are a plus",
        "must",
        "es|ja:plus",
    ),
    (
        "French language proficiency is an advantage, though not a requirement for this role.",
        "must",
        "fr:plus",
    ),
    (
        "Danish-qualified, or qualified elsewhere with strong Danish and a good understanding of the Danish and Nordic legal market.",
        "must",
        "da:required",
    ),
    (
        "Du kan kommunicera på svenska och engelska, i både tal och skrift.",
        "must",
        "sv:required en:required",
    ),
    ("Fließende Deutsch- und Englischkenntnisse", "must", "de:required en:required"),
    ("Du taler og skriver flydende dansk og engelsk", "must", "da:required en:required"),
    (
        "English is our working language, so no Finnish needed",
        "other",
        "en:required fi:not_required",
    ),
    ("You don't need to speak Finnish", "other", "fi:not_required"),
    ("We don't require Finnish, but it helps when dealing with the authorities", "must", "fi:plus"),
    (
        "Other CEE languages - Czech, Slovak, Hungarian, Romanian - are a real advantage.",
        "must",
        "cs:plus sk:plus hu:plus ro:plus",
    ),
    ("Job Title: Sales Specialist (French-Speaking Market, Switzerland)", "other", ""),
    (
        "Helpful, not required: cross-border works council or employment law experience, or proficiency in German, Dutch or French",
        "must",
        "de|nl|fr:plus",
    ),
    (
        "Dqlite is available as a pure C library or through a Go package that we also maintain, and we intend to provide bindings for Python and other languages.",
        "other",
        "",
    ),
    (
        "You are fluent in Georgian language and preferable if you have professional working proficiency in English.",
        "must",
        "ka:required en:plus",
    ),
    (
        "It now covers 40+ languages, including Greek, Hindi and Urdu written in both native and Latin script.",
        "other",
        "",
    ),
    (
        "Professional proficiency in English is required, Norwegian is a big plus!",
        "must",
        "en:required no:plus",
    ),
    ("Edellytämme sujuvaa suomen ja englannin kielen taitoa.", "nice", "fi:required en:required"),
    (
        "You are fluent in Norwegian and English, both spoken and written Experience with CRM tools is an advantage, but not a requirement",
        "must",
        "no:required en:required",
    ),
    (
        "Fluent Dutch is strongly preferred, and excellent English is a must.",
        "must",
        "nl:plus en:required",
    ),
    ("Fluency in English and either French or Dutch.", "must", "en:required fr|nl:required"),
    ("English is the only language you need.", "other", "en:required"),
    ("Good English is enough, while Finnish helps at lunch.", "other", "en:required fi:plus"),
    ("We speak Finnish at lunch, but you don't need it.", "other", "fi:not_required"),
    ("If you also speak German, our customers will thank you.", "other", "de:plus"),
    (
        "You feel at home in a customer's meeting room, in both Finnish and English",
        "must",
        "fi:required en:required",
    ),
    ("Meillä pärjää englannilla, mutta suomi on plussaa.", "other", "en:required fi:plus"),
    ("Hyvä englanti riittää.", "other", "en:required"),
    ("Englannin kielen osaaminen katsotaan eduksi.", "must", "en:plus"),
    ("Suomen suurin ohjelmistotalo", "must", ""),
    (
        "Please submit your application in English. It's our company language.",
        "other",
        "en:required",
    ),
    ("Please submit your application in English.", "other", ""),
]


@pytest.mark.parametrize(("sentence", "section", "expected"), LANGUAGE_CASES)
def test_languages_a_sentence_asks_for(sentence: str, section: str, expected: str) -> None:
    sections = [Section(section, "", 2, [Block("item", sentence)])]  # type: ignore[arg-type]
    found = {f"{'|'.join(need.codes)}:{need.need}" for need in read_languages(sections, "en")}
    assert found == set(expected.split())


@pytest.mark.parametrize(
    ("heading", "kind"),
    [
        ("Who we are looking for", "must"),
        ("What makes you a great fit", "must"),
        ("Our humble expectations", "must"),
        ("You need:", "must"),
        ("You will need", "must"),
        ("We expect", "must"),
        ("You don't need all of these", None),
        ("We hope you have", "must"),
        ("You're someone who", "must"),
        ("You'll do well if you have", "must"),
        ("Essential", "must"),
        ("Core backend experience", "must"),
        ("Cloud expertise", "must"),
        ("Languages", "must"),
        ("We'd also love", "nice"),
        ("Nice-to-haves", "nice"),
        ("Great if you have", "nice"),
        ("And if you also know", "nice"),
        ("Not required, but good to have", "nice"),
        ("It doesn't hurt if you've tried", "nice"),
        ("What would make us even happier", "nice"),
        ("Tällä osaamisella onnistut roolissa", "must"),
        ("Sopisitko joukkoomme?", "must"),
        ("Näillä eväillä menestyt roolissa", "must"),
        ("Hvem leder vi efter?", "must"),
        ("Kehitä osaamistasi", "other"),
        ("Hyödyllistä osaamista", "nice"),
        ("Känner du igen dig i följande?", "must"),
        ("Vi tror att du", "must"),
        ("Nice to have", "nice"),
        ("Bonus points if you have", "nice"),
        ("Katsotaan eduksi", "nice"),
        ("What you'll be doing", "duties"),
        ("Essential duties and responsibilities", "duties"),
        ("The impact you bring to Cognite", "duties"),
        ("Our tech stack", "stack"),
        ("Who we are", "other"),
        ("What we offer", "other"),
        ("Our candidate experience", "other"),
        ("Welcome to Eficode!", "other"),
        ("You are not your job title", "other"),
        ("We'd love to hear from you!", "other"),
        ("Valencia", None),
    ],
)
def test_what_a_heading_introduces(heading: str, kind: str | None) -> None:
    assert classify_heading(heading) == kind


def test_sections_follow_bold_lines_and_smaller_headings() -> None:
    html = (
        "<p>We build games.</p>"
        "<h2>What we're looking for</h2>"
        "<h3>Technical skills</h3><ul><li>Unity and C#</li></ul>"
        "<h3>As a person</h3><ul><li>Curious</li></ul>"
        "<p><strong>Bonus points</strong></p><p>\u2022 Shipped a mobile game</p>"
        "<h2>What we offer</h2><ul><li>Lunch</li></ul>"
    )
    sections = split_sections(parse_blocks(html))
    assert [(s.kind, s.heading, [b.text for b in s.blocks]) for s in sections] == [
        ("other", "", ["We build games."]),
        ("must", "Technical skills", ["Unity and C#"]),
        ("must", "As a person", ["Curious"]),
        ("nice", "Bonus points", ["Shipped a mobile game"]),
        ("other", "What we offer", ["Lunch"]),
    ]


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Python, Go and Rust", ["Python", "Go", "Rust"]),
        ("Go beyond the brief and excel at your craft", []),
        ("Too Good To Go is hiring for go-to-market", []),
        ("C-level buyers, Series C, R&D", []),
        ("Experience with C, C++ or R", ["C", "C++", "R"]),
        ("React Native, React.js and Next.js", ["React Native", "React", "Next.js"]),
        ("React to incidents quickly", []),
        ("Java (Spring, Hibernate), hired for Spring 2027", ["Java", "Spring", "Hibernate"]),
        ("SWIFT payments", []),
        ("CI/CD with GitLab CI/CD", ["CI/CD", "GitLab CI"]),
        (".NET Core and T-SQL", [".NET", "T-SQL"]),
        ("scikit-learn, dbt and K8s", ["scikit-learn", "dbt", "Kubernetes"]),
        ("Senior Go Developer", ["Go"]),
        ("project management, networking and sales", ["Project management", "Networking"]),
        ("prospecting, networking and referrals", []),
    ],
)
def test_skills_in_text(text: str, names: list[str]) -> None:
    assert [found.skill.name for found in find_skills(text)] == names


def test_short_names_in_a_text_about_them() -> None:
    """In a letter to someone who asks for Go, "my first try was in Go" can't be anything else."""

    def named(text: str) -> list[str]:
        about = frozenset({"go", "c"})
        return [found.skill.name for found in find_skills(text, about=about)]

    assert find_skills("My first try was in Go") == []
    assert named("My first try was in Go") == ["Go"]
    assert named("Go is new to me") == ["Go"]
    assert named("Go ahead and ask, or go through it") == []
    assert named("Too Good To Go asked me about C-level reports") == []
    # Nobody has asked for R here.
    assert named("My first try was in R") == []


def test_skills_with_finnish_endings() -> None:
    text = (
        "Kokemusta Javalla, Kotlinilla, C#:lla tai Pythonilla sekä Azuressa, työkokemusta Robot "
        "Frameworkista ja Spring Bootista"
    )
    names = [found.skill.name for found in find_skills(text, "fi")]
    assert names == [
        "Java",
        "Kotlin",
        "C#",
        "Python",
        "Azure",
        "Robot Framework",
        "Spring Boot",
    ]


def test_skill_catalog_holds_together() -> None:
    skills = catalog().skills
    assert all(slug in skills for skill in skills.values() for slug in skill.implies)
    assert skills["cpp"].name == "C++"
    assert slugify("Node.js") == "nodejs"
    assert slugify(".NET") == "dotnet"
    assert skill_named("k8s") is skills["kubernetes"]
    assert skill_named("golang") is skills["go"]
    assert skill_named("Basket weaving") is None
    assert with_implied({"nextjs"}) == {"nextjs", "react", "javascript", "css", "html"}
    assert with_implied({"postgresql"}) == {"postgresql", "relational-databases", "sql"}
    # Nothing leads back to itself, or two skills would be one.
    assert not [slug for slug in skills if slug in with_implied({*skills[slug].implies})]


AD = """
<p>Nosto builds search for shops. We use Python everywhere.</p>
<h2>What you'll do</h2><ul><li>Run our Kubernetes clusters</li></ul>
<h2>What you bring</h2>
<p>We care about the following:</p>
<ul>
<li>5+ years of experience with Python, Go or similar</li>
<li>At least two years with PostgreSQL and AWS</li>
<li>A degree in Computer Science, Statistics or similar</li>
<li>Fluent English; Finnish is a plus</li>
<li>Terraform is a big plus</li>
</ul>
<h2>Nice to have</h2><ul><li>Kafka</li></ul>
<h2>Good to know</h2>
<p>You need a valid work permit for Finland. We are unable to sponsor visas.</p>
<p>A security clearance may be required.</p>
<p>The salary is \u20ac5,000 to \u20ac6,000 a month.</p>
"""


@pytest.mark.parametrize(
    ("name", "inside", "plural"),
    [
        ("Data pipelines", "data pipelines", True),
        ("REST APIs", "REST APIs", True),
        ("Microservices", "microservices", True),
        ("Data analysis", "data analysis", False),
        ("Time series", "time series", False),
        ("Statistics", "statistics", False),
        ("Generative AI", "generative AI", False),
        ("DevOps", "DevOps", False),
        ("NoSQL", "NoSQL", False),
        ("Kubernetes", "Kubernetes", False),
        ("GitHub Actions", "GitHub Actions", False),
    ],
)
def test_names_of_skills_in_a_sentence(name: str, inside: str, plural: bool) -> None:
    assert (in_a_sentence(name), is_plural(name)) == (inside, plural)


def test_a_whole_ad() -> None:
    result = read_requirements("Senior Data Engineer", AD, "en", "Nosto")
    assert [line.text for line in result.must] == [
        "5+ years of experience with Python, Go or similar",
        "At least two years with PostgreSQL and AWS",
        "A degree in Computer Science, Statistics or similar",
        "Fluent English; Finnish is a plus",
    ]
    assert [line.any_of for line in result.must] == [True, False, False, False]
    assert [line.text for line in result.nice] == ["Terraform is a big plus", "Kafka"]
    assert result.years == 5
    assert result.seniority == "senior"
    assert result.finnish == "plus"
    assert {slug for slug, need in result.skills.items() if need == "must"} == {
        "data-engineering",
        "python",
        "go",
        "postgresql",
        "aws",
    }
    assert result.skills["kubernetes"] == "mentioned"
    assert "statistics" not in result.skills
    assert {condition.kind for condition in result.conditions} == {
        "right_to_work",
        "no_support",
        "clearance",
    }


@pytest.mark.parametrize(
    ("language", "line"),
    [
        (
            "fi",
            "Kokemus arkkitehtuurista, tietokannoista, OpenAPI:sta ja IaC:sta katsotaan eduksi.",
        ),
        ("fi", "Katsomme eduksi työehtosopimusten tuntemuksen sekä kokemuksen palkanlaskennasta."),
        ("fi", "Aikaisempi työkokemus korkean tietoturvan projekteista nähdään etuna."),
        ("fi", "Plussaa: kokemus terveydenhuollon tai sosiaalihuollon ohjelmistoista."),
        ("fi", "On hyödyksi, jos olet rakentanut CI/CD-putkia."),
        ("fi", "Kokemusta myynnin tukemisesta; se on hyödyksi, mutta ei pakollista"),
        ("sv", "Erfarenhet av cloud-teknologier (AWS, Azure, Google Cloud) är ett stort plus"),
        ("sv", "Gärna 2 års erfarenhet inom datafältet, gärna som Data Engineer."),
        ("da", "Det er en fordel, hvis du har et netværk fra salg af lignende løsninger."),
        ("en", "Experience working with CRM systems (e.g. Salesforce or Pipedrive) is a plus"),
        ("en", "Experience with log analytics, developer tools, or observability is a plus"),
        ("en", "Programming skills for data analysis and tooling (e.g. Python; C/C++) a plus."),
        ("en", "Terraform isn't required, but it's a plus."),
        ("en", "Experience with dbt, although that's not a must"),
        ("en", "Knowledge of Kubernetes would be great, since we run everything on it"),
        ("en", "Kafka (not required but nice to have)"),
        ("de", "Erfahrung mit Terraform ist von Vorteil."),
    ],
)
def test_lines_that_are_only_a_plus(language: str, line: str) -> None:
    html = f"<h2>What you bring</h2><ul><li>SQL</li><li>{line}</li></ul>"
    result = read_requirements("Developer", html, language)

    assert [found.text for found in result.must] == ["SQL"]
    assert [found.text for found in result.nice] == [line]
    assert {slug for slug, need in result.skills.items() if need == "must"} == {"sql"}


@pytest.mark.parametrize(
    ("line", "must", "nice"),
    [
        (
            "Familiarity with testing and CI/CD. Experience with Infrastructure as Code, such as "
            "Terraform or Bicep, is an advantage.",
            {"ci-cd"},
            {"infrastructure-as-code", "terraform", "bicep"},
        ),
        (
            "An interest in open source and GitLab (Git, DevOps or ALM experience is a bonus).",
            {"gitlab"},
            {"git", "devops"},
        ),
        ("Strong SQL, Go and Rust are a plus", {"sql"}, {"go", "rust"}),
        ("Python for scripts and tools (e.g. pytest; C++ a plus)", {"python"}, {"cpp"}),
        (
            "Infrastructure as code (Pulumi preferred, Terraform also acceptable) and Linux",
            {"infrastructure-as-code", "linux"},
            {"pulumi", "terraform"},
        ),
        (
            "5+ years with cloud infrastructure (AWS required, additional experience with GCP "
            "and Azure is a plus)",
            {"aws"},
            {"google-cloud", "azure"},
        ),
        (
            "Production experience with AWS (preferably together with GCP), including networking "
            "and IAM",
            {"aws", "networking", "identity-and-access-management"},
            {"google-cloud"},
        ),
        ("Strong Linux administration - Ansible preferred", {"linux"}, {"ansible"}),
        ("Services in Kotlin, and some experience with Rust is a plus", {"kotlin"}, {"rust"}),
        ("Python every day, though Kotlin doesn't hurt", {"python"}, {"kotlin"}),
        ("Excel is a must and SQL experience is useful.", {"excel"}, {"sql"}),
    ],
)
def test_lines_that_end_with_a_plus(line: str, must: set[str], nice: set[str]) -> None:
    html = f"<h2>What you bring</h2><ul><li>{line}</li></ul>"
    result = read_requirements("Developer", html, "en")

    assert [found.text for found in result.must] == [line]
    needs = {
        need: {slug for slug, n in result.skills.items() if n == need} for need in ("must", "nice")
    }
    assert must <= needs["must"] and needs["must"].isdisjoint(nice)
    assert needs["nice"] == nice


def test_a_list_with_labels_an_introduction_and_a_word_after_it() -> None:
    html = """
    <h2>What we're looking for</h2>
    <p>We're looking for a data engineer to join our team in Oulu.</p>
    <h3>You'll recognize yourself in this:</h3>
    <ul><li>You've built pipelines that others depend on</li></ul>
    <p>Tools</p>
    <ul><li>SQL and Python</li></ul>
    <p>Experience with Kafka would be great. Coding every day isn't required. Our office has a
    sauna.</p>
    """
    result = read_requirements("Data Engineer", html, "en")

    assert [line.text for line in result.must] == [
        "You've built pipelines that others depend on",
        "SQL and Python",
    ]
    assert [line.text for line in result.nice] == ["Experience with Kafka would be great."]


def test_what_a_finnish_ad_says_before_its_list() -> None:
    html = """
    <h2>Millainen ihminen menestyy meillä?</h2>
    <p>Olemme pieni talo.</p>
    <p>Sinulla on usean vuoden kokemus Azuresta.</p>
    <ul><li>Osaat Pythonia</li></ul>
    """
    result = read_requirements("Kehittäjä", html, "fi")

    assert [line.text for line in result.must] == [
        "Sinulla on usean vuoden kokemus Azuresta.",
        "Osaat Pythonia",
    ]


def test_an_introduction_that_asks_for_something_stays() -> None:
    html = """
    <h2>Who you are</h2>
    <p>We're looking for an analyst with five years of experience in finance.</p>
    <h3>We hope you have</h3>
    <ul><li>Strong SQL</li></ul>
    """
    result = read_requirements("Data Analyst", html, "en")

    assert [line.text for line in result.must] == [
        "We're looking for an analyst with five years of experience in finance.",
        "Strong SQL",
    ]
    assert result.years == 5


@pytest.mark.parametrize(
    ("line", "years"),
    [
        ("At least three years of professional experience", 3),
        ("Vähintään kolmen vuoden kokemus ohjelmistokehityksestä", 3),
        ("Olet tehnyt samankaltaista työtä viisi vuotta", 5),
        ("Minst fem års erfarenhet av systemutveckling", 5),
        ("Mindst to års erfaring med datamodellering", 2),
        ("Mindestens vier Jahre Berufserfahrung", 4),
        ("0.5-5 years of work experience", None),
        ("1.5 to 3 years of work experience", 1),
        ("You grew up with computers", None),
    ],
)
def test_years_in_words(line: str, years: int | None) -> None:
    html = f"<h2>What you bring</h2><ul><li>{line}</li></ul>"
    assert read_requirements("Developer", html, "en").years == years


@pytest.mark.parametrize(
    ("sentence", "condition"),
    [
        ("You need to be allowed to work in Finland already.", "right_to_work"),
        ("We'll help you with the move and the visa.", "support"),
        ("Finnish citizenship, because our customers ask for it", "citizenship"),
        ("Svenskt medborgarskap", "citizenship"),
        ("Finnish citizenship is a plus", None),
    ],
)
def test_conditions_among_the_requirements(sentence: str, condition: str | None) -> None:
    html = f"<h2>What you bring</h2><ul><li>Java</li><li>{sentence}</li></ul>"
    result = read_requirements("Developer", html, "en")
    assert [found.kind for found in result.conditions] == ([condition] if condition else [])


def test_citizens_that_a_company_serves() -> None:
    html = "<h2>About us</h2><p>Half of all Finnish citizens use our app every month.</p>"
    assert read_requirements("Developer", html, "en").conditions == ()


def test_a_language_that_is_only_a_plus() -> None:
    html = "<h2>What you bring</h2><ul><li>Fluent English, (Swiss-)German is a plus</li></ul>"
    result = read_requirements("Developer", html, "en")

    assert [(need.codes, need.need) for need in result.languages] == [
        (("en",), "required"),
        (("de",), "plus"),
    ]


def test_an_ad_in_finnish_implies_finnish() -> None:
    html = "<h2>Odotamme sinulta</h2><ul><li>Vähintään 3 vuoden kokemus Pythonista</li></ul>"
    result = read_requirements("Data-asiantuntija", html, "fi")
    assert result.finnish == "likely"
    assert result.years == 3
    assert result.skills["python"] == "must"
    assert finnish_need(list(result.languages)) == "likely"


def test_a_companys_own_product_is_not_a_skill_the_job_needs() -> None:
    html = "<h2>The role</h2><p>Bring Grafana to more teams, with Kubernetes.</p>"
    assert read_requirements("Engineer", html, "en", "Grafana Labs").skills == {
        "kubernetes": "mentioned"
    }


@pytest.mark.parametrize(
    ("title", "seniority"),
    [
        ("Senior Backend Engineer", "senior"),
        ("Staff Engineer, Platform", "lead"),
        ("Head of Data", "lead"),
        ("Junior Developer", "junior"),
        ("Machine Learning Intern", "intern"),
        ("Internal Tools Engineer", None),
        ("Kokenut Node.js-kehittäjä", "senior"),
        ("Product Manager", None),
    ],
)
def test_seniority_from_the_title(title: str, seniority: str | None) -> None:
    assert read_seniority(title) == seniority
