# Environment & Configuration

The [shared operator template](../../_docker_production/.env.example) is available as `.env.example` at the repository root and in the standalone production bundle. The [inventory](../Reference/environment_inventory.md) lists advanced settings, defaults and owners. The backend's own example illustrates standalone FastAPI injection.

### Start a workstation or server

- Run `make up` for disposable local services, or `make up WITH_OLLAMA=0` for an external model endpoint. A fresh workstation can leave every template line commented. The launcher reuses its generated identity, restricted database login and callback credential. Local PostgreSQL and Neo4j default to `change_me`.
- For a server, set the release and backend image, admin database password, restricted runtime DSN, Neo4j password, callback secret, converter token, issuer, JWKS endpoint, client registry, readiness key ID and query model registry. Supply reachable endpoints, model IDs and provider credentials for the selected integrations. Keep installed database names, roles, volumes, queue identities and tenant grants. Run the existing guarded migration with the migration role before deployment.
- To use an external gateway, set `LITELLM_API_URL`, its bearer key when required, the embedding provider/model for new datasets and the query/vision registry. Optional reranking can use its own SDK provider, remote gateway or local model. [Reranking](../../python_rag/packages/reranking/README.md)
- Enable URL ingestion with `RAG_BACKEND_URL_INGESTION_ENABLED` and set `EXTERNAL_SCRAPER_URL` plus its optional token on the worker. The saved-task catalog can use a separate `CUSTOM_CRAWLER_TASK_UI_URL`. For conversion, set `EXTERNAL_CONVERTER_URL` and the credential accepted by that endpoint. [Crawler operations](external_crawler_import.md)

### Precedence and compatibility

Compose interpolates the selected project file and shell overrides into each service's named inputs. An exported value takes precedence in interpolation. Later service files apply local identity material, queue names and deployment-specific defaults. The optional scraper worker file applies to that worker alone. Production addon fragments load after the base project file. Keep service-only authentication, schema checks and database-backed grants enforced. The one-off local maintenance overlay supplies the privileged database connection for bootstrap and archival.

| Canonical input | Retained compatibility |
| --- | --- |
| `EXTERNAL_SCRAPER_URL`, `EXTERNAL_SCRAPER_TOKEN` | The worker falls back to `CUSTOM_CRAWLER_URL` and `CUSTOM_CRAWLER_API_KEY`. The CLI accepts the older URL and uses only its explicitly configured canonical bearer token. |
| `EXTERNAL_CONVERTER_URL` | The converter worker and deployment adapters accept `FILE_CONVERTER_BASE_URL` when the canonical URL is absent. |
| `NEO4J_URI` | The graph adapter accepts `NEO4J_BOLT_URL` as a fallback. `NEO4J_HTTP_URL` remains available for HTTP. Preserve `NEO4J_DATABASE` separately. |
| `QDRANT_HTTP_URL` | The vector-store settings owner accepts the old scheme, host and port when needed. When both forms are supplied, they must agree. Keep the server API key, query key and any scoped direct-text key separate. The production Qdrant image accepts its server key through its service adapter. Existing local server overrides remain at the Qdrant service boundary. |
| `RAG_TEMPORAL_SHARED_ROOT`, `QDRANT_HTTP_URL` | Direct-text ingestion inherits the common settings. Its two prefixed root/URL overrides remain available to standalone callers. Shipped readiness checks destination agreement. |

Remove the compatibility fallbacks only after operator overlays and standalone callers have adopted canonical inputs. Use the existing mode explicitly when changing reranking. Fresh local installations default to `none`. Provisioning preserves the older implicit `external` fallback for upgraded custom local project files. Production defaults to `external`. Keep the existing provider and dataset embedding model assignments when changing deployment configuration.

## Runtime options and system configuration

- **Database.** Use a separate migration DSN to apply Alembic revision `0009`.
  Give the backend's restricted runtime role only the operational grants on
  `hawki_backend`. Preserve the historical `public` tables.
- **Service authentication.** Configure the JWT issuer, HTTPS JWKS, audience,
  client registry, and scopes.
- **Models.** `RAG_BACKEND_QUERY_MODELS` registers chat and vision models by
  provider. At dataset creation, the backend stores the defaults from
  `RAG_BACKEND_DATASET_EMBEDDING_PROVIDER` and
  `RAG_BACKEND_DATASET_EMBEDDING_MODEL` in the dataset record. A change to
  either default applies to new datasets. Existing datasets and their vectors
  keep the stored embedding contract.
- **Workers.** Match the Temporal address, namespace, queue names, and callback
  signing secret across the backend and workers. Mount the shared artifact
  volume for ingestion. Keep the clocks synchronized because callbacks sign a
  timestamp and the serialized body. The backend accepts timestamps within
  300 seconds of its clock. Readiness validates
  `RAG_WORKER_CALLBACK_MAX_AGE_SECONDS` separately, and the runtime verifier
  uses its fixed limit.
- **Stores and reranker.** Configure the Qdrant, Neo4j, and reranker endpoints
  and credentials on the server. The dataset record determines physical
  collections and namespaces.
- **Crawler.** When URL ingestion is enabled, set `EXTERNAL_SCRAPER_URL` on
  the scraper worker. It checks that the crawler implements `crawler-api`.
  FastAPI sends crawler operations to the worker through Temporal.

Recreate affected services after changing environment settings. Apply schema
migrations separately. Readiness reports dependency and configuration failures.

## Reranking

With `RAG_BACKEND_QUERY_RERANKER=external`, `RERANKER_PROVIDER` selects the
implementation. The default `cohere` and the alias `legacy_http` use the HTTP
endpoint in `RERANKER_API_URL`. `local` loads the CrossEncoder named in
`RAG_RERANKER_MODEL` inside FastAPI and requires the CPU or GPU model extra.
`litellm` uses the SDK with a `provider/model` value in `RERANKER_MODEL`.
Direct routes such as `cohere/rerank-v3.5` use provider credentials and require
no LiteLLM service.

For `litellm_proxy/<alias>`, set `LITELLM_PROXY_API_BASE` and
`LITELLM_PROXY_API_KEY`. To try another alias on the same gateway after a
transient failure, set `RERANKER_FALLBACK_MODEL=litellm_proxy/<fallback-alias>`.
An unset value or `none` disables fallback. Live readiness uses a fixed synthetic
query and can incur remote provider usage. Production embedding and generation
readiness has its own provider checks.

The external gateway resolves model aliases using its own provider configuration.
For SDK reranking, embedding and generation, the client can follow up to five
HTTP redirects within the original scheme, hostname and effective port. Configure
the final HTTPS API base if your deployment redirects to a different origin.

## Graph extraction

The dataset record determines whether a graph scope is available. Managed
documents, including inline text, and URL tasks can request graph processing
through their respective inputs. The historical `IngestTextWorkflow` remains
vector-only.
