"""Skills that partly stand in for each other.

Someone who knows AWS isn't an Azure expert, but learns it faster than someone who has never
used a cloud. An ad that asks for Azure gives them some credit.
"""

import itertools
from collections.abc import Iterable, Set
from functools import cache

from landswell.reading.skills import catalog, with_implied

# How much one skill of a group is worth where an ad asks for another one of it. Two that are
# together in several groups are worth the most that one of them says.
_GROUPS: tuple[tuple[float, str], ...] = (
    (0.4, "AWS, Azure, Google Cloud, Oracle Cloud"),
    (0.8, "JavaScript, TypeScript"),
    (0.6, "Java, Kotlin, Scala, Groovy"),
    (0.5, "Java, C#"),
    (0.6, "C, C++"),
    (0.4, "C++, Rust"),
    (0.4, "Go, Java, C#, Rust, Kotlin"),
    (0.4, "Python, Ruby, PHP, JavaScript, R"),
    (0.6, "R, Julia, MATLAB"),
    (0.6, "MATLAB, Wolfram Mathematica"),
    (0.6, "R, SAS, SPSS, Stata"),
    (0.8, "PowerShell, Bash"),
    (0.8, "PL/SQL, T-SQL"),
    (0.8, "VHDL, Verilog, SystemVerilog"),
    (0.8, "XSLT, XPath"),
    (0.5, "React, Vue, Angular, Svelte, AngularJS, Ember.js, SolidJS"),
    (0.9, "React, Preact"),
    (0.8, "Angular, AngularJS"),
    (0.8, "Next.js, Nuxt, Remix, Gatsby, SvelteKit, Astro"),
    (0.8, "Redux, Zustand, MobX, NgRx"),
    (0.9, "Pinia, Vuex"),
    (0.8, "Material UI, Chakra UI, Ant Design, shadcn/ui"),
    (0.7, "Tailwind CSS, Bootstrap"),
    (0.7, "Webpack, Vite"),
    (0.7, "FastAPI, Flask, Django"),
    (0.7, "Spring Boot, Quarkus, Micronaut, Jakarta EE"),
    (0.8, "Hibernate, Jakarta Persistence, MyBatis, jOOQ"),
    (0.8, "Apache Tomcat, WildFly, WebLogic, WebSphere"),
    (0.5, "Node.js, NestJS, Express, Deno, Bun, Fastify"),
    (0.8, "Express, Fastify"),
    (0.7, "WPF, Windows Forms"),
    (0.7, "Laravel, Symfony, CodeIgniter, CakePHP, Yii"),
    (0.6, "REST APIs, GraphQL, gRPC, SOAP"),
    (0.8, "REST APIs, OpenAPI"),
    (0.6, "API design, REST APIs"),
    (0.8, "Contentful, Storyblok, Strapi, Sanity, Headless CMS"),
    (0.6, "WordPress, Drupal, Joomla, TYPO3, Umbraco, Sitecore, Optimizely, Liferay"),
    (0.6, "Adobe Experience Manager, Sitecore, Optimizely, Headless CMS"),
    (0.6, "Magento, WooCommerce, commercetools, Shopify"),
    (0.5, "Distributed systems, Microservices, Event-driven architecture"),
    (
        0.6,
        "Android development, iOS development, Flutter, React Native, .NET MAUI, Xamarin, "
        "Kotlin Multiplatform, Ionic",
    ),
    (0.9, "Xamarin, .NET MAUI"),
    (0.6, "Unity, Unreal Engine, Godot"),
    (0.7, "WebGL, WebGPU, Three.js"),
    (0.8, "PostgreSQL, MySQL, MariaDB, SQL Server, Oracle Database, IBM Db2"),
    (0.7, "PostgreSQL, MySQL, MariaDB, SQL Server, SQLite, CockroachDB, Cloud Spanner"),
    (0.8, "Amazon RDS, Amazon Aurora, Google Cloud SQL, Azure SQL"),
    (0.6, "MongoDB, Cassandra, DynamoDB, Cosmos DB, Firebase, Firestore, Couchbase, CouchDB"),
    (0.7, "Redis, Memcached"),
    (0.9, "Elasticsearch, OpenSearch, Apache Solr"),
    (0.8, "Elasticsearch, OpenSearch, Apache Lucene, Algolia, Azure AI Search"),
    (0.8, "Neo4j, Amazon Neptune, ArangoDB"),
    (0.9, "InfluxDB, TimescaleDB"),
    (0.9, "Pinecone, Weaviate, Qdrant, Milvus, Chroma, FAISS, pgvector"),
    (0.8, "Prisma, Drizzle ORM, TypeORM, Sequelize"),
    (0.9, "Flyway, Liquibase"),
    (
        0.6,
        "RabbitMQ, Apache Kafka, Amazon SQS, Google Pub/Sub, NATS, Amazon Kinesis, "
        "Apache Pulsar, Azure Event Hubs, Azure Service Bus, ActiveMQ, IBM MQ, Message queues",
    ),
    (0.8, "RabbitMQ, ActiveMQ, IBM MQ, NATS, Azure Service Bus, Amazon SQS"),
    (0.9, "Apache Kafka, Redpanda, Confluent"),
    (0.8, "Kafka Streams, ksqlDB, Apache Flink"),
    (0.6, "Apache Flink, Apache Beam, Apache Spark, Stream processing"),
    (
        0.7,
        "Apache Airflow, Dagster, Prefect, Azure Data Factory, AWS Glue, Luigi, Apache NiFi, "
        "Argo Workflows",
    ),
    (
        0.6,
        "Snowflake, BigQuery, Amazon Redshift, Azure Synapse, Microsoft Fabric, Databricks, "
        "ClickHouse, Teradata, Vertica, Exasol, Greenplum",
    ),
    (0.8, "Trino, Presto, Amazon Athena, Dremio, Apache Hive, Apache Impala"),
    (0.8, "ClickHouse, Apache Druid, Apache Pinot"),
    (0.8, "Delta Lake, Apache Iceberg, Apache Hudi"),
    (0.9, "Data lakes, Data lakehouses"),
    (0.6, "Apache Parquet, Apache Avro"),
    (0.8, "dbt, SQLMesh"),
    (0.5, "Fivetran, Airbyte, Informatica, Talend, Matillion, SSIS, ETL"),
    (0.95, "ETL, ELT"),
    (0.7, "ETL, Data pipelines, Data engineering"),
    (0.5, "Apache Spark, Hadoop"),
    (0.6, "Data pipelines, Data warehousing, Data lakes, Data platforms, Data architecture"),
    (
        0.7,
        "Power BI, Tableau, Looker, Looker Studio, Qlik, Metabase, Apache Superset, "
        "MicroStrategy, Sisense, ThoughtSpot, Domo, IBM Cognos, SAP BusinessObjects, "
        "SAP Analytics Cloud, SSRS",
    ),
    (0.8, "Excel, Google Sheets"),
    (0.8, "Collibra, Alation, Microsoft Purview, OpenMetadata"),
    (0.7, "pandas, Polars, NumPy, Dask"),
    (0.8, "Matplotlib, Seaborn, Plotly, ggplot2"),
    (0.8, "Mixpanel, Amplitude, PostHog"),
    (0.8, "Google Analytics, Adobe Analytics, Matomo, Piwik PRO"),
    (0.8, "Gurobi, OR-Tools"),
    (0.8, "PyTorch, TensorFlow, Keras, JAX"),
    (0.6, "scikit-learn, XGBoost, LightGBM, CatBoost"),
    (0.9, "XGBoost, LightGBM, CatBoost"),
    (0.7, "spaCy, NLTK, Hugging Face"),
    (
        0.8,
        "LangChain, LangGraph, LlamaIndex, CrewAI, AutoGen, Semantic Kernel, OpenAI Agents SDK, "
        "PydanticAI, Haystack, Google ADK, DSPy, Vercel AI SDK",
    ),
    (
        0.8,
        "OpenAI API, Azure OpenAI, Azure AI Foundry, Claude, Gemini, Mistral, Llama, Cohere, "
        "Amazon Bedrock, Vertex AI",
    ),
    (0.6, "Large language models, Generative AI, AI agents, RAG, Prompt engineering"),
    (0.6, "RAG, Embeddings, Vector databases, Information retrieval"),
    (0.6, "Machine learning, Deep learning, Natural language processing, Computer vision"),
    (0.6, "Machine learning, Data science"),
    (0.6, "Computer vision, Image processing"),
    (0.6, "Speech recognition, Speech synthesis"),
    (0.7, "Amazon SageMaker, Vertex AI, Azure Machine Learning, Databricks"),
    (0.6, "MLflow, Kubeflow, Weights & Biases, Metaflow, ZenML, ClearML, DVC"),
    (0.8, "Model serving, KServe, BentoML, TorchServe, NVIDIA Triton, vLLM"),
    (0.9, "Langfuse, LangSmith"),
    (0.9, "GitHub Copilot, Claude Code, Cursor, Codex"),
    (0.7, "CUDA, OpenCL"),
    (0.7, "AI governance, Responsible AI, AI safety"),
    (
        0.8,
        "GitHub Actions, GitLab CI, Jenkins, CircleCI, Buildkite, Azure DevOps, Azure Pipelines, "
        "TeamCity, Travis CI, Atlassian Bamboo, Bitbucket Pipelines, Tekton",
    ),
    (0.9, "Argo CD, Flux CD"),
    (0.7, "Terraform, Pulumi, CloudFormation, AWS CDK, Bicep, Crossplane, ARM templates"),
    (0.6, "Ansible, Puppet, Chef, SaltStack"),
    (0.8, "Kubernetes, OpenShift, Rancher"),
    (0.9, "Amazon EKS, Azure Kubernetes Service, Google Kubernetes Engine"),
    (0.6, "Kubernetes, HashiCorp Nomad"),
    (0.8, "Helm, Kustomize"),
    (0.9, "Istio, Linkerd"),
    (0.8, "Open Policy Agent, Kyverno"),
    (
        0.8,
        "AWS Lambda, Azure Functions, Google Cloud Functions, Google Cloud Run, Cloudflare Workers",
    ),
    (0.6, "DevOps, Platform engineering, Site reliability engineering"),
    (0.5, "Observability, Site reliability engineering"),
    (0.8, "Docker, Podman"),
    (0.9, "GitHub, GitLab, Bitbucket"),
    (0.6, "Git, Subversion, Perforce"),
    (0.8, "Gradle, Maven"),
    (0.5, "Gradle, Maven, Bazel, CMake"),
    (0.9, "Linux, Unix"),
    (0.9, "Ubuntu, Debian, Red Hat Enterprise Linux, CentOS"),
    (0.7, "Nginx, Apache HTTP Server, HAProxy, Traefik, Envoy Proxy"),
    (
        0.6,
        "Prometheus, Grafana, Datadog, New Relic, Splunk, OpenTelemetry, Dynatrace, AppDynamics, "
        "Honeycomb.io, Elastic Stack, Amazon CloudWatch, Azure Monitor, VictoriaMetrics, Zabbix, "
        "Nagios",
    ),
    (0.8, "Datadog, New Relic, Dynatrace, AppDynamics"),
    (0.8, "Fluentd, Fluent Bit, Logstash"),
    (0.8, "Apigee, Kong Gateway, WSO2, Amazon API Gateway, Azure API Management"),
    (
        0.7,
        "MuleSoft, Boomi, BizTalk, Frends, Workato, webMethods, TIBCO, Apache Camel, "
        "Azure Logic Apps",
    ),
    (0.7, "VMware, Hyper-V, KVM, Proxmox"),
    (0.7, "Microsoft Intune, Jamf, Microsoft Configuration Manager"),
    (0.7, "Playwright, Cypress, Selenium, Robot Framework, Puppeteer, WebdriverIO, Katalon"),
    (0.8, "Playwright, Cypress, Puppeteer, WebdriverIO"),
    (0.9, "Jest, Vitest, Mocha, Jasmine"),
    (0.9, "JUnit, TestNG"),
    (0.9, "NUnit, xUnit"),
    (0.7, "pytest, JUnit, Jest, Vitest, NUnit, xUnit, PHPUnit, RSpec, GoogleTest"),
    (0.9, "Unit testing, Integration testing"),
    (0.7, "Unit testing, Test automation, Test-driven development, End-to-end testing"),
    (0.7, "Test automation, Quality assurance"),
    (0.9, "Quality assurance, Software testing"),
    (0.8, "Manual testing, Exploratory testing, Regression testing, Software testing"),
    (0.9, "k6, JMeter, Gatling, Locust.io"),
    (0.8, "Agile, Scrum, Kanban, SAFe"),
    (0.8, "PRINCE2, PMP, IPMA"),
    (0.7, "Requirements engineering, Business analysis"),
    (0.6, "Technical leadership, People management"),
    (0.7, "Keycloak, Okta, Microsoft Entra ID, Auth0"),
    (0.9, "Okta, Auth0"),
    (0.8, "Microsoft Entra ID, Active Directory"),
    (0.5, "OAuth, Single sign-on, Identity and access management"),
    (0.8, "OAuth, OpenID Connect, SAML"),
    (0.8, "Microsoft Sentinel, IBM QRadar, Wazuh, Splunk"),
    (
        0.6,
        "Threat intelligence, Threat hunting, Detection engineering, Incident response, "
        "Security operations",
    ),
    (
        0.6,
        "ISO 27001, SOC 2, NIS2, NIST, TISAX, IEC 62443, Digital Operational Resilience Act, "
        "Cyber Resilience Act",
    ),
    (0.8, "CISSP, CISM, CISA"),
    (0.8, "Salesforce, HubSpot, Pipedrive, Microsoft Dynamics 365"),
    (
        0.6,
        "SAP, NetSuite, Microsoft Dynamics 365, Odoo, IFS Cloud, Oracle Fusion, "
        "Oracle E-Business Suite",
    ),
    (0.9, "Business Central, Dynamics NAV"),
    (0.8, "Zapier, n8n, Make.com, Power Automate, Workato"),
    (0.8, "UiPath, Blue Prism, Automation Anywhere"),
    (0.8, "OutSystems, Mendix, Power Apps"),
    (0.95, "MEDDIC, MEDDPICC"),
    (0.8, "Lean manufacturing, Six Sigma"),
    (0.8, "Anti-money laundering, Know your customer"),
    (0.7, "Google Ads, Search engine marketing"),
    (0.9, "Figma, UI design"),
    (0.8, "Figma, Sketch, Adobe XD"),
    (0.7, "UX design, UI design"),
    (0.8, "UX design, Interaction design"),
    (0.7, "UI design, Visual design, Graphic design"),
    (0.7, "Blender, Autodesk Maya, 3ds Max, Cinema 4D, SideFX Houdini"),
    (0.8, "Microsoft 365, Google Workspace"),
    (0.8, "Firmware, Embedded C, Microcontrollers"),
    (0.8, "STM32, ESP32, ARM Cortex, Arduino"),
    (0.7, "Arduino, Raspberry Pi"),
    (0.9, "UART, I2C, SPI"),
    (0.8, "FreeRTOS, Zephyr"),
    (0.8, "Yocto, Buildroot"),
    (0.8, "Altium Designer, KiCad, OrCAD"),
    (0.6, "PCB design, Electronics design"),
    (0.6, "FPGA, ASIC design, System on chip"),
    (0.6, "Modbus, PROFINET, EtherCAT, OPC UA, CAN bus"),
    (0.8, "ISO 26262, IEC 61508"),
    (0.8, "5G, LTE, 3GPP, O-RAN"),
    (0.5, "Bluetooth, Zigbee, LoRaWAN, NFC"),
    (0.6, "SolidWorks, AutoCAD, CATIA, Siemens NX, Creo, Fusion 360, Autodesk Inventor"),
    (0.7, "Ansys, Abaqus, COMSOL"),
    (0.8, "QGIS, ArcGIS"),
    (0.7, "Mapbox, Leaflet, OpenLayers"),
    (0.7, "Vulkan, OpenGL, DirectX"),
    (0.6, "OpenGL, WebGL"),
    (0.8, "FFmpeg, GStreamer"),
    (0.8, "Nextflow, Snakemake"),
    (0.7, "Bioinformatics, Computational biology"),
    (0.8, "Qiskit, Cirq"),
    (0.8, "Revit, Tekla Structures, Solibri, Navisworks"),
)
# What part of the first skill any of the others is worth. This only works one way: Java
# developers know object-oriented programming, but not everyone who does can write C++.
_PARTS: tuple[tuple[float, str, str], ...] = (
    (0.7, "Object-oriented programming", "C++, Kotlin, Python, Ruby, Swift"),
    (0.7, "Functional programming", "Scala"),
    (0.6, "Concurrent programming", "C++, Java, C#, Go, Rust, Erlang, Elixir"),
    (0.8, "Design patterns", "Object-oriented programming, Software architecture"),
    (0.7, "Clean architecture", "Domain-driven design"),
    (0.7, "Web development", "Back-end development"),
    (0.5, "Full-stack development", "Back-end development, Front-end development"),
    (0.5, "System integrations", "API design"),
    (0.5, "API management", "API design"),
    (0.5, "Microservices", "Spring Boot"),
    (0.4, "Distributed systems", "Apache Spark, Kubernetes"),
    (0.6, "Event-driven architecture", "Apache Kafka, RabbitMQ"),
    (0.5, "Azure", "Azure DevOps, Microsoft Sentinel"),
    (0.5, "Cloud architecture", "AWS, Azure, Google Cloud, Kubernetes"),
    (0.5, "Cloud migration", "AWS, Azure, Google Cloud, Cloud architecture"),
    (0.6, "Solution architecture", "Cloud architecture"),
    (0.4, "Kubernetes", "Docker, Containers"),
    (0.5, "DevOps", "CI/CD"),
    (0.8, "CI/CD", "DevOps"),
    (0.6, "System administration", "Linux, Windows Server"),
    (0.6, "Relational databases", "SQL"),
    (0.7, "Database design", "Data modelling, Relational databases"),
    (0.6, "Database administration", "PostgreSQL, MySQL, SQL Server, Oracle Database"),
    (0.6, "Data modelling", "dbt"),
    (0.5, "Data platforms", "Databricks"),
    (0.8, "Data lakehouses", "Databricks, Delta Lake, Apache Iceberg"),
    (0.5, "Data science", "Data analysis, Statistics"),
    (0.6, "MLOps", "MLflow, Kubeflow, Amazon SageMaker, Vertex AI, Azure Machine Learning"),
    (0.6, "Embedded C", "C"),
    (0.8, "Secrets management", "HashiCorp Vault"),
    (0.6, "Prototyping", "Figma"),
    (0.6, "Wireframing", "Figma"),
)
# The first has the others in it: an AWS developer has used S3. What it's worth where an ad asks for
# one of them. Those that are worth 1 come with it, and an ad that names them asks for the first.
_DETAILS: tuple[tuple[float, str, str], ...] = (
    (1, "AWS", "Amazon EC2, Amazon S3, Amazon CloudWatch, AWS IAM"),
    (0.9, "AWS", "Amazon RDS, AWS Lambda"),
    (
        0.7,
        "AWS",
        "Amazon ECS, AWS Fargate, Amazon EKS, AWS Step Functions, AWS SAM, Amazon CloudFront, "
        "Amazon Cognito, Amazon API Gateway, Amazon SQS, Amazon SNS, Amazon EventBridge, "
        "Amazon Aurora, AWS Amplify, CloudFormation",
    ),
    (1, "Azure", "Azure App Service, Azure Blob Storage"),
    (0.9, "Azure", "Azure Functions, Azure Monitor"),
    (
        0.7,
        "Azure",
        "Azure Kubernetes Service, Azure Logic Apps, Azure Service Bus, Azure Event Hubs, "
        "Azure Event Grid, Azure API Management, Azure SQL, Azure Data Lake, ARM templates, KQL",
    ),
    (0.9, "Google Cloud", "Google Cloud Run, Google Cloud Functions"),
    (0.7, "Google Cloud", "Google Kubernetes Engine, Google Cloud SQL, Google Pub/Sub"),
    (1, "Kubernetes", "Amazon EKS, Azure Kubernetes Service, Google Kubernetes Engine, K3s"),
    (0.9, "Kubernetes", "Kustomize"),
    (0.7, "Kubernetes", "Helm"),
    (1, "Docker", "Docker Compose"),
    (0.8, "Containers", "Docker, Podman"),
    (0.8, "Service mesh", "Istio, Linkerd"),
    (1, "Terraform", "OpenTofu"),
    (0.8, "Terraform", "Terragrunt"),
    (0.6, "Infrastructure as code", "Terraform, Pulumi, CloudFormation, AWS CDK, Bicep"),
    (0.7, "CI/CD", "GitHub Actions, GitLab CI, Jenkins, CircleCI, Azure DevOps, Azure Pipelines"),
    (1, "Azure DevOps", "Azure Pipelines"),
    (0.7, "GitOps", "Argo CD, Flux CD"),
    (0.8, "Serverless", "AWS Lambda, Azure Functions, Google Cloud Functions, Google Cloud Run"),
    (0.9, "Version control", "Git"),
    (1, "Linux", "Ubuntu, Debian, Red Hat Enterprise Linux, CentOS"),
    (1, "Networking", "TCP/IP, DNS"),
    (0.9, "Networking", "VPN, DHCP, Load balancing"),
    (0.7, "Networking", "Virtual private clouds, Firewalls"),
    (0.5, "Networking", "VLAN, BGP, OSPF, MPLS, SD-WAN, IPv6"),
    (0.7, "Virtualisation", "VMware, KVM, Hyper-V, Proxmox, QEMU"),
    (1, "VMware", "VMware vSphere"),
    (0.8, "Message queues", "RabbitMQ, ActiveMQ, IBM MQ, NATS, Amazon SQS, Azure Service Bus"),
    (0.9, "Apache Kafka", "Kafka Streams, Kafka Connect"),
    (0.7, "Apache Kafka", "ksqlDB"),
    (1, "Apache Spark", "Spark SQL"),
    (0.9, "Apache Spark", "PySpark"),
    (0.8, "Apache Spark", "Spark Streaming"),
    (0.8, "Apache Beam", "Google Dataflow"),
    (0.95, "Apache Airflow", "Cloud Composer"),
    (1, "Databricks", "Azure Databricks"),
    (0.9, "Databricks", "Unity Catalog"),
    (0.8, "Snowflake", "Snowpark"),
    (1, "Looker", "LookML"),
    (1, "Qlik", "Qlik Sense, QlikView"),
    (0.8, "Power BI", "DAX, Power Query"),
    (0.6, "Excel", "Power Query"),
    (0.7, "Hadoop", "HDFS, MapReduce"),
    (0.9, "Data modelling", "Dimensional modelling"),
    (0.7, "Data modelling", "Database design"),
    (0.8, "Data governance", "Data catalogues"),
    (0.8, "R", "Tidyverse, dplyr, ggplot2"),
    (0.6, "R", "Shiny"),
    (0.8, "NumPy", "SciPy"),
    (0.9, "Vector databases", "Pinecone, Weaviate, Qdrant, Milvus, Chroma, FAISS, pgvector"),
    (0.8, "Graph databases", "Neo4j, Amazon Neptune"),
    (0.9, "Time-series databases", "InfluxDB, TimescaleDB"),
    (0.9, "Elasticsearch", "Elastic Stack, Kibana"),
    (0.7, "Elasticsearch", "Logstash"),
    (1, "Redis", "Valkey"),
    (0.9, "Cassandra", "ScyllaDB"),
    (0.9, "Firebase", "Firestore"),
    (0.8, "SQL Server", "Azure SQL"),
    (0.7, "PostgreSQL", "Amazon RDS, Amazon Aurora, Google Cloud SQL"),
    (0.7, "MySQL", "Amazon RDS, Amazon Aurora, Google Cloud SQL"),
    (1, "Prometheus", "PromQL"),
    (0.8, "Grafana", "Grafana Loki, Grafana Mimir, Grafana Tempo"),
    (0.8, "OpenTelemetry", "Jaeger Tracing"),
    (0.9, "Site reliability engineering", "Service level objectives"),
    (0.5, "Event-driven architecture", "Event sourcing"),
    (0.8, "Software architecture", "System design"),
    (0.7, "Software architecture", "Solution architecture, Clean architecture"),
    (0.7, ".NET", "ASP.NET Core"),
    (0.9, "Django", "Django REST Framework"),
    (0.9, "Svelte", "SvelteKit"),
    (0.8, "Vue", "Pinia, Vuex"),
    (0.8, "Angular", "RxJS, NgRx"),
    (0.7, "React", "React Testing Library"),
    (0.8, "Android development", "Espresso"),
    (0.8, "iOS development", "Xcode, XCTest"),
    (0.5, "Mobile development", "iOS development, Android development"),
    (0.5, "Deep learning", "Graph neural networks, Distributed training"),
    (0.8, "Computer vision", "Object detection, Image processing"),
    (0.8, "Object detection", "YOLO"),
    (0.8, "PyTorch", "PyTorch Lightning"),
    (0.7, "TensorFlow", "TensorFlow Lite"),
    (0.9, "Fine-tuning", "LoRA"),
    (0.6, "Fine-tuning", "RLHF"),
    (0.9, "Prompt engineering", "Context engineering"),
    (0.7, "MLOps", "LLMOps, Model serving"),
    (0.5, "MLOps", "Feature stores"),
    (0.8, "Feature stores", "Feast, Tecton"),
    (0.9, "Generative AI", "ChatGPT"),
    (0.6, "Generative AI", "Multimodal AI, Conversational AI, Microsoft Copilot"),
    (0.9, "AI coding assistants", "GitHub Copilot, Claude Code, Cursor, Codex"),
    (0.8, "GPU computing", "CUDA"),
    (0.7, "GPU computing", "OpenCL"),
    (0.8, "AI governance", "EU AI Act"),
    (0.6, "Statistics", "Bayesian statistics, Causal inference, Econometrics"),
    (0.9, "Time series", "Demand forecasting"),
    (0.9, "Behaviour-driven development", "Cucumber, SpecFlow"),
    (0.9, "Load testing", "k6, JMeter, Gatling, Locust.io"),
    (0.8, "Quality assurance", "Manual testing, Exploratory testing, Regression testing"),
    (0.8, "Static code analysis", "SonarQube"),
    (0.8, "SIEM", "Microsoft Sentinel, IBM QRadar, Wazuh"),
    (0.8, "Application security", "Application security testing"),
    (0.9, "Cryptography", "TLS, PKI"),
    (0.9, "Identity and access management", "Role-based access control"),
    (0.6, "Identity and access management", "SCIM, AWS IAM"),
    (0.9, "Single sign-on", "SAML"),
    (0.8, "Device management", "Microsoft Intune, Jamf"),
    (0.8, "Data protection", "GDPR"),
    (0.5, "GDPR", "HIPAA"),
    (0.9, "Service management", "ITIL"),
    (0.6, "Project management", "PRINCE2, PMP, IPMA"),
    (0.8, "Business process modelling", "BPMN"),
    (0.8, "Feature flags", "LaunchDarkly"),
    (0.8, "UX design", "Wireframing, Prototyping, User research, Usability testing"),
    (0.9, "Prototyping", "Wireframing"),
    (0.9, "User research", "Usability testing"),
    (0.9, "Adobe Creative Cloud", "Photoshop"),
    (0.7, "Adobe Creative Cloud", "Illustrator, InDesign"),
    (0.5, "Adobe Creative Cloud", "After Effects, Premiere Pro"),
    (0.7, "3D modelling", "Blender, Autodesk Maya, 3ds Max, Cinema 4D"),
    (1, "Microsoft 365", "Microsoft Office"),
    (0.6, "Microsoft 365", "SharePoint, Microsoft Exchange"),
    (0.8, "Power Platform", "Power Apps, Power Automate, Microsoft Dataverse"),
    (0.8, "Workflow automation", "Zapier, n8n, Make.com, Power Automate"),
    (0.8, "Robotic process automation", "UiPath, Blue Prism, Automation Anywhere"),
    (0.8, "Low-code development", "OutSystems, Mendix, Power Apps"),
    (0.6, "SAP", "SAP S/4HANA, SAP HANA, SAP BTP, SAP Fiori, SAPUI5"),
    (0.8, "Microsoft Dynamics 365", "Business Central"),
    (0.8, "Financial reporting", "IFRS"),
    (0.6, "Financial reporting", "US GAAP"),
    (0.8, "Lean manufacturing", "Kaizen"),
    (0.9, "Six Sigma", "Lean Six Sigma"),
    (0.8, "Blockchain", "Ethereum, Smart contracts, Web3"),
    (0.8, "Firmware", "UART, I2C, SPI"),
    (0.7, "Embedded systems", "Firmware, Microcontrollers"),
    (0.6, "Embedded systems", "Embedded C, RTOS, UART, I2C, SPI"),
    (0.8, "Linux kernel", "Device drivers"),
    (0.8, "Microcontrollers", "STM32, ESP32, ARM Cortex"),
    (0.9, "RTOS", "FreeRTOS"),
    (0.8, "RTOS", "Zephyr"),
    (0.9, "Bluetooth", "Bluetooth Low Energy"),
    (0.9, "ROS", "ROS 2"),
    (0.8, "PCB design", "Altium Designer, KiCad, OrCAD"),
    (0.7, "PLC", "TIA Portal, CODESYS, SCADA"),
    (0.8, "Industrial automation", "PLC, SCADA"),
    (0.8, "Functional safety", "ISO 26262, IEC 61508"),
    (0.8, "Mobile networks", "5G, LTE, 3GPP"),
    (0.9, "Qt", "QML"),
    (0.6, "CAD", "SolidWorks, AutoCAD, CATIA, Siemens NX, Creo, Fusion 360, Autodesk Inventor"),
    (0.7, "Finite element analysis", "Ansys, Abaqus, COMSOL"),
    (0.8, "GIS", "QGIS"),
    (0.7, "GIS", "ArcGIS"),
    (0.6, "GIS", "PostGIS, GDAL"),
    (0.7, "Computer graphics", "OpenGL, Vulkan, DirectX, Shader programming"),
    (0.8, "Video processing", "FFmpeg, GStreamer"),
    (0.8, "Quantum computing", "Qiskit, Cirq"),
    (0.7, "BIM", "Revit, Tekla Structures, Solibri, Navisworks"),
)
# From here on the difference is too small to talk about.
NEARLY = 0.85


