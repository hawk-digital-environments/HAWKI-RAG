---
sidebar_position: 1
slug: /
title: HAWKI RAG Documentation Portal
---

# HAWKI RAG Documentation Portal

<div className="hero">

Start with the prerequisites and installation, then explore how the Python API
and workers ingest documents and answer queries.

[Start with Requirements](./Getting%20Started/1_requirements.md)

</div>

![HAWKI RAG screenshot](./assets/HAWKI_RAG_Screen.png)

## Overview

HAWKI RAG lets applications search websites, uploaded files, and submitted text
within a dataset. FastAPI checks the caller’s service JWT and dataset grants.
Temporal coordinates the Python workers that convert documents, index chunks
in Qdrant, and optionally write graph facts to Neo4j. Applications can retrieve
ranked passages or request an answer grounded in those passages.

## Read in Order

<div className="grid-cards">

- <span className="grid-icon">✔️</span> **1. Requirements**
  Check the prerequisites for running the stack.
  [Open chapter](./Getting%20Started/1_requirements.md)

- <span className="grid-icon">🚀</span> **2. Installation**
  Configure credentials, provision the database, and verify readiness.
  [Open chapter](./Getting%20Started/4_installation_zero_to_up.md)

- <span className="grid-icon">🛠️</span> **3. Development Setup**
  Start the local stack and run the Python test suites.
  [Open chapter](./Getting%20Started/2_setup.md)

- <span className="grid-icon">🏠️</span> **4. Architecture**
  Follow an ingestion request or query through the system.
  [Open chapter](./Getting%20Started/3_introduction_architecture.md)

- <span className="grid-icon">💾</span> **5. Environment & Configuration**
  Configure authentication, models, workers, and storage.
  [Open chapter](./Operations/5_environment_db_queue.md)

- <span className="grid-icon">👨‍🍳</span> **6. Ingestion**
  Follow a file, text, or URL from submission to indexed chunks.
  [Open chapter](./Operations/6_ingestion_embeddings.md)

- <span className="grid-icon">📚️</span> **7. Query over MCP**
  Call the query_search tool with a service JWT and a dataset grant.
  [Open chapter](./Reference/rest_apis.md#query-over-mcp)

- <span className="grid-icon">🗺️</span> **8. Repository Map**
  Locate the backend, workers, and tests.
  [Open chapter](./Reference/8_repo_map.md)

- <span className="grid-icon">⚙️</span> **9. Model Endpoints**
  Connect the stack to an external model provider.
  [Open chapter](./Operations/python_runtime.md#external-model-endpoints)

</div>

## Explore by Topic

| I want to… | Read |
| --- | --- |
| Understand how a query finds evidence | [Query & Retrieval](./Core%20Concepts/query_retrieval.md) |
| Check who can access a dataset | [Authorization & Dataset Scope](./Core%20Concepts/authorization_dataset_scope.md) |
| Locate vectors, graph facts, and application state | [Storage](./Core%20Concepts/storage.md) |
| Deploy the Python API and workers | [Python RAG Deployment](./Operations/python_runtime.md) |
| Enable URL ingestion | [External Crawler Setup](./Operations/crawler_v2_local_upgrade.md) |
| Inspect workflows, queues, and callbacks | [Temporal Operations](./Operations/temporal_operations.md) |
| Diagnose a failed or incomplete run | [Monitoring](./Operations/monitoring.md), [Troubleshooting](./Operations/troubleshooting.md), and [Recovery](./Operations/ingestion_recovery.md) |
| Integrate an application | [REST APIs](./Reference/rest_apis.md) and [Direct Text Ingestion](./Reference/direct_text_ingestion.md) |
| Contribute a change | [Python Testing](./Developer/testing.md) and [Architecture Rules](./Developer/architecture_rules.md) |

## Quick Start

Follow [Installation](./Getting%20Started/4_installation_zero_to_up.md) to prepare
the environment, database, and credentials. From the repository root, start the
development stack and check its health.

```sh
make up
make health
```

## Documentation Ownership

**Getting Started** covers installation and daily development. **Core Concepts**
explains retrieval, storage, and dataset access. **Operations** covers deployment,
monitoring, and recovery. **Reference** documents the API and repository layout.
**Developer** covers testing and architecture rules.
