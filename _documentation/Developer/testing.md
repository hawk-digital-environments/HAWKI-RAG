# Python testing

The service tests run with Python and uv. The documentation site builds
separately with Node.js. See the [runtime guide](../Operations/python_runtime.md).

## Backend

Run `make test-backend` from the repository root. It installs the locked
`test` group automatically. Run Ruff from the backend directory:

```sh
cd python_backend
uv run --frozen --only-group lint ruff check .
uv run --frozen --only-group lint ruff format --check .
```

Set the integration-test flags and use a disposable PostgreSQL database with
an isolated test DSN. Keep historical databases out of the integration suite.
Alembic owns `hawki_backend`. Tests and schema checks must not mutate
historical public tables. The original PHP
oracles have been captured as inert fixtures, with provenance under
`python_backend/tests/fixtures/README.md`. Service JWT tests generate ephemeral
keys in memory and preserve issuer/audience/client/scope/lifetime/signature checks.

The recorded local macOS run failed the setgid assertion in 48 historical
text artifact cases, which expect directory mode `0o2775`. Report those
baseline failures separately from new failures. Linux CI checks the same
setgid assertion.

## Python workspace

Run `make test-rag` or `make test-rerank-benchmarks` from the repository root.
Each target installs the locked dependencies its suite needs. Run Ruff from
the workspace directory:

```sh
cd python_rag
uv run --frozen --only-group lint ruff check packages services tests benchmarks
uv run --frozen --only-group lint ruff format --check packages services tests benchmarks
```

The reranker has an isolated environment because its Transformers resolution
differs from the indexer. Optional integration/model tests require their live
stores and providers and are skipped unless explicitly enabled. Workspace CI
allows up to 700 lines per Python source or test file.

Compatibility tests use historical wire labels, fixtures, and mocked service
inventories. Live acceptance checks the signed Python callback interface.

## Private API and crawler

The backend suite checks that Compose keeps the API and data stores private.

URL ingestion tests verify the crawler contract, the scraper worker boundary,
and receipt checks that gate cleanup. See the [external crawler guide](../Operations/crawler_v2_local_upgrade.md).
