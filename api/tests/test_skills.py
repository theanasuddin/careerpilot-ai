"""The list of skills: what it finds in a text, and what it makes of the names people type."""

import pytest

from landswell.matching import related
from landswell.matching.related import (
    comes_from,
    is_known,
    is_nearly_known,
    names_for,
    nearest,
    once_each,
    unmet,
    with_wholes,
    without_examples,
)
from landswell.profile.shapes import tidy_skills
from landswell.reading.requirements import read_requirements, title_skills
from landswell.reading.skills import (
    MAX_WORDS,
    catalog,
    find_skills,
    group_of,
    meant_by,
    skill_named,
    well_written,
    with_implied,
)


def names_in(text: str, *, title: bool = False) -> list[str]:
    return [found.skill.name for found in find_skills(text, title=title)]


def test_one_line_has_one_meaning() -> None:
    known = catalog()
    shared = {
        key: {form.skill.name for form in forms}
        for key, forms in known.forms.items()
        if len({form.skill.slug for form in forms}) > 1
    }
    # Their capitals tell them apart: LoRa is a radio network and SoC a chip.
    assert shared == {
        "lora": {"LoRA", "LoRaWAN"},
        "soc": {"Security operations", "System on chip"},
    }
    assert [
        name for skill in known.skills.values() if skill_named(name := skill.name) != skill
    ] == []
    assert [key for key in known.forms if len(key.split()) > MAX_WORDS] == []


@pytest.mark.parametrize(
    ("text", "names"),
    [
        # Each of these once stood for something else.
        ("AWS Lambda and Azure Functions", ["AWS Lambda", "Azure Functions"]),
        ("message queues and vector databases", ["Message queues", "Vector databases"]),
        ("AWS (EC2, S3, RDS)", ["AWS", "Amazon EC2", "Amazon S3", "Amazon RDS"]),
        ("Vitest or Jest, with GitHub", ["Vitest", "Jest", "GitHub"]),
        ("LoRA adapters", ["LoRA"]),
        ("sensors on LoRa or LoRaWAN", ["LoRaWAN", "LoRaWAN"]),
        ("strong Linux administration skills", ["Linux"]),
        ("NIS2, DORA", ["NIS2", "Digital Operational Resilience Act"]),
        ("work in a SOC, and SOC 1 or SOC 2 audits", ["Security operations", "SOC 2"]),
        ("SOC/SOH estimation for batteries", []),
        ("a USB-C port, the Vega-C and the Electron", []),
        ("Languages:\n-C\n-Python", ["C", "Python"]),
        ("Objective-C, Embedded-C and C-programming", ["Objective-C", "Embedded C", "C"]),
        ("records for the PLC and its subsidiaries", []),
        ("PLC and SCADA, or Siemens PLCs", ["PLC", "SCADA", "PLC"]),
        ("mobile device management (MDM), and MDM (Jamf, Intune)", [
            "Device management", "Jamf", "Microsoft Intune",
        ]),
        ("MDM and data governance", ["Master data management", "Data governance"]),
        ("OCI containers", ["Containers"]),
        ("UK GAAP, or US GAAP", ["GAAP", "US GAAP"]),
        # With their numbers.
        ("Vue3, Python3.12, Java 17 and .NET 8", ["Vue", "Python", "Java", ".NET"]),
        ("ISO26262, SOC2 and ISO/IEC 27001:2022", ["ISO 26262", "SOC 2", "ISO 27001"]),
        ("English C1, Go1, #LI-JS1 #LI-ML", []),
        ("DORA metrics with Grafana", ["Grafana"]),
        ("metrics such as DORA, and product analytics", ["Product analytics"]),
        # Everyday words, and other languages.
        ("PyTorch, JAX or tools like them", ["PyTorch", "JAX"]),
        ("Google OR-Tools and Gurobi", ["OR-Tools", "Gurobi"]),
        ("after effects of the move, and Adobe After Effects", ["After Effects"]),
        ("platforme som eks. Microsoft", []),
        ("EKS, AKS or GKE", [
            "Amazon EKS", "Azure Kubernetes Service", "Google Kubernetes Engine",
        ]),
        ("have is i maven, og byg med Maven", ["Maven"]),
        ("get to know your customers", []),
        ("KYC and AML checks", ["Know your customer", "Anti-money laundering"]),
        ("you feast on data at the apex of the market", []),
        ("Salesforce: Apex, Flow", ["Salesforce", "Apex"]),
        ("feature stores (Vertex AI, Feast)", ["Feature stores", "Vertex AI", "Feast"]),
        ("Elixir and Phoenix", ["Elixir", "Phoenix"]),
        ("our office in Phoenix, Arizona", []),
        # A name whose words stand apart.
        ("Data engineering and science", ["Data engineering", "Data science"]),
        ("a degree in data and computer science", ["Data science"]),
        ("data engineering or science", ["Data engineering", "Data science"]),
        ("data analytics/science", ["Data analysis", "Data science"]),
        ("our data, and the science behind it", []),
    ],
)  # fmt: skip
def test_names_in_a_text(text: str, names: list[str]) -> None:
    assert names_in(text) == names


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Hands-on coding skills, preferably in Go", ["Go"]),
        ("You have built software in C", ["C"]),
        ("Apps written using Swift", ["Swift"]),
        ("We believe in Go", []),
        ("Swift answers, and in Go we trust", []),
        ("Our office is in C, on the second floor", []),
        ("The proxy is in Go.", ["Go"]),
        ("I moved the parser from C to Go", ["C", "Go"]),
        ("Rewrote it in Go, twice", ["Go"]),
        ("Made a small tool in C for a sensor", ["C"]),
        ("Kept the servers in the hall below 20 degrees, in C or in F", []),
    ],
)
def test_software_in_go(text: str, names: list[str]) -> None:
    assert names_in(text) == names


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        # A product has one right name.
        ("postgres", "PostgreSQL"),
        ("reactjs", "React"),
        ("k8s", "Kubernetes"),
        ("aws lambda", "AWS Lambda"),
        ("vitest", "Vitest"),
        ("photoshop", "Photoshop"),
        # A kind of work has many, so theirs stays.
        ("nlp", "NLP"),
        ("Data Modeling", "Data modeling"),
        ("version control", "Version control"),
        ("machine learning", "Machine learning"),
        ("ohjelmistotestaus", "Ohjelmistotestaus"),
        # And what we don't know, or only know a part of.
        ("Java 17", "Java 17"),
        ("AWS (S3, EC2)", "AWS (S3, EC2)"),
        ("Basket weaving", "Basket weaving"),
    ],
)
def test_the_names_people_type(typed: str, kept: str) -> None:
    assert well_written(typed) == kept