@cache
def _by_name() -> dict[str, str]:
    return {skill.name: skill.slug for skill in catalog().skills.values()}


def _slugs(names: str) -> list[str]:
    return [_by_name()[name.strip()] for name in names.split(",")]


@cache
def _related() -> dict[str, tuple[tuple[str, float], ...]]:
    """What could stand in for each skill, the best first."""
    result: dict[str, dict[str, float]] = {}

    def add(asked: str, known: str, worth: float) -> None:
        others = result.setdefault(asked, {})
        others[known] = max(worth, others.get(known, 0))

    for worth, names in _GROUPS:
        for asked, known in itertools.permutations(_slugs(names), 2):
            add(asked, known, worth)
    for worth, whole, names in _PARTS:
        for known in _slugs(names):
            add(_by_name()[whole], known, worth)
    for worth, whole, names in _DETAILS:
        for asked in _slugs(names):
            add(asked, _by_name()[whole], worth)
    return {
        asked: tuple(sorted(others.items(), key=lambda other: -other[1]))
        for asked, others in result.items()
    }


@cache
def _wholes(least: float = 0) -> dict[str, frozenset[str]]:
    """What each skill is a part of, when knowing that is worth at least so much: AWS, for S3."""
    result: dict[str, set[str]] = {}
    for worth, name, parts in _DETAILS:
        whole = _by_name()[name]
        for part in _slugs(parts) if worth >= least else ():
            # Whoever designs prototypes may not call it UX design, so that isn't a part of it.
            if whole in with_implied({part}):
                result.setdefault(part, set()).add(whole)
    return {part: frozenset(wholes) for part, wholes in result.items()}


