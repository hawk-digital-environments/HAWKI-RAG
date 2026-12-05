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

The deployment requires a service issuer, model and store configuration,
signed callback credentials, and shared artifact permissions. Source
readiness checks for a usable public signing key from the configured JWKS URL.
The standalone release entry requires an explicit signing key ID. Preserve the Compose project name and existing volumes on upgrades.

## Deployment entries and rollback

The source entries inherit runtime services from
`docker/compose/runtime.yml`. The source entry keeps the original worker
service keys and builds the locked targets. The separate release bundle
in `_docker_production/` pulls published images. The disposable credential
provisioner requires a Unix Docker endpoint on the selected host. Managed
authentication requires the operator's issuer, JWKS endpoint, client registry,
restricted database login and worker signing credential.

The root `docker-compose.yml` selects standard source builds.
`docker-compose-gpu-override.yml` supplies the source NVIDIA settings. Make adds
`docker/compose/local.yml` for disposable identity, credentials and existing
local queue names. Use `docker/compose/maintenance.yml` only for an explicit
database operation. The optional `docker/compose/external-crawler.yml`
disables the scraper worker when URL admission is disabled and its queue has
drained. An authenticated external crawler handling RAWKI URL jobs still
requires the scraper worker. When upgrading an existing Make configuration,
remove the explicit disposable overlay from `COMPOSE_FILE_LIST`. Update any
explicit maintenance or scraper opt-out paths to the entries above.

In the release bundle, `docker-compose.yml` selects published images.
`docker-compose.with-ollama.yml` adds the model server and its client settings.
`docker-compose.scraper.yml` adds the private crawler network and persistent
profiles, tasks and output. Select either add-on by appending its filename to
`COMPOSE_FILE` after the release entry.

| Installation | Startup |
| --- | --- |
| Disposable, bundled models | `make up` |
| Disposable, external models | `make up WITH_OLLAMA=0` |
| Existing managed source installation | `make up WITH_OLLAMA=0` |
| CPU source with external models | `make up WITH_OLLAMA=0 USE_OLLAMA_GPU=0` |
| NVIDIA source with external models | `make up WITH_OLLAMA=0 USE_OLLAMA_GPU=1` |
| Managed release from its existing project directory | `./deploy.sh` |
| Managed release with bundled Ollama | `COMPOSE_FILE=docker-compose.yml:docker-compose.with-ollama.yml ./deploy.sh` |
| NVIDIA release with bundled Ollama | `COMPOSE_FILE=docker-compose.yml:docker-compose.with-ollama.yml:docker-compose.with-ollama-and-gpu.yml ./deploy.sh` |

With the default `USE_OLLAMA_GPU=auto`, Make adds the GPU override when
`nvidia-smi` is available on Linux. Use `USE_OLLAMA_GPU=0` to force CPU or
`USE_OLLAMA_GPU=1` to select NVIDIA. Use `WITH_OLLAMA=0` independently to
skip the bundled model server. For direct Compose commands, put the GPU file
after the root file. For example, render a managed NVIDIA configuration with
external model endpoints from the repository root. Add `--profile ollama`
for bundled Ollama with direct Compose commands.

```sh
docker compose --env-file .env -f docker-compose.yml \
  -f docker-compose-gpu-override.yml config --quiet
```

Use the Make launcher for storage verification and disposable credential
provisioning. The CUDA image tags for the indexer and standalone reranker use
`gpu-local`. FastAPI uses the SDK-only image unless a local reranker extra is
selected. Set `RAG_BACKEND_RERANKER_EXTRA=local-reranker-gpu` with the GPU
override to build FastAPI with CUDA and grant it device access. The existing
`local-reranker-cpu` extra can run alongside GPU workers. Set
`COMPOSE_PROFILES=local-reranker` to enable the standalone reranker.
`BUILD_STACK=0` requires the matching images to be present in the local
cache. The standalone release uses its GPU add-on and a compatible
published backend image. Starting a bundled model
server or HTTP reranker leaves the configured query routes in effect.

### Source storage and startup

Run the stack from the repository root. The source Compose project is named
`rawki`. Use the same project and credentials on restarts.

If a separate image build makes a running application container display a
SHA-256 image ID, run `make up BUILD_STACK=0`. The launcher refreshes the
affected application containers from their named local images.

```sh
make up
make health
make logs
make down
```

Use `make up WITH_OLLAMA=0` with external models. Docker Compose creates the
standard volumes when initializing a disposable installation and reuses them
on restarts. PostgreSQL uses `rawki_hawki_postgres_data`. Shared artifacts use
`rawki_shared_storage`, and the optional HTTP reranker uses
`hawki_rag_hf_models`. Stopping the stack with `make down` keeps the volumes.

The local startup command reuses saved credentials and runs the same
idempotent Alembic bootstrap each time. It initializes an empty database
paired with empty shared storage. On an existing installation, it checks
the restricted login and schema before starting the workers. Apply
upgrades using the explicit migration command and the migration role.

