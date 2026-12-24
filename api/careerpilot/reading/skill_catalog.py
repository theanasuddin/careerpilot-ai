"""The skills CareerPilot knows by name, for reading ads and CVs the same way.

One skill per line: its name, then other ways to write it, then after ">" the skills that
come with it. Someone who knows Next.js knows React, so a job asking for React fits.

Names match in any case. Two marks limit that, for names that are also everyday words:

    =Rust   only with this capitalisation
    ~Go     only with this capitalisation, and only next to another skill from the list or
            before a word such as "developer". "Go" in "Python, Go and Rust" is a language;
            in "Go beyond the brief" it isn't.

A leading "!" on the name means the name itself isn't matched, only the forms after it.
"""

CATALOG = """
# Programming languages
Python | Python3
JavaScript | JS | ES6 | ECMAScript
TypeScript | ~TS > JavaScript
Java > Object-oriented programming
Kotlin
Scala
!C | ~C | C programming
C++ | cpp | Modern C++
C# | C sharp | csharp > .NET, Object-oriented programming
!Go | Golang | ~Go
!Rust | =Rust
!Ruby | =Ruby
PHP
!Swift | ~Swift | Swift UI
Objective-C
!R | ~R | R programming
!Julia | ~Julia
!Dart | ~Dart
Elixir > Functional programming
Erlang > Functional programming
Haskell > Functional programming
Clojure > Functional programming
F# > Functional programming
!Perl | =Perl
!Lua | =Lua
MATLAB
SQL
PL/SQL > SQL
T-SQL | Transact-SQL > SQL
Bash | shell scripting | shell scripts | shell script | Unix shell
PowerShell
Groovy
Solidity
!Zig | =Zig
COBOL
VBA
ABAP > SAP
HTML | HTML5
CSS | CSS3 > HTML
VHDL
Verilog | SystemVerilog

# Web and mobile
!React | =React | React.js | ReactJS | =REACT > JavaScript, CSS
React Native > React, JavaScript
Next.js | NextJS > React, JavaScript
Vue | Vue.js | VueJS | Vue 3 > JavaScript, CSS
Nuxt | Nuxt.js > Vue, JavaScript
!Angular | =Angular | AngularJS | Angular.js > TypeScript, CSS
Svelte | SvelteKit > JavaScript, CSS
!Remix | ~Remix > React
Node.js | NodeJS | ~Node | Node js > JavaScript
!Express | Express.js | ExpressJS | ~Express > Node.js
NestJS | Nest.js > Node.js, TypeScript
!Deno | =Deno > TypeScript
!Bun | ~Bun > TypeScript
Django | Django REST Framework > Python
!Flask | =Flask > Python
FastAPI | Fast API > Python, REST APIs
Pydantic > Python
Celery > Python
!Spring | Spring Framework | ~Spring > Java
Spring Boot | Springboot > Spring, Java
Spring Security > Spring, Java
Spring Data | Spring Data JPA > Spring, Java
Spring Cloud > Spring, Java
Jakarta Persistence | Java Persistence API | =JPA > Java
JasperReports | Jasper Reports > Java
!Hibernate | =Hibernate > Java
Quarkus > Java
Micronaut > Java
.NET | dotnet | .NET Core | ASP.NET | ASP.NET Core
Entity Framework | EF Core > .NET
Ruby on Rails | =Rails | RoR > Ruby
Laravel > PHP
Symfony > PHP
WordPress
Drupal
Tailwind CSS | Tailwind | TailwindCSS > CSS
!Sass | =Sass | SCSS > CSS
Material UI | MUI > React
Redux > React
Zustand > React
TanStack Query | React Query > React
GraphQL > API design
Apollo GraphQL | Apollo Client | Apollo Server > GraphQL
REST APIs | RESTful APIs | REST API | =REST | RESTful | RESTful API | RESTful services | REST interfaces > API design
gRPC | protobuf | Protocol Buffers > API design
WebSockets | WebSocket
WebAssembly | WASM
Webpack
!Vite | =Vite
Storybook
Three.js | ThreeJS
WebGL | WebGPU
D3.js | D3 > JavaScript, Data visualisation
Web accessibility | WCAG | a11y | accessibility standards | saavutettavuus | saavutettavuuden | saavutettavuutta | saavutettavuudesta | saavutettavuusvaatimukset
Micro frontends | microfrontends | microfrontend | micro frontend
Progressive web apps | PWA | PWAs
iOS development | iOS
Android development | Android
SwiftUI > Swift, iOS development
UIKit > Swift, iOS development
Jetpack Compose > Kotlin, Android development
Kotlin Multiplatform | KMP > Kotlin
Flutter > Dart
!Electron | ~Electron > JavaScript
!Unity | ~Unity | Unity3D | Unity 3D
Unreal Engine | Unreal | UE5 | UE4
Godot
Web development | web applications | web application development
Front-end development | frontend development | front end development | frontend engineering | front-end engineering > Web development
Back-end development | backend development | back end development | backend engineering | back-end engineering
Full-stack development | fullstack development | full stack development | full-stack engineering | full-stack > Front-end development, Back-end development

# Data
Apache Spark | =Spark | Spark SQL | Spark Streaming > Big data
PySpark > Apache Spark, Python
Apache Kafka | Kafka | Kafka Streams > Stream processing
Confluent > Apache Kafka
Apache Flink | Flink > Stream processing
Apache Beam | Google Dataflow | Cloud Dataflow | ~Dataflow
Apache Airflow | Airflow | Cloud Composer > Python, Data pipelines
Dagster > Python, Data pipelines
!Prefect | =Prefect > Python, Data pipelines
!dbt | dbt | dbt Core | dbt Cloud | data build tool > SQL
Databricks > Apache Spark
Delta Lake > Data lakes
Unity Catalog > Databricks
Apache Iceberg | Iceberg > Data lakes
Apache Hudi | Hudi > Data lakes
Apache Parquet | Parquet
Snowflake > SQL, Data warehousing
BigQuery | Google BigQuery | Big Query > SQL, Google Cloud, Data warehousing
Amazon Redshift | Redshift > SQL, AWS, Data warehousing
Azure Synapse | Synapse Analytics | Azure Synapse Analytics | ~Synapse > SQL, Azure, Data warehousing
Microsoft Fabric | MS Fabric | ~Fabric
Azure Data Factory | Data Factory | ~ADF > Azure, ETL
AWS Glue | ~Glue > AWS, ETL
Amazon Athena | ~Athena > AWS, SQL
Hadoop | HDFS | MapReduce > Big data
Apache Hive | ~Hive > SQL
Trino | Presto | PrestoDB > SQL
ClickHouse > SQL
DuckDB > SQL
Fivetran > ETL
Airbyte > ETL
Informatica > ETL
Talend > ETL
Power BI | PowerBI | MS Power BI | Microsoft Power BI > Business intelligence, Data visualisation
Tableau > Business intelligence, Data visualisation
Looker | LookML > Business intelligence, Data visualisation
Looker Studio | Google Data Studio | Data Studio > Business intelligence, Data visualisation
Qlik | QlikView | Qlik Sense > Business intelligence, Data visualisation
Metabase > Business intelligence, Data visualisation
!Hex | ~Hex
Apache Superset | ~Superset > Business intelligence, Data visualisation
!Excel | Microsoft Excel | MS Excel | =Excel | advanced Excel
Google Sheets
pandas > Python
NumPy > Python
Polars > Python
Jupyter | Jupyter notebooks | Jupyter Notebook > Python
Streamlit > Python
Data engineering > Data pipelines
Data modelling | data modeling | data models | data model | dimensional modelling | dimensional modeling | star schema | tietomallinnus | datamodellering
Data Vault | Data Vault 2.0 > Data modelling
ETL | ELT | ETL/ELT | ETL processes > Data pipelines
Data warehousing | data warehouse | data warehouses | DWH | tietovarasto
Data lakes | data lake | lakehouse | data lakehouse
Data pipelines | data pipeline
Data architecture | data platform architecture
Data platforms | data platform
Data governance
Data quality
Great Expectations > Data quality, Python
Data visualisation | data visualization | data visualisations | data visualizations
Big data
Data analysis | data analytics | analytics skills | data-analytiikka | dataanalys
Data science > Data analysis
Stream processing | streaming data | real-time data | event streaming
A/B testing | AB testing | A/B tests | experimentation
Product analytics
Statistics | statistical analysis | statistical modelling | statistical modeling | statistical methods
Business intelligence | =BI | BI tools
Google Analytics | GA4
Mixpanel > Product analytics
!Amplitude | ~Amplitude > Product analytics
PostHog > Product analytics
Master data management | ~MDM
Cognite Data Fusion

# AI and machine learning
Machine learning | =ML | koneoppiminen | koneoppimisen | maskininlärning
Deep learning | neural networks > Machine learning
Generative AI | GenAI | Gen AI | ChatGPT | generatiivinen tekoäly
Large language models | LLM | LLMs | large language model | kielimallit > Generative AI
AI agents | AI agent | agentic AI | agentic systems | agentic workflows | agentic workflow | agentic | agentic applications | multi-agent | multi-agent systems | autonomous agents | tekoälyagentit | tekoälyagentteja | tekoälyagenttien | AI-agentit | AI-agentteja | AI-agenttien | agentit | agentteja | agenttien > Large language models
Copilot Studio | Microsoft Copilot Studio > AI agents
RAG | retrieval-augmented generation | retrieval augmented generation > Large language models
Prompt engineering | prompting | prompt design | context engineering > Large language models
Model Context Protocol | =MCP > AI agents
LLM evaluation | evals | LLM evals | AI evaluation | evaluation frameworks | evaluation pipelines
Fine-tuning | finetuning | LoRA | RLHF > Machine learning
Natural language processing | NLP > Machine learning
Computer vision
Reinforcement learning > Machine learning
Recommender systems | recommendation systems | recommendation engines | recommendation system > Machine learning
Time series | time series analysis | time-series forecasting | demand forecasting
Speech recognition | ASR | text-to-speech | speech-to-text
MLOps | LLMOps | ML Ops
PyTorch > Python, Deep learning
TensorFlow > Python, Deep learning
Keras > Python, Deep learning
!JAX | =JAX > Python, Deep learning
scikit-learn | sklearn > Python, Machine learning
XGBoost | LightGBM > Machine learning
Hugging Face | HuggingFace > Machine learning
LangChain > Large language models, Python
LangGraph > AI agents, Python
LlamaIndex > Large language models, Python
CrewAI > AI agents, Python
AutoGen > AI agents, Python
Semantic Kernel > AI agents
OpenAI API | =OpenAI | OpenAI APIs > Large language models
OpenAI Agents SDK | Agents SDK > AI agents
Azure OpenAI | Azure OpenAI Service | Azure AI Foundry | Azure AI | Azure AI services > Azure, Large language models
Claude | Anthropic | Anthropic API > Large language models
!Gemini | =Gemini | Google Gemini > Large language models
!Mistral | =Mistral | Mistral AI > Large language models
AI coding assistants | GitHub Copilot | =Copilot | Claude Code | ~Cursor | Codex | AI coding tools | AI-assisted development | AI coding agents | coding agents | AI-assisted coding | AI assisted coding | AI-assisted engineering | AI-assisted programming | AI-native development | AI-native engineering | AI-first development | AI-augmented development | AI-accelerated development | AI to accelerate development | agentic coding | agentic engineering | agentic development | agentic software development
Vector databases | vector database | vector search | vector store | vector stores | pgvector | Pinecone | Weaviate | Qdrant | Milvus | FAISS
Embeddings > Machine learning
Knowledge graphs | knowledge graph
MLflow > MLOps
Kubeflow > MLOps, Kubernetes
!Ray | ~Ray | Ray Serve > Python
Gradio > Python
Weights & Biases | wandb > Machine learning
Amazon SageMaker | SageMaker | AWS SageMaker > AWS, Machine learning
Vertex AI | Google Vertex AI > Google Cloud, Machine learning
Amazon Bedrock | AWS Bedrock | ~Bedrock > AWS, Large language models
Azure Machine Learning | Azure ML > Azure, Machine learning
vLLM > Large language models
Ollama > Large language models
GPU computing | CUDA | GPU programming
High-performance computing | =HPC
ONNX
OpenCV > Computer vision
Langfuse | LangSmith > LLM evaluation

# Databases
PostgreSQL | Postgres > Relational databases
MySQL > Relational databases
MariaDB > Relational databases
SQL Server | Microsoft SQL Server | MSSQL | MS SQL | Azure SQL > Relational databases
Oracle Database | Oracle DB | ~Oracle > Relational databases
MongoDB | Mongo > NoSQL
Redis | Valkey
Cassandra | ScyllaDB > NoSQL
DynamoDB > NoSQL, AWS
Elasticsearch | Elastic Search | ELK | ELK Stack | Elastic Stack | Kibana
Apache Solr | Solr | Lucene | Apache Lucene
OpenSearch
Neo4j | graph databases | graph database
SQLite > Relational databases
Cosmos DB | CosmosDB | Azure Cosmos DB > NoSQL, Azure
Firebase | Firestore > NoSQL
Cloud Spanner | Google Spanner | =Spanner > Relational databases, Google Cloud
Supabase > PostgreSQL
CockroachDB > Relational databases
NoSQL | non-relational database | non-relational databases | document database | document databases | document stores | key-value store | key-value stores | key-value databases
Relational databases | relational database | relational and | relational or | RDBMS | relaatiotietokanta | relaatiotietokannat | relaatiotietokantojen | relaatiotietokantoja | relaatiotietokannoista | relationsdatabaser > SQL
InfluxDB | TimescaleDB | time-series databases
Prisma > SQL
SQLAlchemy > Python, Relational databases
Flyway > Relational databases
Liquibase > Relational databases

# Cloud and DevOps
AWS | Amazon Web Services | EC2 | S3
Azure | Microsoft Azure
Google Cloud | GCP | Google Cloud Platform
Cloudflare | Cloudflare Workers
Vercel
Heroku
Docker | Dockerfile | Docker Compose > Containers
Containers | containerisation | containerization | containerized applications | container orchestration
Kubernetes | K8s | EKS | AKS | GKE | Kubernetesin > Docker
!Helm | =Helm | Helm charts > Kubernetes
OpenShift > Kubernetes
Rancher > Kubernetes
Podman > Containers
Terraform | OpenTofu > Infrastructure as code
Pulumi > Infrastructure as code
Crossplane > Infrastructure as code, Kubernetes
CloudFormation | AWS CloudFormation > AWS, Infrastructure as code
AWS CDK | =CDK > AWS, Infrastructure as code
!Bicep | =Bicep > Azure, Infrastructure as code
Ansible > Infrastructure as code
!Puppet | =Puppet
!Chef | ~Chef
Infrastructure as code | IaC | infrastructure-as-code | infra-as-code
CI/CD | CI/CD pipelines | CI/CD pipeline | continuous integration | continuous delivery | continuous deployment | CI-CD | =CI
GitHub Actions > CI/CD, GitHub
GitLab CI | GitLab CI/CD | GitLab pipelines > CI/CD, GitLab
Jenkins > CI/CD
CircleCI > CI/CD
Buildkite > CI/CD
Azure DevOps | Azure Pipelines > CI/CD, Azure
Argo CD | ArgoCD | Argo > GitOps, Kubernetes
GitOps
Git | version control | source control
!GitHub | GitHub > Git
!GitLab | GitLab > Git
Bitbucket > Git
Linux | Ubuntu | Debian | Red Hat | RHEL | CentOS | Unix
Nginx
Serverless | AWS Lambda | ~Lambda | Azure Functions | Cloud Functions | Cloud Run | serverless architectures
Microservices | microservice | micro-services | microservice architecture | microservices architecture | mikropalvelut
Event-driven architecture | event-driven | event bus | event buses | event-driven systems | event-driven architectures | event sourcing
Distributed systems | distributed system
Software architecture | solution architecture | solutions architecture | system design | systems design | software design | ohjelmistoarkkitehtuuri | ratkaisuarkkitehtuuri | ratkaisuarkkitehtuurit | ratkaisuarkkitehtuureja | Softwarearchitektur | Lösungsarchitektur
Cloud architecture | cloud-native | cloud native | cloud solutions | pilviarkkitehtuuri
RabbitMQ | message queues | message queue | message brokers | ActiveMQ
!NATS | =NATS
Amazon SQS | ~SQS | ~SNS > AWS
Amazon EventBridge | EventBridge | AWS EventBridge > AWS
Amazon Kinesis | Kinesis | AWS Kinesis > AWS, Stream processing
Google Pub/Sub | Pub/Sub > Google Cloud
Observability | o11y | =APM | monitoring and alerting | application monitoring
Prometheus > Observability
Grafana | =Loki | =Mimir | Grafana Tempo | Grafana Cloud > Observability
OpenTelemetry | OTel > Observability
Datadog > Observability
New Relic > Observability
Splunk > Observability
!Sentry | =Sentry > Observability
Site reliability engineering | =SRE | site reliability | =SLOs | =SLIs
DevOps
DevSecOps > DevOps
Platform engineering | internal developer platform | developer platforms
FinOps
!Networking | ~networking | computer networking | cloud networking | network engineering | network protocols | networking protocols | networking concepts | networking fundamentals | networking basics | network fundamentals | networking technologies | computer networks | tietoverkot | tietoverkkojen | TCP/IP | =DNS | =VPN | =VPNs | load balancing | load balancers | tietoliikenne
Istio | service mesh > Kubernetes
!Temporal | ~Temporal | Temporal.io
OpenStack
VMware | vSphere
KVM | QEMU | virtualization | virtualisation | hypervisors
Ceph
LXD | LXC
Device management | Intune | Jamf
Bazel

# Testing
Test automation | automated testing | automated tests | automation testing | testing automation | test strategy and automation | QA automation | testiautomaatio | testautomation
Unit testing | unit tests | integration tests | integration testing
Test-driven development | TDD
Playwright > Test automation
Cypress > Test automation
Selenium > Test automation
!Jest | =Jest | Vitest > Unit testing, JavaScript
pytest > Unit testing, Python
JUnit > Unit testing, Java
Appium > Test automation
Robot Framework > Test automation
Postman
Load testing | performance testing | k6 | JMeter
Behaviour-driven development | BDD | Cucumber
Quality assurance | =QA | software testing | quality engineering | test strategy | test strategies | testing strategy | testing strategies | test processes | testing methodologies | ohjelmistotestaus

# Security
Application security | AppSec | secure coding | secure software development | product security > Cybersecurity
Cloud security > Cybersecurity
Cybersecurity | cyber security | information security | infosec | tietoturva | IT security
OWASP | OWASP Top 10 > Application security
Penetration testing | pentesting | penetration tests | ethical hacking > Cybersecurity
Threat modelling | threat modeling > Cybersecurity
Identity and access management | identity and access | =IAM | access management | =RBAC | =SCIM
HashiCorp Vault | ~Vault | OpenBao
OAuth | OAuth 2.0 | OAuth2 | OIDC | OpenID Connect
Single sign-on | =SSO | SAML > Identity and access management
Keycloak > Single sign-on
!Okta | =Okta | Auth0 > Single sign-on
Microsoft Entra ID | Entra ID | Azure AD | Active Directory > Single sign-on
SIEM | Microsoft Sentinel > Cybersecurity
Incident response
Vulnerability management > Cybersecurity
Cryptography | =PKI | encryption | =TLS
Zero trust
SOC 2
ISO 27001
NIST
NIS2
GDPR | data privacy | data protection
PCI DSS | PCI-DSS

# Ways of working
Agile | agile development | agile methodologies | agile methods | ketterä | ketterät menetelmät | ketterien menetelmien | ketteristä menetelmistä | ketterästi | agila | agilt | agilen Methoden
Scrum > Agile
Kanban > Agile
Jira
Confluence
Code reviews | code review
Pair programming
Domain-driven design | DDD
API design | API development | APIs | API integrations | API integration | rajapinnat
System integrations | integrations | integration development | integraatiot
Object-oriented programming | =OOP | object-oriented | object-oriented design | object-oriented development
Functional programming
Algorithms and data structures | data structures | algorithms
Open source | open-source
Technical writing | technical documentation | developer documentation
Requirements engineering | requirements gathering | requirements analysis | vaatimusmäärittely
Project management | projektinhallinta | projektledning
Product management
Stakeholder management | sidosryhmähallinta
Service management | ITIL | ITSM
Technical leadership | tech lead | technical lead

# Design and product
Figma
UX design | =UX | user experience | user experience design | UX/UI | UI/UX | käyttökokemus
UI design | user interface design
User research | usability testing
Design systems | design system
Prototyping | wireframing
Adobe Creative Suite | Adobe Creative Cloud | Photoshop | Illustrator | InDesign
Product discovery

# Business tools
Salesforce | SFDC | Salesforce CRM > CRM
HubSpot > CRM
Pipedrive > CRM
LinkedIn Sales Navigator | Sales Navigator
!SAP | =SAP > ERP
SAP S/4HANA | S/4HANA | SAP S4 | S/4 HANA | SAP HANA > SAP
NetSuite > ERP
!Workday | =Workday
Microsoft Dynamics 365 | Dynamics 365 | MS Dynamics | D365 > CRM, ERP
ServiceNow
Zendesk
!Intercom | =Intercom
Microsoft 365 | M365 | Office 365 | MS Office | Microsoft Office | Office 365 suite
Google Workspace | G Suite
SharePoint
Power Platform | Power Apps | PowerApps | Power Automate | Microsoft Power Platform
Workflow automation | Zapier | n8n | Make.com
Shopify
!Stripe | =Stripe
CRM | CRM systems | CRM tools
ERP | ERP systems | ERP system
SEO | search engine optimisation | search engine optimization
Google Ads
Financial modelling | financial modeling
Financial reporting | IFRS | US GAAP | GAAP
MEDDPICC | MEDDIC | MEDDICC | MEDD
Lean Six Sigma | Six Sigma | Lean manufacturing | Kaizen
Manufacturing execution systems | =MES

# Embedded and hardware
Embedded systems | embedded software | embedded development | embedded C | sulautetut järjestelmät | inbyggda system
Embedded Linux > Embedded systems, Linux
Firmware | firmware development | microcontrollers | microcontroller | STM32 | ARM Cortex | UART | I2C > Embedded systems
RTOS | FreeRTOS | Zephyr > Embedded systems
Yocto > Embedded Linux, Linux
Linux kernel | kernel development | device drivers > Linux
FPGA
PCB design | Altium | KiCad | Altium Designer
IoT | internet of things
!Arduino | Arduino | Raspberry Pi > Embedded systems
!CAN bus | CAN bus | CANbus
MQTT > IoT
OPC UA
!ROS | =ROS | =ROS2 | ROS 2 > Robotics
Robotics
Signal processing | digital signal processing | =DSP
RF engineering | RF design | RF systems | antenna design
Bluetooth Low Energy | BLE | Bluetooth
!Qt | =Qt | =QML > C++
CMake > C++
SolidWorks
CAD | AutoCAD | CATIA
Simulink > MATLAB
LabVIEW
!PLC | =PLC | PLC programming
Quantum computing | Qiskit | Cirq
GIS | PostGIS | QGIS | ArcGIS | paikkatieto | paikkatiedon | paikkatietoa | paikkatiedosta | paikkatietojärjestelmät
Computer graphics | Vulkan | OpenGL | DirectX | rendering engine
Blender
"""
