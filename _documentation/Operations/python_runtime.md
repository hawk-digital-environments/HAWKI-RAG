# Python RAG deployment

HAWKI-RAG serves the authenticated `/v1/*` API on the private Docker network.
Clients can read liveness at `/v1/health` and the schema at `/v1/openapi.json`
without a service JWT. Protected routes verify the token and check the relevant
scope and any dataset grant required by the route. Workers authenticate
internal callbacks with HMAC signatures.

## Configuration and schema

Repository builds and registry releases share the [operator template](../../_docker_production/.env.example). The backend requires Alembic revision `0009` and a
separate runtime login with only the grants verified by readiness. Keep the
migration DSN outside the application environment. For local provisioning,
`make migrate` uses the migration DSN supplied by the operator.

Keep deployment values in the untracked project `.env` and addon fragments.
The tracked files under `docker/env/` and `_docker_production/env/` apply service
defaults, private routes, and safeguards. Both deployments use these files to pass
each service only its required settings. Compose resolves substitutions in the
service files against its project environment. Load addon fragments after the
production `.env` when using `docker compose` directly.

When upgrading, rename `HAWKI_BACKEND_*` to `RAG_BACKEND_*`, `HAWKI_RAG_*` to
`RAG_*`, and other `HAWKI_*` settings to `RAG_*` in your project files,
deployment variables, and service overrides. Preserve the values, including
the JWT audience. Regenerate the local development backend settings with
`scripts/setup/provision_local_api.py` and use images from the matching release.

The deployment requires a service issuer and its public JWKS key ID, model and
store configuration, signed callback credentials, and the shared artifact
permissions. Preserve the Compose project name and existing volumes on upgrades.

## External crawler

### Production Compose addon {#production-crawler}

Production can run the published HAWKI-RAG scraper image with the optional
`docker-compose.scraper.yml` addon. The Temporal scraper worker reaches it at
`http://scraper` on a private Docker network. To use a separately deployed
crawler, configure its endpoint on the worker. Use the
[scraper worker setup](crawler_v2_local_upgrade.md) for deployment, shared
storage, and URL ingestion readiness.

## Local development

From the repository root, start the local stack with uv and a local Docker
context.

```sh
make up
make health
```

Without a root `.env`, the Makefile uses `.env.example`. Its PostgreSQL and
Neo4j passwords default to `change_me` for disposable development. To customize
an installation, start with a copy of the template and set the desired
values before initialization. Preserve the existing database name and
credentials when reusing an initialized volume.

`make up` provisions a local HTTPS issuer, service client secrets, a random
worker callback secret, and the restricted PostgreSQL runtime credential.
The credential material lives in the ignored `.secrets/local-api/` directory.
Keep that directory with the database. The next startup reuses its
credentials. A callback secret set in the project environment takes
precedence over the generated default.

PostgreSQL and Temporal use the configured local database administrator.
The local bootstrap uses that account to run Alembic and grant
`hawki_backend_app` access to the application schema. FastAPI uses only the
restricted login. Fresh setups store its password in the generated
`backend.env` DSN. Provisioning can also recover the password from the old
`runtime-db-password` file. An explicit local runtime DSN overrides generation
and must specify the restricted role on the configured local database.

### Existing databases

Startup checks the runtime role and schema. It automatically initializes an
empty database. For an existing schema or a database containing historical
public objects, restore the current runtime credentials if they were lost.
Use the explicit bootstrap below when applying a local schema upgrade or
repairing runtime grants. The bootstrap preserves existing passwords.
Use the same Compose files and project environment as your local stack.

```sh
docker compose -f docker-compose.yml -f docker-compose.local.yml \
  -f docker-compose.maintenance.yml run --rm --no-deps -T --entrypoint python \
  -e RAWKI_LOCAL_DATABASE_BOOTSTRAP=true \
  -v "$PWD:/workspace:ro" \
  rag_backend /workspace/scripts/setup/bootstrap_local_database.py
```

On first initialization, Alembic looks for a mounted, empty `/shared` and an
untouched application database with no user schemas or public relations. It
pairs them with a random identifier in a schema comment owned by the migration
role and in `/shared/.rawki-installation`. This is installation metadata.
Developers can ingest documents immediately. Back up the shared volume and
database together.