If an existing installation reports missing data volumes, inspect the
active Docker context and the Compose project labels. An older stack may
use different physical volume names for the same services. Restore the
matching database and shared storage from backup if a store is missing.
Historical archive evidence must stay paired with the database records
that it describes.

## Production Compose addon {#production-crawler}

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

Use the root `.env` for operator settings, or pass `ENV_FILE=/path/to/settings.env`.
Without a root `.env`, the Makefile uses `.env.example`. Disposable PostgreSQL and
Neo4j passwords default to `change_me` for disposable development. To customize
an installation, start with a copy of the template and set the desired
values before initialization. Preserve the existing database name and
credentials when reusing an initialized volume.

If any issuer, JWKS endpoint or client registry is configured, even as an empty assignment, `make up` selects managed
authentication and requires the complete configuration. Existing managed
installations keep their credentials and queue settings. The disposable overlay
is selected only when those identity settings are absent.

For disposable installations, `make up` provisions a local HTTPS issuer, service client secrets, a random
worker callback secret, and the restricted PostgreSQL runtime credential.
The credential material lives in the owner-only `~/.local/share/rawki/`
directory on the Docker host. Startup creates it for a first installation
and reuses it on subsequent starts and container recreations. Compose mounts
only the issuer files it uses and supplies the backend with the CA bundle.
A callback secret set in the project environment takes precedence over the
generated default. Back up the credential directory with the matching database
and shared-volume backups, and keep recovery archives outside the checkout.
Restore the matching credentials if they are missing from an existing installation.

Compose passes model routes and embedding defaults directly from the project
environment. The local backend uses the configured Ollama models when its
query registry or Ollama embedding default is omitted. Startup leaves `.env`
untouched.

PostgreSQL and Temporal use the configured local database administrator.
The local bootstrap uses that account to run Alembic and grant
`hawki_backend_app` access to the application schema. FastAPI uses only the
restricted login. Fresh setups store its password in the generated
`backend.env` DSN. Provisioning can also recover the password from the old
`runtime-db-password` file. An explicit local runtime DSN overrides generation
and must specify the restricted role on the configured local database.

### Existing databases

Startup checks the runtime role and schema. Only verified first-time
disposable startup initializes an empty database. For an existing schema or a database containing historical
public objects, restore the current runtime credentials if they were lost.
Use the explicit bootstrap below when applying a local schema upgrade or
repairing runtime grants. The bootstrap preserves existing passwords.
Use the same Compose files and project environment as your local stack.

```sh
docker compose -f docker-compose.yml -f docker/compose/local.yml \
  -f docker/compose/maintenance.yml run --rm --no-deps -T --entrypoint python \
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
lives in `~/.local/share/rawki/worker-callback.env`. Keep it on restart. When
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
`local-reranker` profile. Docker Compose creates the `hawki_rag_hf_models` cache volume on demand.

```sh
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

From the local Docker host, the graph smoke tool connects to
`http://127.0.0.1:18080/v1`. Its client requests a management JWT over the
loopback-only issuer port `18443`, verifying the issuer certificate against its
provisioned CA and loopback address. The local issuer sets the JWT expiration to
`9999-12-31T23:59:59Z` (`253402300799`). Each process obtains the token when
first needed and reuses it in memory. Container recreation reuses the
provisioned client credentials and signing key. The test creates a disposable
dataset and uses the configured model and reranking providers.

```sh
make up
make health
python_backend/.venv/bin/python scripts/testing/smoke_local_graph.py
```

For managed deployments, supply a reachable private `RAWKI_API_BASE_URL`
ending in `/v1` and a service JWT via `RAWKI_API_TOKEN_FILE`. The managed token
lifetime limit still applies. Use a service with query, ingestion, and dataset
management scopes for smoke tests and benchmarks.

## Production

Use `_docker_production/docker-compose.yml` and the relevant addons. The stack
keeps FastAPI on the private Docker network and leaves its host port unpublished.
If upgrading from the former backend-only overlay, transfer the required backend
settings to the configured environment before startup.

Use images from the same release. Provision the database roles and
credentials and apply the migration through the approved schema rollout
procedure before startup.

The release GPU add-on grants FastAPI access to an NVIDIA device. To run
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

`make up` starts Ollama by default. `make up WITH_OLLAMA=0` omits
the service and model pulls. For direct Compose commands, enable the `ollama` profile only when using the
bundled server. For remote Ollama, set `OLLAMA_API_URL` to its `/api`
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

`make health` reports the latest Compose health status. Container health and
`python -m hawki_backend.readiness --live` check dependencies and reranker
configuration without calling external reranking inference. The authenticated
`/v1/readiness` endpoint also runs a synthetic reranking request when an external
reranker is configured. For read-only cross-service checks, run the deployment
script from the repository root.

```sh
python_backend/.venv/bin/python scripts/deployment/check_readiness.py --live
```

Existing signed historical deletion starts and receipts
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
