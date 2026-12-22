"""A made-up person and ad for the tests about letters."""

from careerpilot.letters.claims import Entry, Grounds
from careerpilot.llm.grounding import Line, skills_in

KUURA = "Data engineer, Kuura Retail"
LOIMU = "Backend developer, Loimu"
MAP = "Bus times on a map"
SKILLS = "Python, SQL, Kotlin, Airflow, dbt, PostgreSQL, Docker, Power BI, React, TypeScript"
PROFILE = (
    Line("Tampere, Finland", "Lives in"),
    Line(f"{KUURA} (since 2024-03)"),
    Line("Run 40 nightly Airflow pipelines that fill the sales reports.", KUURA),
    Line("Moved the reports from Excel to Power BI.", KUURA),
    Line("Built a check in Python that stops a pipeline when the numbers look wrong.", KUURA),
    Line(f"{LOIMU} (2021-06 to 2024-02)"),
    Line("Built REST APIs in Kotlin and Spring Boot for the courier app.", LOIMU),
    Line("Cut the order search from 900 ms to 200 ms with a PostgreSQL index.", LOIMU),
    Line("Helped two new developers get started.", LOIMU),
    Line(f"{MAP} (2023)"),
    Line("Shows where the buses of Tampere are, with React, TypeScript and Leaflet.", MAP),
    Line("MSc Computer Science, Tampere University (2019 to 2021)"),
    Line(SKILLS, "Skills"),
    Line("Finnish B1, English C1", "Languages"),
    Line("5 years of related work in all", "Experience"),
)  # fmt: skip
AD = (
    Line("Senior Data Engineer at Tulva Payments Oy in Espoo, Finland"),
    Line("Tulva runs card payments for banks and fintechs in 16 countries.", "The employer"),
    Line("Own our data platform on AWS, with Snowflake, dbt and Airflow", "The work"),
    Line("Build streaming pipelines with Kafka for payment events", "The work"),
    Line("Work with finance and compliance to agree what each number means", "The work"),
    Line("Mentor junior engineers", "The work"),
    Line("3+ years of experience with data pipelines in production", "Must have"),
    Line("Strong Python and SQL", "Must have"),
    Line("Experience with Terraform", "A plus"),
)


def _entry(name: str, known_as: tuple[str, ...], years: float = 0.0) -> Entry:
    return Entry(name, known_as, tuple(line for line in PROFILE if line.where == name), years)


def grounds(*own_words: str, company: str = "Tulva Payments Oy") -> Grounds:
    return Grounds(
        ad=AD,
        whole_ad=AD,
        profile=PROFILE,
        whole_profile=PROFILE,
        own=tuple(Line(text, "Said about this job") for text in own_words),
        skills=skills_in(SKILLS),
        entries=(
            _entry(KUURA, ("Kuura Retail", "Kuura"), 2.8),
            _entry(LOIMU, ("Loimu",), 2.7),
            _entry(MAP, (MAP,)),
        ),
        years=5.0,
        company=company,
    )