def test_what_people_mean() -> None:
    assert meant_by("Java 17") == {"java"}
    assert meant_by("AWS (S3, EC2)") == {"aws", "amazon-s3", "amazon-ec2"}
    assert meant_by("golang") == {"go"}
    assert meant_by("Basket weaving") == frozenset()
    assert group_of("Java 17") == "Programming languages"
    assert group_of("Basket weaving") is None


def test_a_profile_keeps_its_own_words_once() -> None:
    typed = ["postgres", "PostgreSQL", "Java 17", "nlp", "Vitest", "Jest", " ", "S3", "AWS"]
    kept = [name for _, name in tidy_skills(typed)]
    assert kept == ["PostgreSQL", "Java 17", "NLP", "Vitest", "Jest", "Amazon S3", "AWS"]


@pytest.mark.parametrize(
    ("title", "slugs"),
    [
        ("Senior Mobile Engineer", ["mobile-development"]),
        ("Mobile App Developer (Flutter)", ["mobile-development"]),
        ("Mobiilikehittäjä", ["mobile-development"]),
        ("Mobile-Entwickler (m/w/d)", ["mobile-development"]),
        ("Mobile Network Engineer", []),
        ("Gameplay Programmer", ["game-development"]),
        ("Spelutvecklare", ["game-development"]),
        ("Game Designer", []),
    ],
)
def test_titles_about_apps_and_games(title: str, slugs: list[str]) -> None:
    assert title_skills(title) == slugs


def test_a_field_of_study_is_no_skill() -> None:
    ad = """<h2>What you bring</h2><ul>
    <li>A degree in Mechatronics, Control Engineering or Computer Science</li>
    <li>Experience with control engineering and PLCs</li></ul>"""
    found = read_requirements("Automation Engineer", ad, "en")
    assert [line.skills for line in found.must] == [(), ("control-engineering", "plc")]


# What stands in for what


def test_the_table_and_the_list_agree() -> None:
    """Whoever has a detail that's nearly the whole has the whole too. Otherwise an ad that names
    both would ask for the one and leave out the other."""
    known = {skill.name: skill.slug for skill in catalog().skills.values()}
    details = [
        (known[whole], known[part])
        for worth, whole, parts in related._DETAILS
        for part in parts.split(", ")
        if worth >= related.NEARLY
    ]
    assert len(details) > 80
    assert [each for each in details if each[0] not in with_implied({each[1]})] == []


def test_what_is_nearest() -> None:
    # S3 comes with AWS. Lambda nearly does, and Azure is another cloud.
    assert nearest("amazon-s3", {"aws"}) == ("aws", 1)
    assert nearest("aws-lambda", {"aws", "azure-functions"}) == ("aws", 0.9)
    assert nearest("aws", {"azure", "python"}) == ("azure", 0.4)
    assert nearest("aws", {"python"}) is None
    # Docker brings containers along, and that doesn't make it worth more.
    assert nearest("kubernetes", {"docker", "containers"}) == ("docker", 0.4)
    assert is_known("amazon-s3", {"aws"})
    assert is_known("dns", {"networking"})
    assert comes_from("amazon-s3", {"aws"}) == "aws"
    assert (
        comes_from("amazon-s3", {"aws", "amazon-s3"}) is comes_from("aws-lambda", {"aws"}) is None
    )
    assert not is_known("aws-lambda", {"aws"})
    assert is_nearly_known("aws-lambda", {"aws"})
    assert is_nearly_known("vitest", {"jest"})
    assert not is_nearly_known("premiere-pro", {"photoshop", "adobe-creative-cloud"})


def test_an_ad_asks_once() -> None:
    assert once_each(["aws", "amazon-ec2", "amazon-s3", "python"]) == ["aws", "python"]
    # The first of two that hardly differ stays.
    assert once_each(["vitest", "jest"]) == ["vitest"]
    assert once_each(["amazon-s3", "amazon-ec2"]) == ["amazon-s3", "amazon-ec2"]
    assert unmet(["jest", "vitest", "kubernetes"], {"mocha"}) == ["kubernetes"]
    assert unmet(["aws", "amazon-s3"], {"python"}) == ["aws"]
    # Only one of them has to be there, so the examples don't make it harder.
    assert without_examples(["ci-cd", "jenkins", "circleci"]) == ("ci-cd",)
    assert without_examples(["aws", "azure"]) == ("aws", "azure")


def test_details_ask_for_the_whole() -> None:
    assert with_wholes(["amazon-s3", "python", "amazon-ec2"]) == [
        "amazon-s3",
        "python",
        "amazon-ec2",
        "aws",
    ]
    # Helm is a tool of its own.
    assert with_wholes(["helm"]) == ["helm"]
    assert "amazon-eks" in names_for("kubernetes")
    assert names_for("python") == ("python",)
