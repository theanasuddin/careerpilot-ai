"""The skills Landswell knows by name, for reading ads and CVs the same way.

One skill per line: its name, then other ways to write it, then after ">" the skills that
come with it. Someone who knows Next.js knows React, so a job asking for React fits.

A line only has names that mean the same. The app puts the first of them in the place of the
others, so with Vitest on Jest's line someone's CV would name a tool that they've never used.
What nearly does instead of what is in landswell/matching/related.py.

Names match in any case. Two marks limit that, for names that are also everyday words:

    =Rust   only with this capitalisation
    ~Go     only with this capitalisation, and only next to another skill from the list or
            before a word such as "developer". "Go" in "Python, Go and Rust" is a language;
            in "Go beyond the brief" it isn't.

A leading "!" on the name means the name itself isn't matched, only the forms after it.
"""

CATALOG = """
# Programming languages
Python | Python3 | Python 3
JavaScript | JS | ES6 | ECMAScript
TypeScript | ~TS > JavaScript
Java > Object-oriented programming
Kotlin
Scala
!C | ~C | C programming | =ANSI C
C++ | cpp | Modern C++
C# | C sharp | csharp > .NET, Object-oriented programming
!Go | Golang | ~Go
!Rust | =Rust
!Ruby | =Ruby
PHP
!Swift | ~Swift
Objective-C
!R | ~R | R programming
!Julia | ~Julia
!Dart | ~Dart
Elixir > Functional programming
Erlang > Functional programming
Haskell > Functional programming
Clojure > Functional programming
OCaml > Functional programming
F# > .NET, Functional programming
!Lisp | =Lisp | Common Lisp > Functional programming
!Perl | =Perl
!Lua | =Lua
!Tcl | =Tcl
!Delphi | =Delphi | Object Pascal
Visual Basic | VB6
VB.NET | Visual Basic .NET > .NET, Visual Basic
Fortran
!Ada | ~Ada
Assembly language | assembly programming | assembler programming | x86 assembly | ARM assembly
MATLAB
Wolfram Mathematica | Mathematica | Wolfram Language
!SAS | ~SAS | SAS programming | SAS Viya > Statistics
!Stata | =Stata > Statistics
SPSS | IBM SPSS | SPSS Statistics > Statistics
SQL
PL/SQL > SQL
T-SQL | Transact-SQL > SQL
Shell scripting | shell scripts | shell script | Unix shell
Bash > Shell scripting
PowerShell
Groovy
Solidity > Smart contracts
!Zig | =Zig
COBOL
VBA
ABAP > SAP
!Apex | ~Apex | Salesforce Apex > Salesforce
HTML | HTML5
CSS | CSS3 > HTML
XML | XML Schema
XSLT > XML
XPath > XML
VHDL
Verilog
SystemVerilog > Verilog

# Web and mobile
!React | =React | React.js | ReactJS | =REACT > JavaScript, CSS
React Native > React, JavaScript, Mobile development
!Expo | ~Expo > React Native
Next.js | NextJS > React, JavaScript
Gatsby | Gatsby.js > React
!Remix | ~Remix > React
Preact > JavaScript
Redux | Redux Toolkit > React
Zustand > React
MobX > JavaScript
TanStack Query | React Query > React
Material UI | MUI > React
Chakra UI > React
Ant Design > React
shadcn/ui | shadcn > React, Tailwind CSS
styled-components > React, CSS
Vue | Vue.js | VueJS | Vue 3 > JavaScript, CSS
Nuxt | Nuxt.js > Vue, JavaScript
Pinia > Vue
Vuex > Vue
!Angular | =Angular > TypeScript, CSS
AngularJS | Angular.js > JavaScript, CSS
NgRx > Angular
RxJS > JavaScript
Svelte > JavaScript, CSS
SvelteKit > Svelte
SolidJS | Solid.js > JavaScript
!Astro | ~Astro > JavaScript
Ember.js | EmberJS > JavaScript
Alpine.js | AlpineJS > JavaScript
htmx > HTML
jQuery > JavaScript
Web Components | custom elements > JavaScript
!Bootstrap | ~Bootstrap | Bootstrap 5 > CSS
Tailwind CSS | Tailwind | TailwindCSS > CSS
!Sass | =Sass | SCSS > CSS
Node.js | NodeJS | ~Node | Node js > JavaScript
!Express | Express.js | ExpressJS | ~Express > Node.js
NestJS | Nest.js > Node.js, TypeScript
Fastify > Node.js
!Deno | =Deno > TypeScript
!Bun | ~Bun > TypeScript
tRPC > TypeScript, API design
Django > Python
Django REST Framework | =DRF > Django, REST APIs
!Flask | =Flask > Python
FastAPI | Fast API > Python, REST APIs
Pydantic > Python
Celery > Python
!Spring | Spring Framework | ~Spring > Java
Spring Boot | Springboot > Spring, Java
Spring Security > Spring, Java
Spring Data | Spring Data JPA > Spring, Java
Spring Cloud > Spring, Java
Jakarta EE | Java EE | =J2EE | =JEE > Java
Jakarta Persistence | Java Persistence API | =JPA > Java
JSF | JavaServer Faces | Jakarta Server Faces | PrimeFaces > Java
JasperReports | Jasper Reports > Java
!Hibernate | =Hibernate > Java
MyBatis > Java, SQL
jOOQ > Java, SQL
Quarkus > Java
Micronaut > Java
!Vaadin | =Vaadin > Java
Vert.x > Java
!Netty | =Netty > Java
!Akka | =Akka | Akka.NET
GraalVM > Java
Apache Tomcat | Tomcat > Java
WildFly | JBoss | JBoss EAP > Jakarta EE
WebLogic | Oracle WebLogic > Jakarta EE
WebSphere | IBM WebSphere > Jakarta EE
Ktor > Kotlin
.NET | dotnet | .NET Core | .NET Framework
ASP.NET Core | ASP.NET | ASP.NET MVC > .NET
Blazor > .NET
WPF | Windows Presentation Foundation > .NET
Windows Forms | WinForms > .NET
SignalR > .NET
Entity Framework | EF Core > .NET
Ruby on Rails | =Rails | RoR > Ruby
Sidekiq > Ruby
Laravel > PHP
Livewire > Laravel
Symfony > PHP
CodeIgniter > PHP
CakePHP > PHP
!Yii | =Yii | =Yii2 > PHP
!Phoenix | ~Phoenix | Phoenix LiveView | Phoenix Framework > Elixir
Content management systems | content management system | =CMS | web content management
Headless CMS | headless content management > Content management systems
WordPress > Content management systems
Drupal > Content management systems
Joomla > Content management systems
TYPO3 > Content management systems
Umbraco > Content management systems, .NET
Sitecore > Content management systems, .NET
Optimizely | Episerver | Optimizely CMS > Content management systems
Liferay > Content management systems
Adobe Experience Manager | =AEM > Content management systems
Contentful > Headless CMS
Storyblok > Headless CMS
Strapi > Headless CMS
!Sanity | ~Sanity | Sanity.io > Headless CMS
Webflow
!Framer | ~Framer
Magento | Adobe Commerce
WooCommerce > WordPress
commercetools
GraphQL > API design
Apollo GraphQL | Apollo Client | Apollo Server > GraphQL
Hasura > GraphQL
REST APIs | RESTful APIs | REST API | =REST | RESTful | RESTful API | RESTful services | REST interfaces > API design
OpenAPI | =Swagger | OpenAPI Specification > API design
!SOAP | =SOAP | SOAP APIs | SOAP web services > API design
gRPC > API design, Protocol Buffers
Protocol Buffers | protobuf | protobufs
WebSockets | WebSocket
WebRTC
WebAssembly | WASM
Webpack
!Vite | =Vite
Storybook
Three.js | ThreeJS
WebGL
WebGPU
D3.js | D3 > JavaScript, Data visualisation
Web accessibility | WCAG | a11y | accessibility standards | saavutettavuus | saavutettavuuden | saavutettavuutta | saavutettavuudesta | saavutettavuusvaatimukset
Web performance | Core Web Vitals | web performance optimisation | web performance optimization > Web development
Micro frontends | microfrontends | microfrontend | micro frontend
Progressive web apps | PWA | PWAs
Mobile development | mobile app development | mobile application development | mobile apps | mobile applications | mobiilikehitys | mobiilisovelluskehitys
iOS development | iOS > Mobile development
Android development | Android > Mobile development
SwiftUI | Swift UI > Swift, iOS development
UIKit > Swift, iOS development
Xcode > iOS development
XCTest | XCUITest > iOS development, Unit testing
Jetpack Compose > Kotlin, Android development
Kotlin Multiplatform | KMP > Kotlin
!Espresso | ~Espresso > Android development, Test automation
Fastlane > Mobile development
Flutter > Dart, Mobile development
!Ionic | =Ionic > Mobile development
Apache Cordova | Cordova > Mobile development
Xamarin | Xamarin.Forms > .NET, Mobile development
.NET MAUI | =MAUI > .NET, Mobile development
!Electron | ~Electron > JavaScript
Game development | game programming | game engines | pelikehitys
!Unity | ~Unity | Unity3D | Unity 3D > Game development
Unreal Engine | Unreal | UE5 | UE4 > Game development
Godot > Game development
Extended reality | =XR | =VR | =AR/VR | =VR/AR | virtual reality | augmented reality | mixed reality
Web development | web applications | web application development
Front-end development | frontend development | front end development | frontend engineering | front-end engineering > Web development
Back-end development | backend development | back end development | backend engineering | back-end engineering
Full-stack development | fullstack development | full stack development | full-stack engineering | full-stack > Front-end development, Back-end development

# Data
Apache Spark | =Spark > Big data
Spark SQL > Apache Spark, SQL
Spark Streaming | Spark Structured Streaming | Structured Streaming > Apache Spark, Stream processing
PySpark > Apache Spark, Python
Apache Kafka | Kafka > Stream processing
Kafka Streams > Apache Kafka
Kafka Connect > Apache Kafka
ksqlDB | =KSQL > Apache Kafka, SQL
Confluent | Confluent Cloud | Confluent Platform > Apache Kafka
Redpanda > Stream processing
Apache Pulsar | ~Pulsar > Stream processing
Apache Flink | Flink > Stream processing
Apache Beam
Google Dataflow | Cloud Dataflow | Google Cloud Dataflow | ~Dataflow > Apache Beam, Google Cloud
Apache NiFi | NiFi > Data pipelines
Apache Airflow | Airflow > Python, Data pipelines
Cloud Composer | Google Cloud Composer > Apache Airflow, Google Cloud
Dagster > Python, Data pipelines
!Prefect | =Prefect > Python, Data pipelines
!Luigi | ~Luigi | Spotify Luigi > Python, Data pipelines
Kedro > Python, Data pipelines
!dbt | dbt | dbt Core | dbt Cloud | data build tool > SQL
SQLMesh > SQL
Databricks > Apache Spark
Azure Databricks > Databricks, Azure
Delta Lake > Data lakes
Unity Catalog > Databricks
Apache Iceberg | Iceberg > Data lakes
Apache Hudi | Hudi > Data lakes
Apache Parquet | Parquet
Apache Avro | Avro
Snowflake > SQL, Data warehousing
Snowpark > Snowflake
BigQuery | Google BigQuery | Big Query > SQL, Google Cloud, Data warehousing
Amazon Redshift | Redshift | AWS Redshift > SQL, AWS, Data warehousing
Azure Synapse | Synapse Analytics | Azure Synapse Analytics | ~Synapse > SQL, Azure, Data warehousing
Azure Data Lake | Azure Data Lake Storage | =ADLS | ADLS Gen2 > Azure, Data lakes
Microsoft Fabric | MS Fabric | ~Fabric
Azure Data Factory | Data Factory | ~ADF > Azure, ETL
AWS Glue | ~Glue > AWS, ETL
AWS Lake Formation | Lake Formation > AWS, Data lakes
Amazon Athena | ~Athena | AWS Athena > AWS, SQL
Hadoop | Apache Hadoop > Big data
!HDFS | =HDFS > Hadoop
MapReduce > Hadoop
Apache Hive | ~Hive > SQL
Apache HBase | HBase > NoSQL
Apache Impala | ~Impala > SQL
Trino > SQL
!Presto | =Presto | PrestoDB > SQL
Dremio > SQL
Teradata > SQL, Data warehousing
Vertica > SQL, Data warehousing
Exasol > SQL, Data warehousing
Greenplum > SQL, Data warehousing
ClickHouse > SQL
DuckDB > SQL
Apache Druid | ~Druid > SQL
Apache Pinot | ~Pinot > SQL
Fivetran > ETL
Airbyte > ETL
Informatica | Informatica PowerCenter > ETL
Talend > ETL
Matillion > ETL
SSIS | SQL Server Integration Services > SQL Server, ETL
SSRS | SQL Server Reporting Services > SQL Server, Business intelligence
SSAS | SQL Server Analysis Services > SQL Server, Business intelligence
Reverse ETL
Hightouch > Reverse ETL
Change data capture | ~CDC
Debezium > Change data capture
Power BI | PowerBI | MS Power BI | Microsoft Power BI > Business intelligence, Data visualisation
!DAX | ~DAX > Power BI
Power Query
Tableau > Business intelligence, Data visualisation
Looker > Business intelligence, Data visualisation
LookML > Looker
Looker Studio | Google Data Studio | Data Studio > Business intelligence, Data visualisation
Qlik > Business intelligence, Data visualisation
QlikView > Qlik
Qlik Sense > Qlik
Metabase > Business intelligence, Data visualisation
Apache Superset | ~Superset > Business intelligence, Data visualisation
MicroStrategy > Business intelligence, Data visualisation
Sisense > Business intelligence, Data visualisation
ThoughtSpot > Business intelligence, Data visualisation
!Domo | =Domo > Business intelligence, Data visualisation
IBM Cognos | Cognos | Cognos Analytics > Business intelligence, Data visualisation
SAP BusinessObjects | BusinessObjects > SAP, Business intelligence
SAP Analytics Cloud > SAP, Business intelligence, Data visualisation
SAP BW | SAP BW/4HANA | SAP Business Warehouse > SAP, Data warehousing
!Hex | ~Hex
!Excel | Microsoft Excel | MS Excel | =Excel | advanced Excel
Google Sheets
Alteryx | Alteryx Designer > Data analysis
KNIME > Data analysis
Dataiku > Data analysis
pandas > Python
GeoPandas > pandas, GIS
NumPy > Python
SciPy > Python
Polars > Python
!Dask | =Dask > Python
Matplotlib > Python, Data visualisation
Seaborn > Python, Data visualisation
Plotly | Plotly Dash > Data visualisation
statsmodels > Python, Statistics
Jupyter | Jupyter notebooks | Jupyter Notebook > Python
Streamlit > Python
Tidyverse > R
dplyr > R
ggplot2 | ggplot > R, Data visualisation
!Shiny | ~Shiny | R Shiny > R
Data engineering > Data pipelines
Data modelling | data modeling | data models | data model | tietomallinnus | datamodellering
Dimensional modelling | dimensional modeling | star schema | Kimball > Data modelling
Data Vault | Data Vault 2.0 > Data modelling
ETL | ETL/ELT | ETL processes > Data pipelines
ELT > Data pipelines
Data warehousing | data warehouse | data warehouses | DWH | tietovarasto
Data lakes | data lake
Data lakehouses | lakehouse | data lakehouse | lakehouse architecture > Data lakes
Data pipelines | data pipeline
Data architecture | data platform architecture
Data platforms | data platform
Data mesh
Data governance
Data catalogues | data catalogue | data catalog | data catalogs
Collibra > Data governance
Alation > Data governance
Microsoft Purview | Azure Purview > Data governance
OpenMetadata > Data catalogues
Data quality
Great Expectations > Data quality, Python
Data visualisation | data visualization | data visualisations | data visualizations
Big data
Data analysis | data analytics | analytics skills | data-analytiikka | dataanalys
Data science > Data analysis
Stream processing | streaming data | real-time data | event streaming
A/B testing | AB testing | A/B tests | experimentation
Statistics | statistical analysis | statistical modelling | statistical modeling | statistical methods
Bayesian statistics | Bayesian inference | Bayesian methods | Bayesian modelling | Bayesian modeling > Statistics
Causal inference > Statistics
Econometrics > Statistics
Mathematical optimisation | mathematical optimization | operations research | linear programming | combinatorial optimisation | combinatorial optimization
Gurobi > Mathematical optimisation
!OR-Tools | =OR-Tools | =OR Tools > Mathematical optimisation
Business intelligence | =BI | BI tools
Product analytics
Mixpanel > Product analytics
!Amplitude | ~Amplitude > Product analytics
PostHog > Product analytics
Hotjar > Product analytics
Web analytics | verkkoanalytiikka
Google Analytics | GA4 > Web analytics
Google Tag Manager > Web analytics
Adobe Analytics > Web analytics
Matomo > Web analytics
Piwik PRO > Web analytics
Master data management | ~MDM
Cognite Data Fusion
HL7
!FHIR | =FHIR | HL7 FHIR > HL7
DICOM
openEHR

# AI and machine learning
Machine learning | =ML | koneoppiminen | koneoppimisen | maskininlärning
Deep learning | neural networks | neural network > Machine learning
Graph neural networks | =GNN | =GNNs > Deep learning
Generative AI | GenAI | Gen AI | generatiivinen tekoäly
ChatGPT > Generative AI
Diffusion models | diffusion model | Stable Diffusion > Generative AI, Deep learning
Large language models | LLM | LLMs | large language model | kielimallit > Generative AI
Multimodal AI | multimodal models | vision-language models | vision language models | =VLM | =VLMs > Large language models
AI agents | AI agent | agentic AI | agentic systems | agentic workflows | agentic workflow | agentic | agentic applications | multi-agent | multi-agent systems | autonomous agents | tekoälyagentit | tekoälyagentteja | tekoälyagenttien | AI-agentit | AI-agentteja | AI-agenttien | agentit | agentteja | agenttien > Large language models
Copilot Studio | Microsoft Copilot Studio > AI agents
Conversational AI | chatbots | chatbot | voice agents | voice AI
RAG | retrieval-augmented generation | retrieval augmented generation > Large language models
Prompt engineering | prompting | prompt design > Large language models
Context engineering > Prompt engineering
Model Context Protocol | =MCP > AI agents
LLM evaluation | evals | LLM evals | AI evaluation | evaluation frameworks | evaluation pipelines
Fine-tuning | finetuning | =PEFT > Machine learning
!LoRA | =LoRA | =QLoRA > Fine-tuning
RLHF > Fine-tuning, Reinforcement learning
Natural language processing | NLP > Machine learning
spaCy > Python, Natural language processing
NLTK > Python, Natural language processing
!BERT | =BERT > Natural language processing
Computer vision | machine vision | konenäkö | konenäön | datorseende
Object detection > Computer vision
!YOLO | =YOLO > Object detection
Image processing | image analysis | kuvankäsittely | bildbehandling
OpenCV > Computer vision
Point clouds | point cloud | LiDAR
Reinforcement learning > Machine learning
Recommender systems | recommendation systems | recommendation engines | recommendation system > Machine learning
Time series | time series analysis | time-series forecasting | time series forecasting
Demand forecasting > Time series
Anomaly detection > Machine learning
Speech recognition | ASR | speech-to-text
Speech synthesis | text-to-speech | =TTS
MLOps | ML Ops
LLMOps > MLOps, Large language models
Feature stores | feature store > MLOps
!Feast | ~Feast > Feature stores
Tecton > Feature stores
Model serving | model deployment | ML model deployment > MLOps
KServe > Model serving, Kubernetes
BentoML > Model serving
TorchServe > Model serving, PyTorch
NVIDIA Triton | Triton Inference Server > Model serving
Model optimisation | model optimization | inference optimisation | inference optimization | model quantisation | model quantization | model compression
Distributed training | distributed model training | multi-GPU training > Deep learning
Edge AI | on-device AI | TinyML
PyTorch > Python, Deep learning
PyTorch Lightning > PyTorch
TensorFlow > Python, Deep learning
TensorFlow Lite | TFLite | LiteRT > TensorFlow
Keras > Python, Deep learning
!JAX | =JAX > Python, Deep learning
scikit-learn | sklearn > Python, Machine learning
XGBoost > Machine learning
LightGBM > Machine learning
CatBoost > Machine learning
Hugging Face | HuggingFace > Machine learning
LangChain > Large language models, Python
LangGraph > AI agents, Python
LlamaIndex > Large language models, Python
!Haystack | ~Haystack > Large language models, Python
DSPy > Large language models, Python
CrewAI > AI agents, Python
AutoGen > AI agents, Python
PydanticAI | Pydantic AI > AI agents, Pydantic
Semantic Kernel > AI agents
OpenAI Agents SDK | Agents SDK > AI agents
Google ADK | Google Agent Development Kit | Agent Development Kit > AI agents
Vercel AI SDK > Large language models
OpenAI API | =OpenAI | OpenAI APIs > Large language models
Azure OpenAI | Azure OpenAI Service > Azure, Large language models
Azure AI Foundry | Microsoft Foundry | Azure AI Studio | Azure AI | Azure AI services > Azure, Large language models
Azure AI Search | Azure Cognitive Search > Azure
Claude | Anthropic | Anthropic API > Large language models
!Gemini | =Gemini | Google Gemini > Large language models
!Mistral | =Mistral | Mistral AI > Large language models
!Llama | =Llama | =LLaMA > Large language models
!Cohere | =Cohere > Large language models
Microsoft Copilot | Microsoft 365 Copilot | M365 Copilot > Generative AI
AI coding assistants | =Copilot | AI coding tools | AI-assisted development | AI coding agents | coding agents | AI-assisted coding | AI assisted coding | AI-assisted engineering | AI-assisted programming | AI-native development | AI-native engineering | AI-first development | AI-augmented development | AI-accelerated development | AI to accelerate development | agentic coding | agentic engineering | agentic development | agentic software development
GitHub Copilot > AI coding assistants
Claude Code > AI coding assistants
!Cursor | ~Cursor > AI coding assistants
Codex | OpenAI Codex > AI coding assistants
Vector databases | vector database | vector search | vector store | vector stores | vector DB | vector DBs
pgvector > Vector databases, PostgreSQL
Pinecone > Vector databases
Weaviate > Vector databases
Qdrant > Vector databases
Milvus > Vector databases
!Chroma | ~Chroma | ChromaDB > Vector databases
FAISS > Vector databases
Embeddings > Machine learning
Information retrieval | search relevance | semantic search
Knowledge graphs | knowledge graph
Semantic web | linked data | =RDF | =SPARQL | ontology engineering
MLflow > MLOps
Kubeflow > MLOps, Kubernetes
Metaflow > MLOps, Python
ZenML > MLOps, Python
ClearML > MLOps
!DVC | =DVC | Data Version Control > MLOps
!Ray | ~Ray | Ray Serve > Python
Gradio > Python
Weights & Biases | wandb > Machine learning
Amazon SageMaker | SageMaker | AWS SageMaker > AWS, Machine learning
Vertex AI | Google Vertex AI > Google Cloud, Machine learning
Amazon Bedrock | AWS Bedrock | ~Bedrock > AWS, Large language models
Azure Machine Learning | Azure ML > Azure, Machine learning
vLLM > Large language models
Ollama > Large language models
llama.cpp > Large language models
GPU computing | GPU programming
CUDA > GPU computing
OpenCL > GPU computing
TensorRT > GPU computing
High-performance computing | =HPC
ONNX | ONNX Runtime
Langfuse > LLM evaluation
LangSmith > LLM evaluation
AI governance | AI compliance
Responsible AI | ethical AI | AI ethics | trustworthy AI
EU AI Act | AI Act > AI governance
AI safety
Explainable AI | =XAI | model interpretability > Machine learning

# Databases
PostgreSQL | Postgres > Relational databases
MySQL > Relational databases
MariaDB > Relational databases
SQL Server | Microsoft SQL Server | MSSQL | MS SQL > Relational databases
Azure SQL | Azure SQL Database > SQL Server, Azure
Oracle Database | Oracle DB | ~Oracle > Relational databases
IBM Db2 | Db2 > Relational databases
SQLite > Relational databases
Amazon RDS | =RDS | AWS RDS > AWS, Relational databases
Amazon Aurora | ~Aurora > AWS, Relational databases
Google Cloud SQL | Cloud SQL > Google Cloud, Relational databases
Cloud Spanner | Google Spanner | =Spanner > Relational databases, Google Cloud
CockroachDB > Relational databases
Supabase > PostgreSQL
MongoDB | Mongo | MongoDB Atlas > NoSQL
Redis
Valkey > Redis
Memcached
Cassandra | Apache Cassandra > NoSQL
ScyllaDB > Cassandra, NoSQL
DynamoDB | Amazon DynamoDB | AWS DynamoDB > NoSQL, AWS
Cosmos DB | CosmosDB | Azure Cosmos DB > NoSQL, Azure
Couchbase > NoSQL
CouchDB > NoSQL
Firebase > NoSQL
Firestore | Cloud Firestore > Firebase
Elasticsearch | Elastic Search
Kibana > Elasticsearch
Logstash
Elastic Stack | ELK Stack | ELK > Elasticsearch, Kibana, Logstash
OpenSearch
Apache Lucene | Lucene
Apache Solr | Solr > Apache Lucene
Algolia
Graph databases | graph database
Neo4j > Graph databases
Amazon Neptune > Graph databases, AWS
ArangoDB > Graph databases, NoSQL
NoSQL | non-relational database | non-relational databases | document database | document databases | document stores | key-value store | key-value stores | key-value databases
Relational databases | relational database | relational and | relational or | RDBMS | relaatiotietokanta | relaatiotietokannat | relaatiotietokantojen | relaatiotietokantoja | relaatiotietokannoista | relationsdatabaser > SQL
Time-series databases | time-series database
InfluxDB > Time-series databases
TimescaleDB > Time-series databases, PostgreSQL
!kdb+ | kdb+ | =kdb
Database design | database modelling | database modeling | schema design | database schema | database schemas | designing databases | designed databases | tietokantasuunnittelu
Database administration | database administrator | =DBA
Apache ZooKeeper | ZooKeeper
etcd
MinIO
Prisma > SQL
SQLAlchemy > Python, Relational databases
Drizzle ORM > SQL, TypeScript
TypeORM > SQL, TypeScript
Sequelize > SQL, Node.js
Flyway > Relational databases
Liquibase > Relational databases

# Cloud and DevOps
AWS | Amazon Web Services
Amazon EC2 | =EC2 | AWS EC2 > AWS
Amazon S3 | =S3 | AWS S3 > AWS
Amazon ECS | ~ECS | AWS ECS | Elastic Container Service > AWS, Containers
AWS Fargate | Fargate > AWS, Containers
Amazon EKS | =EKS | AWS EKS | Elastic Kubernetes Service > AWS, Kubernetes
AWS Lambda | ~Lambda | Lambda functions > AWS, Serverless
AWS Step Functions | Step Functions > AWS, Serverless
AWS SAM | Serverless Application Model > AWS, Serverless
AWS IAM > AWS, Identity and access management
Amazon CloudWatch | CloudWatch | AWS CloudWatch > AWS, Observability
Amazon CloudFront | CloudFront | AWS CloudFront > AWS
Amazon Cognito | AWS Cognito | ~Cognito > AWS
Amazon API Gateway | AWS API Gateway > AWS, API management
Amazon SQS | ~SQS | AWS SQS > AWS, Message queues
Amazon SNS | ~SNS | AWS SNS > AWS
Amazon EventBridge | EventBridge | AWS EventBridge > AWS
Amazon Kinesis | Kinesis | AWS Kinesis > AWS, Stream processing
AWS Amplify > AWS
Azure | Microsoft Azure
Azure App Service | Azure App Services > Azure
Azure Functions | Azure Function Apps > Azure, Serverless
Azure Kubernetes Service | =AKS > Azure, Kubernetes
Azure Blob Storage | Azure Storage > Azure
Azure Logic Apps | Logic Apps > Azure
Azure Service Bus | =Service Bus > Azure, Message queues
Azure Event Hubs | Azure Event Hub | Event Hubs > Azure, Stream processing
Azure Event Grid | Event Grid > Azure
Azure API Management | Azure APIM > Azure, API management
Azure Monitor | Azure Application Insights | Application Insights > Azure, Observability
!KQL | =KQL | Kusto | Kusto Query Language
Azure DevOps > CI/CD
Azure Pipelines > Azure DevOps
Google Cloud | GCP | Google Cloud Platform
Google Kubernetes Engine | =GKE > Google Cloud, Kubernetes
Google Cloud Functions | Cloud Functions > Google Cloud, Serverless
Google Cloud Run | Cloud Run > Google Cloud, Serverless, Containers
Google Pub/Sub | Pub/Sub | Google Cloud Pub/Sub > Google Cloud, Message queues
Oracle Cloud | Oracle Cloud Infrastructure | Oracle OCI
Cloudflare
Cloudflare Workers > Cloudflare, Serverless
Vercel
Netlify
Heroku
DigitalOcean
Hetzner | Hetzner Cloud
Docker | Dockerfile | Dockerfiles > Containers
Docker Compose > Docker
Docker Swarm > Docker
Containers | containerisation | containerization | containerized applications | containerised applications | container orchestration
Podman > Containers
LXC > Containers, Linux
LXD > LXC
Kubernetes | K8s | Kubernetesin > Docker
K3s > Kubernetes
!Helm | =Helm | Helm charts > Kubernetes
Kustomize > Kubernetes
Karpenter > Kubernetes
!KEDA | =KEDA > Kubernetes
Knative > Kubernetes, Serverless
Cilium > Kubernetes
OpenShift > Kubernetes
Rancher > Kubernetes
Service mesh | service meshes > Kubernetes
Istio > Service mesh
Linkerd > Service mesh
Envoy Proxy | ~Envoy
eBPF > Linux
Infrastructure as code | IaC | infrastructure-as-code | infra-as-code
Terraform | HashiCorp Terraform > Infrastructure as code
OpenTofu > Terraform
Terragrunt > Terraform
Pulumi > Infrastructure as code
Crossplane > Infrastructure as code, Kubernetes
CloudFormation | AWS CloudFormation > AWS, Infrastructure as code
AWS CDK | =CDK > AWS, Infrastructure as code
!Bicep | =Bicep | Azure Bicep > Azure, Infrastructure as code
ARM templates | Azure Resource Manager > Azure, Infrastructure as code
Ansible > Infrastructure as code
!Puppet | =Puppet
!Chef | ~Chef
SaltStack
HashiCorp Packer | ~Packer
!Vagrant | =Vagrant
HashiCorp Nomad | ~Nomad
HashiCorp Consul | ~Consul
!Nix | =Nix | NixOS
Policy as code
Open Policy Agent | =OPA > Policy as code
Kyverno > Policy as code, Kubernetes
CI/CD | CI/CD pipelines | CI/CD pipeline | continuous integration | continuous delivery | continuous deployment | CI-CD | =CI
GitHub Actions > CI/CD, GitHub
GitLab CI | GitLab CI/CD | GitLab pipelines > CI/CD, GitLab
Bitbucket Pipelines > CI/CD, Bitbucket
Jenkins > CI/CD
CircleCI > CI/CD
Buildkite > CI/CD
TeamCity > CI/CD
Travis CI | TravisCI > CI/CD
Atlassian Bamboo | ~Bamboo > CI/CD
Octopus Deploy > CI/CD
Tekton > CI/CD, Kubernetes
!Spinnaker | =Spinnaker > CI/CD
Argo CD | ArgoCD | Argo > GitOps, Kubernetes
Argo Workflows > Kubernetes
Flux CD | FluxCD | ~Flux > GitOps, Kubernetes
GitOps
Version control | source control | version control systems | versionhallinta
Git > Version control
!GitHub | GitHub > Git
!GitLab | GitLab > Git
Bitbucket > Git
Subversion | =SVN > Version control
Perforce | Helix Core > Version control
Gradle
!Maven | =Maven | Apache Maven
Bazel
Linux | GNU/Linux
Ubuntu > Linux
Debian > Linux
Red Hat Enterprise Linux | RHEL | Red Hat Linux | Red Hat > Linux
CentOS > Linux
Unix
Windows Server | Windows Servers
System administration | systems administration | sysadmin | Windows administration | järjestelmäylläpito
Nginx
Apache HTTP Server | Apache HTTPD | Apache web server
HAProxy > Load balancing
Traefik
Serverless | serverless architectures | serverless computing
Microservices | microservice | micro-services | microservice architecture | microservices architecture | mikropalvelut
Event-driven architecture | event-driven | event bus | event buses | event-driven systems | event-driven architectures
Event sourcing > Event-driven architecture
!CQRS | =CQRS
Distributed systems | distributed system
Software architecture | software design | ohjelmistoarkkitehtuuri | Softwarearchitektur
System design | systems design > Software architecture
Solution architecture | solutions architecture | ratkaisuarkkitehtuuri | ratkaisuarkkitehtuurit | ratkaisuarkkitehtuureja | Lösungsarchitektur > Software architecture
Enterprise architecture | kokonaisarkkitehtuuri
TOGAF > Enterprise architecture
ArchiMate > Enterprise architecture
Cloud architecture | cloud-native | cloud native | cloud solutions | pilviarkkitehtuuri
Cloud migration | cloud migrations
API management | API gateway | API gateways
Apigee > API management
Kong Gateway | Kong API Gateway | Kong Konnect > API management
WSO2 > API management
Message queues | message queue | message queuing | message brokers | message broker
RabbitMQ > Message queues
ActiveMQ | Apache ActiveMQ > Message queues
IBM MQ | WebSphere MQ > Message queues
!NATS | =NATS > Message queues
Observability | o11y | =APM | monitoring and alerting | application monitoring
Prometheus > Observability
PromQL > Prometheus
Grafana | Grafana Cloud > Observability
Grafana Loki | ~Loki > Grafana
Grafana Mimir | ~Mimir > Grafana
Grafana Tempo > Grafana
OpenTelemetry | OTel > Observability
Jaeger Tracing | ~Jaeger > Observability
Datadog > Observability
New Relic > Observability
Dynatrace > Observability
AppDynamics > Observability
Honeycomb.io | ~Honeycomb > Observability
Splunk > Observability
VictoriaMetrics > Observability
Fluentd > Observability
Fluent Bit > Observability
Zabbix > Observability
Nagios > Observability
!Sentry | =Sentry > Observability
PagerDuty
Site reliability engineering | =SRE | site reliability
Service level objectives | service level objective | =SLOs | =SLO | =SLIs > Site reliability engineering
Chaos engineering
DevOps
DevSecOps > DevOps
Platform engineering | internal developer platform | developer platforms
Backstage.io | ~Backstage > Platform engineering
FinOps | cloud cost optimisation | cloud cost optimization
!Networking | ~networking | computer networking | cloud networking | network engineering | network protocols | networking protocols | networking concepts | networking fundamentals | networking basics | network fundamentals | networking technologies | computer networks | tietoverkot | tietoverkkojen | tietoliikenne
TCP/IP > Networking
!DNS | =DNS > Networking
!DHCP | =DHCP > Networking
!VPN | =VPN | =VPNs > Networking
!VLAN | =VLAN | =VLANs > Networking
!BGP | =BGP > Networking
!OSPF | =OSPF > Networking
!MPLS | =MPLS > Networking
SD-WAN > Networking
IPv6 > Networking
Load balancing | load balancers | load balancer > Networking
Virtual private clouds | virtual private cloud | =VPC | =VPCs > Networking
Content delivery networks | content delivery network | =CDN | =CDNs
Software-defined networking | =SDN | =NFV > Networking
Network automation > Networking
!Cisco | ~Cisco | Cisco IOS | Cisco Meraki > Networking
Wireshark > Networking
!Temporal | ~Temporal | Temporal.io
OpenStack
Virtualisation | virtualization | hypervisors | hypervisor
VMware > Virtualisation
VMware vSphere | vSphere | =ESXi > VMware
KVM > Virtualisation, Linux
QEMU > Virtualisation
Hyper-V > Virtualisation
Proxmox | Proxmox VE > Virtualisation
Citrix
Ceph
Device management | mobile device management | endpoint management
Microsoft Intune | Intune > Device management
Jamf | Jamf Pro > Device management
Microsoft Configuration Manager | =SCCM | =MECM > Device management
Mainframes | mainframe | mainframe systems
z/OS > Mainframes
!CICS | =CICS > Mainframes
!IBM i | =IBM i | AS/400 | iSeries

# Testing
Test automation | automated testing | automated tests | automation testing | testing automation | test strategy and automation | QA automation | testiautomaatio | testautomation
Unit testing | unit tests | unit test | unit and integration tests | unit and integration testing
Integration testing | integration tests
End-to-end testing | end-to-end tests | E2E testing | E2E tests > Test automation
Test-driven development | TDD
Playwright > Test automation
Cypress > Test automation
Selenium | Selenium WebDriver > Test automation
Puppeteer > Test automation
WebdriverIO > Test automation
!Jest | =Jest > Unit testing, JavaScript
Vitest > Unit testing, JavaScript
!Mocha | ~Mocha | Mocha.js > Unit testing, JavaScript
!Jasmine | ~Jasmine > Unit testing, JavaScript
React Testing Library | =Testing Library > React, Unit testing
pytest > Unit testing, Python
JUnit | JUnit 5 > Unit testing, Java
Mockito > Unit testing, Java
TestNG > Unit testing, Java
NUnit > Unit testing, .NET
xUnit | xUnit.net > Unit testing, .NET
PHPUnit > Unit testing, PHP
RSpec > Unit testing, Ruby
GoogleTest | Google Test | gtest > Unit testing, C++
Appium > Test automation
Robot Framework > Test automation
Testcontainers > Integration testing, Docker
REST Assured > Test automation, Java
Postman
SoapUI | SOAP UI | ReadyAPI > Test automation
Load testing | performance testing | performance tests | load tests | stress testing
k6 | Grafana k6 > Load testing
JMeter | Apache JMeter > Load testing
!Gatling | =Gatling > Load testing
Locust.io | ~Locust > Load testing
Behaviour-driven development | BDD | behavior-driven development
Cucumber | Gherkin > Behaviour-driven development
SpecFlow > Behaviour-driven development, .NET
Contract testing | consumer-driven contracts
Tricentis Tosca | ~Tosca > Test automation
Katalon > Test automation
Quality assurance | =QA | quality engineering | test strategy | test strategies | testing strategy | testing strategies | test processes | testing methodologies
Software testing | ohjelmistotestaus | mjukvarutestning > Quality assurance
Manual testing > Quality assurance
Exploratory testing > Quality assurance
Regression testing | regression tests > Quality assurance
ISTQB > Quality assurance
Static code analysis | static analysis
SonarQube | SonarCloud > Static code analysis
Fuzz testing | fuzzing

# Security
Application security | AppSec | secure coding | secure software development | product security > Cybersecurity
Application security testing | =SAST | =DAST | SAST/DAST > Application security
Software supply chain security | supply chain security | =SBOM | =SBOMs | =SLSA > Application security
Snyk > Application security
Cloud security > Cybersecurity
Network security > Cybersecurity, Networking
Firewalls | firewall | palomuurit | palomuuri > Networking
Palo Alto Networks | Palo Alto firewalls > Firewalls
Fortinet | FortiGate > Firewalls
Endpoint security | endpoint protection | endpoint detection and response | =EDR | =XDR > Cybersecurity
CrowdStrike > Endpoint security
Microsoft Defender | Defender for Endpoint | Defender for Cloud > Cybersecurity
OT security | operational technology security | ICS security > Cybersecurity
Cybersecurity | cyber security | information security | infosec | tietoturva | IT security
OWASP | OWASP Top 10 > Application security
Penetration testing | pentesting | penetration tests | ethical hacking > Cybersecurity
Burp Suite > Penetration testing
Metasploit > Penetration testing
Kali Linux > Linux, Penetration testing
Threat modelling | threat modeling > Cybersecurity
Threat intelligence | cyber threat intelligence > Cybersecurity
Threat hunting > Cybersecurity
Detection engineering | threat detection > Cybersecurity
MITRE ATT&CK > Cybersecurity
Reverse engineering
Malware analysis > Cybersecurity
Digital forensics | =DFIR > Cybersecurity
Security operations | security operations center | security operations centre | =SOC > Cybersecurity
Security architecture > Cybersecurity
Identity and access management | identity and access | =IAM | access management
Role-based access control | =RBAC > Identity and access management
!SCIM | =SCIM > Identity and access management
Active Directory > Identity and access management
LDAP > Identity and access management
Kerberos
HashiCorp Vault | ~Vault
OpenBao > HashiCorp Vault
Secrets management | secret management
OAuth | OAuth 2.0 | OAuth2
OpenID Connect | OIDC > OAuth
JSON Web Tokens | JSON Web Token | JWT | JWTs
Single sign-on | =SSO > Identity and access management
SAML | SAML 2.0 > Single sign-on
Multi-factor authentication | multifactor authentication | two-factor authentication | ~MFA | ~2FA
Keycloak > Single sign-on
!Okta | =Okta > Single sign-on
Auth0 > Single sign-on
Microsoft Entra ID | Entra ID | Azure AD | Azure Active Directory > Single sign-on
SIEM > Cybersecurity
!SOAR | =SOAR > Cybersecurity
Microsoft Sentinel | Azure Sentinel > SIEM
IBM QRadar | QRadar > SIEM
Wazuh > SIEM
Incident response
Vulnerability management | vulnerability scanning > Cybersecurity
Cryptography | encryption
!PKI | =PKI | public key infrastructure > Cryptography
!TLS | =TLS | SSL/TLS | TLS/SSL | =SSL > Cryptography
Zero trust
SOC 2
ISO 27001 | ISO/IEC 27001 | ISO27001
NIST
NIS2 | NIS 2
Digital Operational Resilience Act | ~DORA
Cyber Resilience Act | =CRA
IEC 62443 | ISA/IEC 62443 > OT security
Katakri > Cybersecurity
Data protection | data privacy | privacy by design | tietosuoja
GDPR > Data protection
HIPAA > Data protection
PCI DSS | PCI-DSS
TISAX
!Common Criteria | =Common Criteria
CISSP > Cybersecurity
CISM > Cybersecurity
CISA > Cybersecurity
OSCP > Penetration testing

# Ways of working
Agile | agile development | agile methodologies | agile methods | ketterä | ketterät menetelmät | ketterien menetelmien | ketteristä menetelmistä | ketterästi | agila | agilt | agilen Methoden
Scrum > Agile
Kanban > Agile
!SAFe | =SAFe | Scaled Agile | Scaled Agile Framework > Agile
Extreme programming > Agile
Jira
Confluence
Code reviews | code review
Pair programming
Trunk-based development
Domain-driven design | DDD
Clean architecture | hexagonal architecture > Software architecture
Design patterns | software design patterns
API design | API development | APIs | API integrations | API integration | rajapinnat
System integrations | integrations | integration development | integraatiot
Object-oriented programming | =OOP | object-oriented | object-oriented design | object-oriented development
Functional programming
Concurrent programming | multithreading | multi-threading | multithreaded programming | parallel programming | parallel computing
Algorithms and data structures | data structures | algorithms
Open source | open-source
Technical writing | technical documentation | developer documentation
!LaTeX | =LaTeX
Feature flags | feature flag | feature toggles
LaunchDarkly > Feature flags
Requirements engineering | requirements gathering | requirements analysis | vaatimusmäärittely
Business analysis | liiketoiminta-analyysi
Business process modelling | business process modeling | process modelling | process modeling
BPMN > Business process modelling
Camunda > BPMN
UML
Model-based systems engineering | =MBSE
SysML > Model-based systems engineering
Project management | projektinhallinta | projektledning
PRINCE2 > Project management
!PMP | =PMP | Project Management Professional > Project management
!IPMA | =IPMA > Project management
Product management
Stakeholder management | sidosryhmähallinta
Service management | ITSM
ITIL > Service management
Technical leadership | tech lead | technical lead
People management | line management | team leadership

# Design and product
Figma
!Sketch | ~Sketch
Adobe XD
UX design | =UX | user experience | user experience design | UX/UI | UI/UX | käyttökokemus
UI design | user interface design
User research
Usability testing > User research
Interaction design
Information architecture
Service design | palvelumuotoilu
Visual design
Graphic design | graafinen suunnittelu
Motion design | motion graphics
UX writing | content design
Design systems | design system
Prototyping
Wireframing | wireframes > Prototyping
Adobe Creative Cloud | Adobe Creative Suite
Photoshop | Adobe Photoshop > Adobe Creative Cloud
!Illustrator | =Illustrator | Adobe Illustrator > Adobe Creative Cloud
InDesign | Adobe InDesign > Adobe Creative Cloud
!After Effects | =After Effects | Adobe After Effects > Adobe Creative Cloud
Premiere Pro | Adobe Premiere Pro | Adobe Premiere > Adobe Creative Cloud
Canva
3D modelling | 3D modeling
Blender > 3D modelling
Autodesk Maya > 3D modelling
3ds Max > 3D modelling
Cinema 4D > 3D modelling
SideFX Houdini | =Houdini > 3D modelling
Product discovery

# Business tools
Salesforce | SFDC | Salesforce CRM > CRM
Lightning Web Components | =LWC > Salesforce, JavaScript
Salesforce Marketing Cloud > Salesforce, Marketing automation
HubSpot > CRM
Pipedrive > CRM
LinkedIn Sales Navigator | Sales Navigator
!SAP | =SAP > ERP
SAP S/4HANA | S/4HANA | SAP S4 | S/4 HANA > SAP
SAP HANA > SAP, SQL
SAP BTP | SAP Business Technology Platform > SAP
SAP Fiori > SAP
SAPUI5 | SAP UI5 | =UI5 > SAP, JavaScript
SAP SuccessFactors | SuccessFactors > SAP
NetSuite | Oracle NetSuite > ERP
Oracle Fusion | Oracle Fusion Cloud | Oracle ERP Cloud > ERP
Oracle E-Business Suite | Oracle EBS > ERP
Oracle APEX > Oracle Database
PeopleSoft > ERP
Odoo > ERP
IFS Cloud | IFS Applications | ~IFS > ERP
!Workday | =Workday
Microsoft Dynamics 365 | Dynamics 365 | MS Dynamics | D365 > CRM, ERP
!Business Central | =Business Central | Dynamics 365 Business Central > Microsoft Dynamics 365
Dynamics NAV | Navision > ERP
ServiceNow
Zendesk
!Intercom | =Intercom
Microsoft 365 | M365 | Office 365 | Office 365 suite
Microsoft Office | MS Office > Microsoft 365
Microsoft Exchange | Exchange Server | Exchange Online
Google Workspace | G Suite
SharePoint
Power Platform | Microsoft Power Platform
Power Apps | PowerApps | Microsoft Power Apps > Power Platform
Power Automate | Microsoft Power Automate > Power Platform, Workflow automation
Microsoft Dataverse | Dataverse > Power Platform
Workflow automation
Zapier > Workflow automation
n8n > Workflow automation
Make.com > Workflow automation
Robotic process automation | =RPA | ohjelmistorobotiikka
UiPath > Robotic process automation
Blue Prism > Robotic process automation
Automation Anywhere > Robotic process automation
Low-code development | low-code | low-code platforms | low-code/no-code | no-code
OutSystems > Low-code development
Mendix > Low-code development
Process mining
Celonis > Process mining
MuleSoft | Mule ESB > System integrations
Boomi | Dell Boomi > System integrations
BizTalk | BizTalk Server > System integrations
Frends > System integrations
Workato > System integrations
webMethods > System integrations
TIBCO > System integrations
Apache Camel | ~Camel > System integrations, Java
Electronic data interchange | EDIFACT > System integrations
Shopify | Shopify Plus
!Stripe | =Stripe
!Adyen | =Adyen
Payment systems | payment gateways | payment gateway | payment integrations
ISO 20022 > Payment systems
PSD2 | PSD3
Open banking
Anti-money laundering | =AML | AML/KYC
!Know your customer | =Know Your Customer | =know-your-customer | =Know-Your-Customer | =KYC
Blockchain | distributed ledger technology
Smart contracts > Blockchain
Ethereum > Blockchain
Web3 > Blockchain
CRM | CRM systems | CRM tools
ERP | ERP systems | ERP system
SEO | search engine optimisation | search engine optimization
Search engine marketing | ~SEM
Google Ads
Marketing automation | markkinoinnin automaatio
Marketo > Marketing automation
!Braze | =Braze > Marketing automation
Financial modelling | financial modeling
Financial reporting
!IFRS | =IFRS > Financial reporting
US GAAP > Financial reporting
!GAAP | =GAAP > Financial reporting
MEDDPICC > MEDDIC
MEDDIC | MEDDICC | MEDD
Lean manufacturing | lean production
Kaizen > Lean manufacturing
Six Sigma
Lean Six Sigma > Six Sigma, Lean manufacturing
Manufacturing execution systems | =MES

# Embedded and hardware
Embedded systems | embedded software | embedded development | sulautetut järjestelmät | inbyggda system
Embedded C > Embedded systems, C
Embedded Linux > Embedded systems, Linux
Firmware | firmware development > Embedded systems
Microcontrollers | microcontroller | =MCU | =MCUs > Embedded systems
STM32 > Microcontrollers
ESP32 > Microcontrollers
ARM Cortex | Cortex-M | ARM Cortex-M > Microcontrollers
Arduino > Embedded systems
Raspberry Pi > Embedded systems
!UART | =UART > Embedded systems
I2C | I²C > Embedded systems
!SPI | ~SPI > Embedded systems
RTOS | real-time operating system | real-time operating systems > Embedded systems
FreeRTOS > RTOS
Zephyr | Zephyr RTOS > RTOS
Yocto | Yocto Project > Embedded Linux
Buildroot > Embedded Linux
Bootloaders | bootloader | ~U-Boot | =u-boot > Embedded systems
Linux kernel | kernel development > Linux
Device drivers | device driver | driver development
FPGA | FPGAs
ASIC design | =ASIC | =ASICs
System on chip | =SoC | =SoCs | SoC design
Vivado > FPGA
Electronics design | electronic design | circuit design | elektroniikkasuunnittelu | analog design | analogue design
PCB design | PCB layout
Altium Designer | Altium > PCB design
KiCad > PCB design
OrCAD > PCB design
IoT | internet of things | =IIoT
!CAN bus | CAN bus | CANbus | CANopen
MQTT > IoT
OPC UA
Modbus
PROFINET
EtherCAT
Industrial automation | factory automation | industrial control systems | teollisuusautomaatio
SCADA > Industrial automation
!PLC | ~PLC | =PLCs | PLC programming | PLC systems | PLC software | Siemens PLC | PLC-ohjelmointi | SPS-Programmierung > Industrial automation
TIA Portal | Siemens TIA Portal > PLC
CODESYS > PLC
AUTOSAR
Functional safety
ISO 26262 > Functional safety
IEC 61508 > Functional safety
IEC 62304
ISO 13485
!ROS | =ROS | ROS 1 > Robotics
ROS 2 | =ROS2 > ROS
Robotics
!SLAM | =SLAM > Robotics
Control engineering | control theory | säätötekniikka
Mechatronics
Signal processing | digital signal processing | ~DSP
RF engineering | RF design | RF systems | antenna design
Bluetooth
Bluetooth Low Energy | BLE > Bluetooth
LoRaWAN | =LoRa
Zigbee
!NFC | =NFC
!RFID | =RFID
Mobile networks | mobile network | cellular networks | radio access networks | radio access network
5G > Mobile networks
!LTE | =LTE | 4G/LTE > Mobile networks
3GPP > Mobile networks
O-RAN | Open RAN > Mobile networks
DPDK
!Qt | =Qt > C++
!QML | =QML > Qt
CMake > C++
Simulink > MATLAB
LabVIEW

# Science and engineering
CAD | computer-aided design
SolidWorks > CAD
AutoCAD > CAD
CATIA > CAD
Siemens NX > CAD
!Creo | =Creo | PTC Creo > CAD
Fusion 360 | Autodesk Fusion > CAD
Autodesk Inventor | ~Inventor > CAD
Finite element analysis | finite element method | =FEA | =FEM
Ansys > Finite element analysis
Abaqus > Finite element analysis
COMSOL | COMSOL Multiphysics > Finite element analysis
Computational fluid dynamics | =CFD
OpenFOAM > Computational fluid dynamics
Digital twins | digital twin
!BIM | =BIM | building information modelling | building information modeling
Revit | Autodesk Revit > BIM
Tekla Structures | ~Tekla > BIM
Solibri > BIM
Navisworks > BIM
GIS | geographic information systems | geospatial | geospatial data | geospatial analysis | spatial data | paikkatieto | paikkatiedon | paikkatietoa | paikkatiedosta | paikkatietojärjestelmät
PostGIS > GIS, PostgreSQL
QGIS > GIS
ArcGIS | Esri ArcGIS > GIS
GDAL > GIS
Mapbox > GIS
!Leaflet | ~Leaflet | Leaflet.js > JavaScript
OpenLayers > GIS, JavaScript
Remote sensing | satellite imagery | earth observation | kaukokartoitus
Bioinformatics | bioinformatiikka
Computational biology
Nextflow > Bioinformatics
Snakemake > Bioinformatics
Scientific computing | numerical methods | numerical computing
Computer graphics | graphics programming | rendering engine | rendering engines | 3D graphics
Vulkan > Computer graphics
OpenGL > Computer graphics
DirectX | Direct3D > Computer graphics
Shader programming | shaders | HLSL | GLSL > Computer graphics
Video processing | video encoding | video codecs | video compression
FFmpeg > Video processing
GStreamer > Video processing
Audio processing | audio programming
Quantum computing
Qiskit > Quantum computing, Python
Cirq > Quantum computing, Python
"""
