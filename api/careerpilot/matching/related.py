"""Skills that partly stand in for each other.

Someone who knows AWS isn't an Azure expert, but learns it faster than someone who has never
used a cloud. An ad that asks for Azure gives them some credit.
"""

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
    (0.4, "Distributed systems, Apache Spark"),
    (0.4, "Distributed systems, Kubernetes"),
    (0.5, "Microservices, Spring Boot"),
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
    (0.7, "ETL, Data pipelines"),
    (0.7, "Big data, Apache Spark"),
    (0.5, "Data platforms, Databricks"),
    (0.6, "Relational databases, SQL"),
    (0.6, "Data pipelines, Data warehousing, Data lakes, Data platforms, Data architecture"),
    (0.7, "Power BI, Tableau, Looker, Looker Studio, Qlik, Metabase, Apache Superset"),
    (0.7, "pandas, Polars, NumPy"),
    (0.8, "PyTorch, TensorFlow, Keras, JAX"),
    (0.6, "scikit-learn, XGBoost"),
    (0.8, "LangChain, LangGraph, LlamaIndex, CrewAI, AutoGen, Semantic Kernel, OpenAI Agents SDK"),
    (0.8, "OpenAI API, Azure OpenAI, Claude, Gemini, Mistral, Amazon Bedrock, Vertex AI"),
    (0.6, "Large language models, Generative AI, AI agents, RAG, Prompt engineering"),
    (0.6, "Machine learning, Deep learning, Natural language processing, Computer vision"),
    (0.7, "Amazon SageMaker, Vertex AI, Azure Machine Learning, Databricks"),
    (0.6, "MLflow, Kubeflow, Weights & Biases"),
    (0.8, "GitHub Actions, GitLab CI, Jenkins, CircleCI, Buildkite, Azure DevOps"),
    (0.7, "Terraform, Pulumi, CloudFormation, AWS CDK, Bicep, Crossplane"),
    (0.6, "Ansible, Puppet, Chef"),
    (0.8, "Kubernetes, OpenShift, Rancher"),
    (0.4, "Docker, Kubernetes"),
    (0.5, "DevOps, CI/CD"),
    (0.5, "Observability, Site reliability engineering"),
    (0.8, "Docker, Podman"),
    (0.9, "GitHub, GitLab, Bitbucket"),
    (0.6, "Prometheus, Grafana, Datadog, New Relic, Splunk, OpenTelemetry"),
    (0.7, "Playwright, Cypress, Selenium, Robot Framework"),
    (0.7, "pytest, JUnit, Jest"),
    (0.7, "Unit testing, Test automation, Test-driven development"),
    (0.8, "Agile, Scrum, Kanban"),
    (0.7, "Keycloak, Okta, Microsoft Entra ID"),
    (0.8, "Salesforce, HubSpot, Pipedrive, Microsoft Dynamics 365"),
    (0.6, "SAP, NetSuite, Microsoft Dynamics 365"),
    (0.9, "Figma, UI design"),
    (0.8, "Microsoft 365, Google Workspace"),
)


@cache
def _related() -> dict[str, dict[str, float]]:
    by_name = {skill.name: skill.slug for skill in catalog().skills.values()}
    result: dict[str, dict[str, float]] = {}
    for worth, names in _GROUPS:
        slugs = [by_name[name.strip()] for name in names.split(",")]
        for slug in slugs:
            for other in slugs:
                if other != slug:
                    known = result.setdefault(slug, {})
                    known[other] = max(worth, known.get(other, 0))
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
