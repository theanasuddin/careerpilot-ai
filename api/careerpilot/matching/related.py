"""Skills that partly stand in for each other.

Someone who knows AWS isn't an Azure expert, but learns it faster than someone who has never
used a cloud. An ad that asks for Azure gives them some credit.
"""

import itertools
from collections.abc import Iterable
from functools import cache

from careerpilot.reading.skills import catalog

# How much one skill of a group is worth where an ad asks for another one of it.
_GROUPS: tuple[tuple[float, str], ...] = (
    (0.4, "AWS, Azure, Google Cloud"),
    (0.8, "JavaScript, TypeScript"),
    (0.6, "Java, Kotlin, Scala, Groovy"),
    (0.5, "Java, C#"),
    (0.6, "C, C++"),
    (0.4, "C++, Rust"),
    (0.4, "Go, Java, C#, Rust, Kotlin"),
    (0.4, "Python, Ruby, PHP, JavaScript, R"),
    (0.6, "R, Julia, MATLAB"),
    (0.8, "PowerShell, Bash"),
    (0.5, "React, Vue, Angular, Svelte"),
    (0.8, "Next.js, Nuxt, Remix"),
    (0.7, "FastAPI, Flask, Django"),
    (0.7, "Spring Boot, Quarkus, Micronaut"),
    (0.5, "Node.js, NestJS, Express, Deno, Bun"),
    (0.6, "REST APIs, GraphQL, gRPC"),
    (0.6, "API design, REST APIs"),
    (0.5, "Distributed systems, Microservices, Event-driven architecture"),
    (0.6, "Android development, iOS development, Flutter, React Native"),
    (0.8, "PostgreSQL, MySQL, MariaDB, SQL Server, Oracle Database"),
    (0.6, "MongoDB, Cassandra, DynamoDB, Cosmos DB, Firebase"),
    (0.9, "Elasticsearch, OpenSearch, Apache Solr"),
    (0.6, "RabbitMQ, Apache Kafka, Amazon SQS, Google Pub/Sub, NATS, Amazon Kinesis"),
    (0.6, "Apache Flink, Apache Beam, Apache Spark, Stream processing"),
    (0.7, "Apache Airflow, Dagster, Prefect, Azure Data Factory, AWS Glue"),
    (
        0.6,
        "Snowflake, BigQuery, Amazon Redshift, Azure Synapse, Microsoft Fabric, Databricks, "
        "ClickHouse",
    ),
    (0.8, "Delta Lake, Apache Iceberg, Apache Hudi"),
    (0.5, "Fivetran, Airbyte, Informatica, Talend, ETL"),
    (0.7, "ETL, Data pipelines, Data engineering"),
    (0.5, "Apache Spark, Hadoop"),
    (0.6, "Data pipelines, Data warehousing, Data lakes, Data platforms, Data architecture"),
    (0.7, "Power BI, Tableau, Looker, Looker Studio, Qlik, Metabase, Apache Superset"),
    (0.7, "pandas, Polars, NumPy"),
    (0.8, "PyTorch, TensorFlow, Keras, JAX"),
    (0.6, "scikit-learn, XGBoost"),
    (0.8, "LangChain, LangGraph, LlamaIndex, CrewAI, AutoGen, Semantic Kernel, OpenAI Agents SDK"),
    (0.8, "OpenAI API, Azure OpenAI, Claude, Gemini, Mistral, Amazon Bedrock, Vertex AI"),
    (0.6, "Large language models, Generative AI, AI agents, RAG, Prompt engineering"),
    (0.6, "RAG, Embeddings, Vector databases"),
    (0.6, "Machine learning, Deep learning, Natural language processing, Computer vision"),
    (0.6, "Machine learning, Data science"),
    (0.7, "Amazon SageMaker, Vertex AI, Azure Machine Learning, Databricks"),
    (0.6, "MLflow, Kubeflow, Weights & Biases"),
    (0.8, "GitHub Actions, GitLab CI, Jenkins, CircleCI, Buildkite, Azure DevOps"),
    (0.7, "Terraform, Pulumi, CloudFormation, AWS CDK, Bicep, Crossplane"),
    (0.6, "Ansible, Puppet, Chef"),
    (0.8, "Kubernetes, OpenShift, Rancher"),
    (0.6, "DevOps, Platform engineering, Site reliability engineering"),
    (0.5, "Observability, Site reliability engineering"),
    (0.8, "Docker, Podman"),
    (0.9, "GitHub, GitLab, Bitbucket"),
    (0.6, "Prometheus, Grafana, Datadog, New Relic, Splunk, OpenTelemetry"),
    (0.7, "Playwright, Cypress, Selenium, Robot Framework"),
    (0.7, "pytest, JUnit, Jest"),
    (0.7, "Unit testing, Test automation, Test-driven development"),
    (0.7, "Test automation, Quality assurance"),
    (0.8, "Agile, Scrum, Kanban"),
    (0.7, "Keycloak, Okta, Microsoft Entra ID"),
    (0.5, "OAuth, Single sign-on, Identity and access management"),
    (0.8, "Salesforce, HubSpot, Pipedrive, Microsoft Dynamics 365"),
    (0.6, "SAP, NetSuite, Microsoft Dynamics 365"),
    (0.9, "Figma, UI design"),
    (0.7, "UX design, UI design"),
    (0.8, "Microsoft 365, Google Workspace"),
)
# What part of the first skill any of the others is worth. This only works one way: Java
# developers know object-oriented programming, but not everyone who does can write C++.
_PARTS: tuple[tuple[float, str, str], ...] = (
    (0.7, "Object-oriented programming", "C++, Kotlin, Python, Ruby, Swift"),
    (0.7, "Functional programming", "Scala"),
    (0.7, "Web development", "Back-end development"),
    (0.5, "Full-stack development", "Back-end development, Front-end development"),
    (0.5, "System integrations", "API design"),
    (0.5, "Microservices", "Spring Boot"),
    (0.4, "Distributed systems", "Apache Spark, Kubernetes"),
    (0.6, "Event-driven architecture", "Apache Kafka, RabbitMQ"),
    (0.5, "Cloud architecture", "AWS, Azure, Google Cloud, Kubernetes"),
    (0.4, "Kubernetes", "Docker"),
    (0.5, "DevOps", "CI/CD"),
    (0.8, "CI/CD", "DevOps"),
    (0.6, "Relational databases", "SQL"),
    (0.6, "Data modelling", "dbt"),
    (0.5, "Data platforms", "Databricks"),
    (0.5, "Data science", "Data analysis, Statistics"),
)


@cache
def _related() -> dict[str, dict[str, float]]:
    by_name = {skill.name: skill.slug for skill in catalog().skills.values()}
    result: dict[str, dict[str, float]] = {}

    def add(asked: str, known: str, worth: float) -> None:
        others = result.setdefault(asked, {})
        others[known] = max(worth, others.get(known, 0))

    for worth, names in _GROUPS:
        slugs = [by_name[name.strip()] for name in names.split(",")]
        for asked, known in itertools.permutations(slugs, 2):
            add(asked, known, worth)
    for worth, whole, names in _PARTS:
        for name in names.split(","):
            add(by_name[whole], by_name[name.strip()], worth)
    return result


def nearest(slug: str, skills: Iterable[str]) -> tuple[str, float] | None:
    """The person's skill closest to one they don't have, and what it's worth."""
    worth = _related().get(slug)
    if not worth:
        return None
    found = [(worth[skill], skill) for skill in skills if skill in worth]
    if not found:
        return None
    best = max(found)
    return best[1], best[0]