Both Compose deployments look for preserved evidence in
`/shared/.historical-orphans`. Set `RAG_BACKEND_HISTORICAL_ARCHIVE_ROOT` only
to select a different evidence location. A missing default archive is accepted
only with matching installation identifiers and no public historical relations.
Empty, malformed or missing configured evidence on a migrated installation
blocks admission. For a standalone backend, explicitly pass the archive path
used by its deployment. Existing installations without a marker stay on the archive
path, including installations that previously used an empty override. Restore
their verified evidence before ingesting. For a fresh production installation,
mount its empty shared volume at `/shared` during the initial Alembic upgrade.

The [environment inventory](../Reference/environment_inventory.md) lists runtime
consumers, defaults, deployment scope and settings found only in old templates.

To run the local deployment configuration tests:

```sh
python_backend/.venv/bin/python -m pytest python_backend/tests/test_deployment_configuration.py
```

### Troubleshoot database startup

If startup reports `Backend schema readiness failed before cleanup startup`,
check whether the intended database has an Alembic table.

```sh
docker exec -i hawki_rag_postgres sh -c \
  'psql -X -v ON_ERROR_STOP=1 -At -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
SELECT current_database(),
       COALESCE(to_regclass('hawki_backend.alembic_version')::text, 'missing');
SQL
```

`hawki_rag|missing` means PostgreSQL is reachable and the RAWKI schema needs
initialization. Run step 4, then step 5. If PostgreSQL reports that the database
itself is missing, check which database the existing volume contains. Changing
`POSTGRES_DB` in `.env` does not rename an initialized database.

### Troubleshoot callback readiness

If readiness reports `"callback_secret": "FAIL"`, run `make up BUILD_STACK=0`
to provision the default and recreate affected services. The generated default
lives in `.secrets/local-api/worker-callback.env`. Keep it on restart. When
setting an explicit value, recreate the backend and workers together so they
use the same signing key.

### Reranking in local development