def nearest(slug: str, skills: Set[str]) -> tuple[str, float] | None:
    """The person's skill closest to one they don't name, and what it's worth. S3 is worth 1 for
    those who know AWS, because it comes with it."""
    return next((near for near in _related().get(slug, ()) if near[0] in skills), None)


def _worth(slug: str, skills: Set[str]) -> float:
    if slug in skills:
        return 1
    near = nearest(slug, skills)
    return near[1] if near else 0


def is_known(slug: str, skills: Set[str]) -> bool:
    """Whether someone with these skills has this one: S3 with AWS."""
    return _worth(slug, skills) == 1


def comes_from(slug: str, skills: Set[str]) -> str | None:
    """Which of someone's skills brings this one along: AWS, for S3. None when they name it
    themselves, or don't know it."""
    near = None if slug in skills else nearest(slug, skills)
    return near[0] if near and near[1] == 1 else None


def is_nearly_known(slug: str, skills: Set[str]) -> bool:
    """Whether they have it or something that hardly differs: Vitest with Jest."""
    return _worth(slug, skills) >= NEARLY


def comes_with(slug: str, others: Set[str]) -> bool:
    """Whether naming it adds next to nothing to one of the others, as S3 does to AWS."""
    return not _wholes(NEARLY).get(slug, frozenset()).isdisjoint(others)


