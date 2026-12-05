# AGENTS.md — RAWKI Engineering Guidelines

RAWKI (HAWKI-RAG) is a lightweight, headless Python RAG engine for ingestion,
indexing, metadata filtering, authorized retrieval, and reranking. Favor
correctness, security, simplicity, maintainability, and operational reliability.
These instructions guide work within the scope of the assigned task. Architectural
direction alone does not authorize a migration.

Native functionality before custom implementation. Do not implement custom health monitoring, dependency management, startup orchestration, configuration validation, database administration, or recovery mechanisms when the existing infrastructure already provides the required guarantees. Every additional script, configuration option, and abstraction must have a demonstrated purpose.

## Architecture and ownership

- FastAPI in `python_backend/` owns the private-network REST and MCP interfaces,
  authorization, dataset scope, and operational records. PostgreSQL holds
  authoritative application state. Resolve physical storage from dataset records.
- Temporal coordinates durable work. Keep workflows deterministic and side
  effects in activities. Workers write through typed adapters to Qdrant for
  vector retrieval and, where supported, Neo4j for graph retrieval.
- Use text and typed metadata as the canonical ingestion input for new integrations.
  Aim to keep acquisition and extraction external. Today the document API accepts
  files and inline text, and URL workflows use a scraper worker with an external
  crawler. Preserve these paths and their conversion, recovery, and deletion
  behavior until an explicitly authorized migration retires them.
- Prefer independently managed model infrastructure. The LiteLLM SDK must work
  without a repository-managed proxy. Preserve external gateways, direct providers,
  Ollama, supported local rerankers, and intentional provider routing and fallback.
- Retain the embedded Python/NGINX runtime. Keep Laravel, PHP, the legacy bridge,
  standalone frontend, UI gateway, Temporal UI, and standalone API ingress retired.
- Keep service policy in its owning service, shared contracts in packages, and I/O
  in adapters. Packages must never import services, and services must not import
  one another. Follow the [architecture rules](_documentation/Developer/architecture_rules.md)
  and [package conventions](python_rag/packages/README.md).

## Engineering and refactoring

Use explicit, readable Python and existing contracts, functions, and interfaces.
Prefer composition and direct calls. Delete unnecessary complexity in small,
reviewable changes. Keep unrelated refactoring separate. Add a wrapper,
abstraction, service, worker, dependency, or container only for a demonstrated
requirement. Measure performance before adding optimization infrastructure.

Before refactoring, trace normal entry points, consumers, dependencies, and
supported historical inputs. Identify behavior and regression assertions to
preserve. Locate duplication or obsolete paths, choose the smallest change,
and verify it through callers. Classify proposed architectural changes:

| Decision | Evidence |
| --- | --- |
| KEEP | The current implementation serves a justified responsibility. |
| SIMPLIFY | The behavior is required and a simpler implementation preserves it. |
| MERGE | Multiple implementations own the same responsibility. |
| REMOVE | No legitimate consumer remains, including recovery and historical paths. |
| DEFER | Evidence is insufficient or a dependency remains unresolved. |

Retire obsolete behavior incrementally. Complexity needed for security, data
integrity, or durable execution is a reason to retain it.

## Security and integrity

- Validate service JWT signatures with trusted JWKS and enforce issuer, audience,
  lifetime, registered client, scopes, tenant isolation, and required dataset grants.
  Authorize before retrieval or external inference. Apply dataset and metadata
  restrictions before candidates reach the reranker.
- Allow only bounded, trusted same-origin provider redirects. Reject unauthorized
  origin changes and HTTPS downgrades. Keep credentials, private document content,
  payloads, and sensitive provider responses out of logs and exceptions.
- Preserve signed internal worker callbacks, idempotency, ownership, generation
  checks, writer fences, and deletion safeguards across retries and recovery.
- Preserve Alembic history, historical records, reserved artifacts, and authenticated
  refusal of historical deletion requests. Never delete persistent data during
  refactoring or weaken security to pass tests or deployment checks.
  Follow the [runtime preservation rules](_documentation/Operations/python_runtime.md#historical-evidence-and-reservations).

## Configuration, dependencies, and deployment

- At the repository root, keep exactly two deployment Compose files. Use
  `docker-compose.yml` for standard deployments and
  `docker-compose-gpu-override.yml` for NVIDIA settings.
  Keep ordinary service definitions in the shared runtime. Select the GPU
  override independently of bundled Ollama.

- Give each setting an active consumer, documented purpose, and consistent
  default. Trace consumers before removing a setting. Preserve separate
  credentials for distinct permission boundaries. Keep deployment endpoints,
  credentials, and model IDs configurable. Editing real environment files or
  secrets requires explicit authorization.
- Use the existing uv projects and reproducible lockfiles. Limit dependency
  changes to the task. Preserve local and external-provider configurations,
  separate CPU and CUDA selections, and the isolated reranker environment.
  Keep optional CrossEncoder dependencies out of SDK-only images where possible
  and evaluation dependencies separate from serving dependencies.
- Keep production under `_docker_production/` pull-only unless explicitly directed
  otherwise. Preserve volume identities and data. Apply guarded, explicit Alembic
  migrations with the migration role and retain restricted runtime grants. Keep
  optional services optional. Production deployments and resource changes require
  explicit authorization.
- Check liveness, operational readiness, and end-to-end acceptance separately.
  Keep routine healthchecks free of unnecessary external inference. Compose
  validation checks configuration only. Claim deployment success or production
  readiness only with corresponding runtime evidence.

## Testing and documentation

- Establish the relevant baseline before editing. Add regression coverage for
  fixed defects. Exercise affected unit, contract, integration, and security
  suites and supported deployment configurations. Retain meaningful assertions
  and independent frozen fixtures. Never mask failures with weaker assertions
  or unjustified skips.
- Use deterministic fixtures and mocked providers for ordinary tests. Use
  disposable infrastructure and an isolated PostgreSQL DSN for integration.
  Paid provider requests require explicit authorization.
- From the root use `make test-backend`, `make test-rag`, and, for reranking
  evaluation, `make test-rerank-benchmarks`. In each affected uv project run
  `uv lock --check` and the [documented Ruff lint and format checks](_documentation/Developer/testing.md).
  Run the [workspace CI boundary and line-limit checks](.github/workflows/python-rag.yml)
  for workspace code changes.
- Report actual results, verified baseline failures, new failures, and validation
  limits separately. Distinguish deterministic suite results from live acceptance.
- Follow the handbook’s Python Wiki-inspired style with concise definitions,
  practical examples, and links to the owning guide. Keep member READMEs, API
  contracts, environment templates, and deployment guides consistent with runtime
  behavior. Label historical or deprecated behavior and proposed changes clearly.

## Git workflow and completion

Inspect Git status before editing. Work on the assigned branch. The Python
integration branch is `development-python`. Use focused feature, fix, or refactor
branches when requested. Preserve staged, unstaged, and untracked work from other
contributors and prior tasks. Keep pull requests independently reviewable.

Branch creation or switching, staging, committing, pushing, merging, rebasing,
resetting, and rewriting history require explicit authorization.

Finish each implementation task by reporting what changed and why, affected
files and components, architectural decisions, validation commands and actual
results, known failures, limitations or blockers, final Git status, and a
recommended commit message where appropriate.