The local template defaults to `RAG_BACKEND_QUERY_RERANKER=none` and skips the
standalone `rag_reranker` container and its Hugging Face cache. For SDK reranking, set `RAG_BACKEND_QUERY_RERANKER=external` and
`RERANKER_PROVIDER=litellm`, then configure the provider model and credentials.
See the [reranking settings](5_environment_db_queue.md#reranking).

To use the standalone Cohere-compatible endpoint at
`http://rag_reranker/v1/rerank`, set `RAG_BACKEND_QUERY_RERANKER=external` and
`RERANKER_PROVIDER=cohere`, then enable the
`local-reranker` profile. The container uses an external model cache. Create it
once in the Docker context used for local development.

```sh
docker volume create rawki_local_reranker_cache
make up COMPOSE_PROFILES=local-reranker
```

Use the same profile when taking down a stack started with the reranker.

```sh
make down COMPOSE_PROFILES=local-reranker
```

### Client access

The local stack serves REST and
[MCP](../Reference/direct_text_ingestion.md#submit-through-local-mcp) on the
private Docker network. Clients on that network use `http://rag_backend/v1` for
REST and `http://rag_backend/mcp` for MCP.

The graph smoke tool and ingestion benchmarks accept an explicit
`RAWKI_API_BASE_URL` ending in `/v1` and a short-lived service JWT via
`RAWKI_API_TOKEN_FILE`. Run them from a trusted client that can reach the
backend. Use a service with the required query, ingestion and management scopes.
These tools create disposable datasets.

## Production

Use `_docker_production/docker-compose.yml` and the relevant addons. The stack
keeps FastAPI on the private Docker network and leaves its host port unpublished.
If upgrading from the former backend-only overlay, transfer the required backend
settings to the configured environment before startup.

Use images from the same release. Provision the database roles and
credentials and apply the migration through the approved schema rollout
procedure before startup.

The Ollama and GPU addon grants FastAPI access to an NVIDIA device. To run
`RERANKER_PROVIDER=local` on that device, set `RAG_BACKEND_IMAGE` to the
published backend image built with `RAG_BACKEND_RERANKER_EXTRA=local-reranker-gpu`.
The addon uses the image selected by the operator.

## External model endpoints

RAWKI connects to an independently managed LiteLLM proxy. Set `LITELLM_API_URL`
to its OpenAI-compatible API base, usually ending in `/v1`, and set
`LITELLM_API_KEY` to the issued bearer key. The address must be reachable from
each client container. Use the proxy's exact aliases in
`RAG_BACKEND_QUERY_MODELS` and `RAG_BACKEND_DATASET_EMBEDDING_MODEL` when
configuring the `litellm` provider. Existing datasets keep their embedding model.

Live readiness checks the Ollama `/tags` and LiteLLM `/models` inventories for
the configured providers. It verifies chat and vision models and active dataset
embedding models. The inventory check makes no inference requests.

To start the local stack with external model endpoints, set the provider,
aliases, and credentials in the project environment. After changing model
settings, run the ordinary startup command to refresh the generated local configuration.

```sh
make up WITH_OLLAMA=0
make health WITH_OLLAMA=0
```

`make up` keeps local Ollama enabled by default. With `WITH_OLLAMA=0`, it applies
`docker-compose.external-models.yml` after the other overlays and omits local
Ollama startup and model pulls. The external model overlay can also be used
directly with Compose. For remote Ollama, set `OLLAMA_API_URL` to its `/api`
endpoint. SDK reranking uses its own
[reranking settings](5_environment_db_queue.md#reranking).

To serve Ollama and LiteLLM datasets in the same deployment, register chat and
vision aliases for both providers in `RAG_BACKEND_QUERY_MODELS`. Each query
selects the generation models registered for its dataset's embedding provider.
Set `RAG_BACKEND_DATASET_EMBEDDING_PROVIDER` and
`RAG_BACKEND_DATASET_EMBEDDING_MODEL` for new datasets. Reindex before switching
the embedding model or serving stack for existing vectors, even when the new
model has the same vector dimension.

## Historical evidence and reservations

Preserve the 27 original `public.*` tables as historical evidence. Fresh Python
deployments use the `hawki_backend` schema. The former migrations remain
available in Git at `5391cb23:database/migrations/`.

Preserve the shared volume, `/shared/.historical-orphans`,
`/shared/.crawler-runtime/legacy-archive`, reserved original job/source identities,
and every referenced file. Back them up together with historical SQL evidence.
Do not delete, relocate, adopt, seal or manufacture completion for these records.

The `gebuhren` archive records custody **UNKNOWN**, deletion **UNVERIFIED**, six
unchanged preserved files and hashes of the original 16 SQL records. It is
isolated from new admission/dispatch and is not active runtime ownership. Missing
or corrupted configured archive evidence makes new admission fail closed.
Historical crawler imports retain their own unsealed state and identity/root
reservations.

## Readiness and reconciliation

Run `python -m hawki_backend.readiness --live` in the backend. Use
`python_backend/scripts/check_readiness.py --live` for read-only cross-service
configuration checks. Existing signed historical deletion starts and receipts
always refuse dispatch or acknowledgement. Managed, text and URL cleanup still
verify durable ownership, writer quiescence and exact sink scope.

Previously recorded graph-clear operations can be reconciled on the private
backend connection using its authenticated receipt endpoint and verified sink
evidence. Graph clearing uses the Python-owned operation. Both Compose models
disable background dataset cleanup pending verification of the historical
ownership handoff.

Qdrant collections are created lazily on first indexing. Live readiness still
probes every configured Qdrant client, but an active dataset with valid canonical
collection metadata and no tenant-matched managed-document, direct-text, URL
request, or URL source history may lack its collection. Any ingestion history,
including pending, failed, cancelled, or deleted records, requires the canonical
collection to exist. Unavailable database evidence or invalid metadata fails
readiness; this exception does not recreate or repair missing collections.

New managed file uploads carry `managed_upload_protocol=2` and start directly
with conversion, followed by indexing and ready projection. The converter
prepares the local raw artifact through the shared root-confined upload stager;
no scraper activity or external crawler is invoked. The pipeline API projects
scraping as skipped and has no scraper events for these uploads. URL ingestion
keeps its crawler stage. Inline text is staged as Markdown and runs through the
same conversion and indexing workflow as file uploads. Upload histories
without the version field retain their recorded scraper staging sequence for
Temporal replay. Deploy converter/workflow workers before enabling new backend
uploads; existing history and upload metadata are not rewritten.