def without_examples(slugs: Iterable[str]) -> tuple[str, ...]:
    """ "Tools for CI/CD such as Jenkins and CircleCI" asks for CI/CD."""
    named = dict.fromkeys(slugs)
    return tuple(
        slug for slug in named if _wholes().get(slug, frozenset()).isdisjoint(named.keys())
    )


def unmet(slugs: Iterable[str], skills: Set[str]) -> list[str]:
    """What someone with these skills would have to learn, once each: of Jest and Vitest only one,
    and neither when they know Mocha."""
    return [slug for slug in once_each(slugs) if not is_nearly_known(slug, skills)]


def once_each(slugs: Iterable[str]) -> list[str]:
    """ "AWS (EC2, S3, RDS)" is about AWS, and "Jest and Vitest" are close to one."""
    named = dict.fromkeys(slugs)
    kept: dict[str, None] = {}
    for slug in named:
        if not comes_with(slug, named.keys()) and not is_nearly_known(slug, kept.keys()):
            kept[slug] = None
    return list(kept)


def with_wholes(slugs: Iterable[str]) -> list[str]:
    """An ad that only says "EC2 and S3" asks for AWS."""
    named = list(slugs)
    wholes = [whole for slug in named for whole in sorted(_wholes(1).get(slug, ()))]
    return list(dict.fromkeys([*named, *wholes]))


@cache
def names_for(slug: str) -> tuple[str, ...]:
    """What an ad that asks for this may say instead: "EKS" for Kubernetes."""
    return (slug, *sorted(detail for detail, wholes in _wholes(1).items() if slug in wholes))
