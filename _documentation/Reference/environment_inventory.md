# RAWKI configuration inventory

This inventory counts distinct configuration names, including first-party runtime reads, Compose inputs and service-image adapters, Make overrides, build settings and optional integration tests. Each name counts once, even when several services consume it. The deployment count excludes the separate image/build, Make-only and test sections. Generic shell variables, inherited OS and tool settings that RAWKI never selects, CI action secrets, API payload fields and arbitrary upstream SDK settings are outside this count. Values come from tracked templates, service adapters and source defaults. Private environment files and generated secrets are excluded.

The consumer column gives representative owners. `backend/` means `python_backend/src/hawki_backend/`. Package and service paths are relative to `python_rag/`, and an ellipsis abbreviates their import package. **Manual** refers to the supplied Compose deployments. **prod** means the operator supplies or verifies the value for production. **when selected** applies only to the named integration, provider or tool. No row requires entering an internal credential for ordinary local startup. A default for an inactive template is its example value only. A shared default or image adapter can still have a necessary independent consumer. An obsolete candidate has no identified RAWKI consumer and should be checked against operator-managed overlays before removal.

The deployment table has **272 names**. Of these, 271 have a runtime, image or tool contract and one (`LOG_LEVEL`) retains an unverified upstream image contract. The primary owners are 213 first-party application and worker settings, 25 service-image/infrastructure inputs, 16 Docker/host/release inputs, 13 SDK/dependency inputs and four operator inputs. The separate tool, build/process and test tables contain 27, 28 and 36 names, respectively.

The former deployment count of 275 included seven ineffective names and one rejected spelling. The project-wide env-file selector has also been retired. Six SDK inputs are now counted explicitly. This accounting includes compatibility aliases with active readers. Moving an image variable into a service adapter leaves it in the count.

Use the [operator contract and precedence guide](../Operations/5_environment_db_queue.md). Local `make up` uses generated credentials and requires zero manual assignments. Production requires independent database credentials, release references, model routes and trusted service identities. Service adapters allow advanced overrides without passing the entire project environment to containers.

## Deployment and operational settings

272 distinct names, including the deferred image setting.

| Name | Purpose | Consumer | Default | Scope | Manual | Classification | Related setting | Historical | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `AWS_ACCESS_KEY_ID` | Identify the optional AWS SDK credential | LiteLLM provider SDK, _docker_production/env/backend.env | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | provider only |
| `AWS_DEFAULT_REGION` | Supply the default AWS provider region | LiteLLM provider SDK, _docker_production/env/backend.env | `unset` | Both | when selected | DEFAULT | — | — | provider only |
| `AWS_REGION` | Select the AWS provider region | LiteLLM provider SDK, _docker_production/env/backend.env | `unset` | Both | when selected | DEFAULT | — | — | provider only |
| `AWS_SECRET_ACCESS_KEY` | Authenticate the optional AWS credential | LiteLLM provider SDK, _docker_production/env/backend.env | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | provider only |
| `AWS_SESSION_TOKEN` | Use temporary AWS credentials | LiteLLM provider SDK, _docker_production/env/backend.env | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | provider only |
| `BIND_ON_IP` | Temporal listener address | Temporal image | `0.0.0.0` | Both | no | DEFAULT | — | — | keep |
| `CHUNK_OVERLAP_SIZE` | Repeat context between adjacent chunks | backend/main.py, backend/managed_documents/service.py | `250` | Both | no | DEFAULT | — | — | keep |
| `CHUNK_SIZE` | Bound the size of an indexed text chunk | backend/main.py, backend/managed_documents/service.py | `1200` | Both | no | DEFAULT | — | — | keep |
| `COHERE_API_KEY` | Authenticate COHERE service requests | Model SDK | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `COMPOSE_FILE` | Select the base stack and overlays in order | Compose CLI | `selected by Make` | Both | no | AUTOMATIC | — | — | keep |
| `CUDA_VISIBLE_DEVICES` | Hide accelerators when the GPU memory guard selects CPU | CUDA runtime, scripts/deployment/gpu_guard.sh | `inherited, cleared by low-memory GPU guard` | Both | no | AUTOMATIC | — | — | keep |
| `CUSTOM_CONVERTER_STATUS_PATH` | Poll a custom conversion job by job ID | backend/managed_documents/service.py | `/jobs/{job_id}` | Both | no | DEFAULT | — | — | keep |
| `CUSTOM_CRAWLER_API_KEY` | Authenticate older crawler client configurations | services/hawki_scraper_worker/…/scraper_worker/settings.py | `unset` | Both | when selected | SECURITY-CRITICAL | EXTERNAL_SCRAPER_TOKEN | yes | compatibility |
| `CUSTOM_CRAWLER_TASK_UI_PROFILES_PATH` | Read the saved crawl profile list | services/hawki_scraper_worker/…/scraper_worker/scraping/catalog.py | `/ui/api/profiles` | Both | no | DEFAULT | — | — | keep |
| `CUSTOM_CRAWLER_TASK_UI_TASKS_PATH` | Read saved crawler tasks | services/hawki_scraper_worker/…/scraper_worker/scraping/catalog.py | `/ui/api/tasks` | Both | no | DEFAULT | — | — | keep |
| `CUSTOM_CRAWLER_TASK_UI_URL` | Reach the crawler's saved task and profile catalog | services/hawki_scraper_worker/…/scraper_worker/scraping/catalog.py | `external crawler URL` | Both | no | DEFAULT | — | — | keep |
| `CUSTOM_CRAWLER_URL` | Fallback crawler endpoint for older worker configurations | services/hawki_scraper_worker/…/scraper_worker/settings.py, scripts/crawler/run_crawler.py | `http://crawl4ai-service (worker fallback)` | Both | no | REDUNDANT | EXTERNAL_SCRAPER_URL | yes | compatibility |
| `DB` | Temporal SQL driver | Temporal image | `postgres12` | Both | no | DEFAULT | — | — | keep |
| `DBNAME` | Temporal persistence database | Temporal image | `temporal (Temporal image)` | Prod | no | DEFAULT | — | — | keep |
| `DB_DATABASE` | Application database name | _docker_production/env/postgres.env, service env adapters | `hawki_rag` | Both | no | DEFAULT | — | — | keep |
| `DB_HOST` | Verify local bootstrap target | scripts/maintenance/archive_historical_orphan.py, scripts/setup/bootstrap_local_database.py | `postgres` | Local | no | DEFAULT | — | — | keep |
| `DB_PASSWORD` | Provisioning and Temporal login password | _docker_production/env/postgres.env, _docker_production/env/temporal.env | `change_me locally / required in production` | Both | prod | SECURITY-CRITICAL | — | — | keep |
| `DB_PORT` | Connect Temporal to the PostgreSQL listener | Temporal image | `5432` | Both | no | DEFAULT | — | — | keep |
| `DB_USERNAME` | Provisioning and Temporal login | _docker_production/env/postgres.env, _docker_production/env/temporal.env | `rag_user` | Both | no | DEFAULT | — | — | keep |
| `DEFAULT_NAMESPACE` | Tell the Temporal image which namespace to initialize | Temporal image, _docker_production/docker-compose.yml | `${TEMPORAL_NAMESPACE}` | Both | no | AUTOMATIC | TEMPORAL_NAMESPACE | — | keep |
| `DEFAULT_NAMESPACE_RETENTION` | Set event retention when Temporal creates the namespace | Temporal image | `image default (addon example 24h)` | Prod | no | DEFAULT | — | — | keep |
| `DOCKER_HOST` | Select Docker endpoint, checked by local provisioning | Compose CLI, scripts/setup/provision_local_api.py | `current Docker context` | Both | no | DEFAULT | — | — | keep |
| `ENVIRONMENT` | Environment | Website scraper image | `production` | Prod | no | DEFAULT | — | — | keep |
| `EXTERNAL_CONVERTER_START_PATH` | Submit a file to the selected converter | backend/managed_documents/api.py, services/hawki_converter_worker/…/converter_worker/settings.py | `/extract` | Both | no | DEFAULT | — | — | keep |
| `EXTERNAL_CONVERTER_STATUS_PATH` | Poll the configured asynchronous converter | backend/managed_documents/service.py, services/hawki_converter_worker/…/converter_worker/settings.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `EXTERNAL_CONVERTER_TOKEN` | External converter token | backend/managed_documents/api.py, services/hawki_converter_worker/…/converter_worker/settings.py | `local fixture / FILE_CONVERTER_TOKEN in production` | Both | no | SECURITY-CRITICAL | FILE_CONVERTER_TOKEN | — | keep |
| `EXTERNAL_CONVERTER_URL` | External converter url | backend/managed_documents/api.py, backend/ops/service.py | `http://hawki-toolkit-file-converter-file-converter-1` | Both | no | DEFAULT | — | — | keep |
| `EXTERNAL_SCRAPER_START_PATH` | Submit a crawl to the external scraper | services/hawki_scraper_worker/…/scraper_worker/settings.py | `/crawl` | Both | no | DEFAULT | — | — | keep |
| `EXTERNAL_SCRAPER_STATUS_PATH` | Read crawl status by external job ID | services/hawki_scraper_worker/…/scraper_worker/settings.py | `/status/{job_id}` | Both | no | DEFAULT | — | — | keep |
| `EXTERNAL_SCRAPER_TOKEN` | External scraper token | services/hawki_scraper_worker/…/scraper_worker/settings.py, scripts/crawler/run_crawler.py | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `EXTERNAL_SCRAPER_URL` | Reach the external crawler from the scraper worker | services/hawki_scraper_worker/…/scraper_worker/settings.py, scripts/crawler/run_crawler.py | `worker fallback, or http://scraper with addon` | Both | when selected | REQUIRED | — | — | keep |
| `FILE_CONVERTER_BASE_URL` | File converter base url | services/hawki_converter_worker/…/converter_worker/settings.py, _docker_production/env/backend.env | `http://hawki-toolkit-file-converter-file-converter-1` | Both | no | REDUNDANT | EXTERNAL_CONVERTER_URL | yes | compatibility |
| `FILE_CONVERTER_SUPPORTED_EXTENSIONS` | Advertise the configured external converter's supported formats | backend/ops/service.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `FILE_CONVERTER_TOKEN` | File converter token | services/hawki_converter_worker/…/converter_worker/settings.py, _docker_production/env/backend.env | `local template fixture / required in production` | Both | prod | SECURITY-CRITICAL | — | — | keep |
| `F_API_KEY` | Authenticate F service requests | External file-converter image | `FILE_CONVERTER_TOKEN` | Prod | no | SECURITY-CRITICAL | FILE_CONVERTER_TOKEN | — | keep |
| `GPU_MIN_FREE_MB` | Select CPU when free GPU memory falls below this threshold | _docker_production/env/ollama.env, _docker_production/ollama/ollama-entrypoint.sh | `4096` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_DEBUG` | Graph debug | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py, services/hawki_indexer_worker/…/indexer_worker/indexing/graph_settings.py | `false` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_DEBUG_LLM` | Graph debug llm | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `false` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_DOC_MAX_CHARS` | Bound document characters passed to graph extraction | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py, services/hawki_indexer_worker/…/indexer_worker/indexing/graph_settings.py | `6000` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_DOC_MAX_CHUNKS` | Bound the number of input chunks per graph document | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py, services/hawki_indexer_worker/…/indexer_worker/indexing/graph_settings.py | `6` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_DOC_TIMEOUT` | Limit graph extraction time per document | services/hawki_indexer_worker/…/indexer_worker/indexing/graph_settings.py | `0.0` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_EMBEDDING_DIMENSIONS` | Map model IDs to dimensions when embedding size cannot be discovered | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `hawki-ollama-embedding=1024,hawki-openai-embedding=1536,hawki-embedding=1024` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_EMBED_JUNK_ALLOWLIST` | Allow explicitly recognized terms through graph quality filtering | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_EMBED_JUNK_DENYLIST` | Reject configured terms during graph quality filtering | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_EMBED_JUNK_STRICT` | Apply stricter graph embedding input filtering | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `true` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_MAX_CHARS` | Graph max chars | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/text.py | `2000` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_MAX_LINES` | Graph max lines | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/text.py | `40` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_MIN_CHUNK_CHARS` | Skip graph extraction for very short chunks | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `80` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_MIN_DOC_CHARS` | Skip graph extraction for very short documents | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `80` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_PERF_LOG` | Record graph operation performance | packages/graph_store/…/graph_store/settings.py, services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `0` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_RESET_CACHE_PER_DOC` | Control reuse of extraction caches between documents | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `true` | Both | no | DEFAULT | — | — | keep |
| `GRAPH_TEMPERATURE` | Set sampling temperature for graph extraction | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `0.0` | Both | no | DEFAULT | — | — | keep |
| `HAWKI_RERANKER_PRELOAD` | Load the standalone reranker during startup | services/hawki_reranker/…/reranker/main.py, docker/env/reranker.env | `false` | Both | no | DEFAULT | — | — | keep |
| `HF_TOKEN` | Authenticate downloads from the model registry | Model SDK | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `INGEST_BATCH_SIZE` | Limit chunks written in a single indexing batch | backend/main.py, backend/managed_documents/service.py | `64` | Both | no | DEFAULT | — | — | keep |
| `JINA_AI_API_KEY` | Authenticate JINA AI service requests | Model SDK | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `JINA_API_KEY` | Authenticate JINA service requests | packages/retrieval/…/rag_retrieval/adapters/reranker_client.py | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `JINA_RERANKER_MODEL` | Jina reranker model | packages/retrieval/…/rag_retrieval/adapters/reranker_client.py | `mixedbread-ai/mxbai-rerank-base-v1` | Both | no | DEFAULT | — | — | keep |
| `LITELLM_API_KEY` | Authenticate LITELLM service requests | packages/model_providers/…/model_providers/litellm.py | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `LITELLM_API_URL` | OpenAI-compatible inference endpoint | packages/model_providers/…/model_providers/litellm.py | `unset` | Both | when selected | REQUIRED | — | — | keep |
| `LITELLM_CHAT_MODEL` | Litellm chat model | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `LITELLM_CHAT_TIMEOUT` | Bound time spent on litellm chat requests | packages/model_providers/…/model_providers/litellm.py | `240` | Both | no | DEFAULT | — | — | keep |
| `LITELLM_EMBED_MODEL` | Litellm embed model | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `LITELLM_EMBED_TIMEOUT` | Bound time spent on litellm embed requests | packages/model_providers/…/model_providers/litellm.py | `60` | Both | no | DEFAULT | — | — | keep |
| `LITELLM_LOCAL_MODEL_COST_MAP` | Use LiteLLM's packaged model cost metadata | python_rag/benchmarks/rerank/benchmark.py, python_rag/benchmarks/rerank/smoke.py | `true` | Both | no | DEFAULT | — | — | keep |
| `LITELLM_PROXY_API_BASE` | Reach the independent proxy used by SDK reranking | packages/retrieval/…/rag_retrieval/adapters/reranker_factory.py, python_rag/benchmarks/rerank/benchmark.py | `unset (SDK proxy reranker)` | Both | when selected | REQUIRED | — | — | keep |
| `LITELLM_PROXY_API_KEY` | Authenticate LITELLM PROXY service requests | packages/retrieval/…/rag_retrieval/adapters/reranker_factory.py, python_rag/benchmarks/rerank/benchmark.py | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `LITELLM_TEMPERATURE` | Set the gateway model's sampling temperature | packages/model_providers/…/model_providers/litellm.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `LITELLM_TIMEOUT` | Bound time spent on litellm requests | packages/model_providers/…/model_providers/litellm.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `LITELLM_VISION_MODEL` | Litellm vision model | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `LOG_LEVEL` | Requested Python runtime image verbosity | local identity adapter; image-level effect unverified | `info` | Both | no | DEFAULT | — | — | defer |
| `MAX_ASYNC` | Bound concurrent graph inference work | LightRAG | `2` | Both | no | DEFAULT | — | — | keep |
| `MAX_EXTRACT_INPUT_TOKENS` | Limit the token budget used by graph extraction | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/text.py | `0` | Both | no | DEFAULT | — | — | keep |
| `MAX_PARALLEL_INSERT` | Bound parallel graph insertions | LightRAG | `2` | Both | no | DEFAULT | — | — | keep |
| `MODEL_WARMUP_API_URL` | Model warmup api url | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `http://rag_backend` | Both | no | DEFAULT | — | — | keep |
| `MODEL_WARMUP_DATASET_ID` | Target the authorized dataset for the optional warmup query | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `unset` | Both | when selected | REQUIRED | — | — | keep |
| `MODEL_WARMUP_ENABLED` | Schedule synthetic model warmup | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `false` | Both | no | DEFAULT | — | — | keep |
| `MODEL_WARMUP_INCLUDE_VISION` | Include a vision probe during warmup | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `true` | Both | no | DEFAULT | — | — | keep |
| `MODEL_WARMUP_PROVIDER` | Model warmup provider | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `ollama` | Both | no | DEFAULT | — | — | keep |
| `MODEL_WARMUP_QUERY` | Supply the synthetic warmup question | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `Show an example from the handbook.` | Both | no | DEFAULT | — | — | keep |
| `MODEL_WARMUP_SCHEDULE_CRON` | Schedule recurring warmup in Temporal | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `0 6 * * *` | Both | no | DEFAULT | — | — | keep |
| `MODEL_WARMUP_SCHEDULE_TZ` | Interpret the warmup schedule's time zone | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `Europe/Berlin` | Both | no | DEFAULT | — | — | keep |
| `MODEL_WARMUP_SERVICE_JWT_FILE` | Read the short-lived service token for the optional query probe | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `NEO4J_AUTH` | Pass authentication to the Neo4j image | Neo4j image | `NEO4J_USER/NEO4J_PASSWORD` | Both | no | AUTOMATIC | NEO4J_USER + NEO4J_PASSWORD | — | keep |
| `NEO4J_BOLT_URL` | Neo4j bolt url | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `unset` | Both | no | DEFAULT | NEO4J_URI | yes | compatibility |
| `NEO4J_DATABASE` | Select the graph database within Neo4j | backend/main.py, backend/managed_documents/service.py | `neo4j` | Both | no | DEFAULT | — | — | keep |
| `NEO4J_HTTP_URL` | Neo4j http url | services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `http://neo4j:7474` | Both | no | DEFAULT | — | — | keep |
| `NEO4J_LOG_LATENCY` | Neo4j log latency | packages/graph_store/…/graph_store/settings.py | `false` | Both | no | DEFAULT | — | — | keep |
| `NEO4J_MAX_TRANSACTION_RETRY_TIME` | Bound managed Neo4j transaction retries | packages/graph_store/…/graph_store/settings.py | `30` | Both | no | DEFAULT | — | — | keep |
| `NEO4J_PASSWORD` | Authenticate the graph database and clients | packages/graph_store/…/graph_store/settings.py, services/hawki_indexer_worker/…/indexer_worker/adapters/neo4j_cleanup.py | `change_me locally / required in production` | Both | prod | SECURITY-CRITICAL | — | — | keep |
| `NEO4J_URI` | Connect the graph driver to the Bolt endpoint | packages/graph_store/…/graph_store/settings.py, services/hawki_indexer_worker/…/indexer_worker/adapters/neo4j_cleanup.py | `bolt://neo4j:7687` | Both | no | DEFAULT | — | — | keep |
| `NEO4J_USER` | Authenticate the graph driver with its configured login | packages/graph_store/…/graph_store/settings.py, services/hawki_indexer_worker/…/indexer_worker/adapters/neo4j_cleanup.py | `neo4j` | Both | no | DEFAULT | — | — | keep |
| `NEO4J_USERNAME` | Supply the login expected by graph libraries | packages/graph_store/…/graph_store/settings.py, services/hawki_indexer_worker/…/indexer_worker/adapters/neo4j_cleanup.py | `neo4j` | Both | no | DEFAULT | NEO4J_USER | — | keep |
| `NVIDIA_VISIBLE_DEVICES` | Expose the selected devices to the container | NVIDIA container runtime | `void in CPU addon / all in GPU addon` | Prod | no | AUTOMATIC | — | — | keep |
| `OLLAMA_API_URL` | Ollama api url | packages/model_providers/…/model_providers/ollama.py | `http://hawki_ollama:11434/api` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_CHAT_BACKOFF` | Scale delay between retried chat requests | packages/model_providers/…/model_providers/ollama_helpers.py | `1.5` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_CHAT_JITTER` | Vary retry delays across chat requests | packages/model_providers/…/model_providers/ollama_helpers.py | `0.2` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_CHAT_RETRIES` | Bound chat request retries | packages/model_providers/…/model_providers/ollama_helpers.py | `0` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_CHAT_TIMEOUT` | Bound time spent on ollama chat requests | packages/model_providers/…/model_providers/ollama_helpers.py, services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `240` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_EMBED_MAX_CHARS` | Limit text passed to an embedding request | packages/model_providers/…/model_providers/ollama_helpers.py | `4000` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_EMBED_MODEL` | Ollama embed model | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py, scripts/setup/provision_local_api.py | `bge-m3` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_EMBED_NAN_ZERO_FALLBACK` | Select the fallback for invalid embedding values | packages/model_providers/…/model_providers/ollama_helpers.py, services/hawki_indexer_worker/…/indexer_worker/adapters/raganything/settings.py | `true` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_EMBED_TIMEOUT` | Bound time spent on ollama embed requests | packages/model_providers/…/model_providers/ollama_helpers.py | `60.0` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_KEEP_ALIVE` | Set how long Ollama retains a loaded model | Ollama image, packages/model_providers/…/model_providers/ollama.py | `provider default locally / 24h in Ollama addon` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_NUM_PREDICT` | Bound generated tokens per response | packages/model_providers/…/model_providers/ollama_helpers.py | `256` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_RAG_MODEL` | Ollama rag model | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py, scripts/setup/provision_local_api.py | `llama3.1:8b` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_TEMPERATURE` | Ollama temperature | packages/model_providers/…/model_providers/ollama_helpers.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_TOP_P` | Set the probability mass for token sampling | packages/model_providers/…/model_providers/ollama_helpers.py | `0.9` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_VISION_MODEL` | Ollama vision model | services/hawki_workflow_worker/…/workflow_worker/model_warmup.py, scripts/setup/provision_local_api.py | `qwen2.5vl:7b` | Both | no | DEFAULT | — | — | keep |
| `OLLAMA_VULKAN` | Disable Vulkan when the guard falls back to CPU | Ollama image, _docker_production/ollama/ollama-entrypoint.sh | `inherited, disabled by GPU guard` | Prod | no | AUTOMATIC | — | — | keep |
| `ORIGIN` | Public origin used by the optional scraper | Website scraper image, _docker_production/env/website-scraper.env | `RAG_SCRAPER_ORIGIN or http://scraper` | Prod | no | DEFAULT | RAG_SCRAPER_ORIGIN | — | keep |
| `PGID` | Container/shared group ID | Python/NGINX runtime, _docker_production/docker-compose.yml | `1000` | Both | no | AUTOMATIC | — | — | keep |
| `PIPELINE_SHARED_STORAGE_GID` | Give the API and workers shared-group access to artifacts | docker/python_rag/80-rawki-runtime-permissions.sh | `${PGID}` | Both | no | DEFAULT | PGID | — | keep |
| `POSTGRES_DB` | Create the application database during cluster initialization | PostgreSQL image, scripts/maintenance/archive_historical_orphan.py | `DB_DATABASE` | Both | no | AUTOMATIC | DB_DATABASE | — | keep |
| `POSTGRES_PASSWORD` | Postgres password | PostgreSQL image, scripts/maintenance/archive_historical_orphan.py | `DB_PASSWORD` | Both | no | SECURITY-CRITICAL | DB_PASSWORD | — | keep |
| `POSTGRES_PWD` | Temporal SQL password | Temporal image | `DB_PASSWORD` | Both | no | SECURITY-CRITICAL | DB_PASSWORD | — | keep |
| `POSTGRES_SEEDS` | Locate PostgreSQL for Temporal's persistence adapter | Temporal image | `postgres` | Both | no | AUTOMATIC | — | — | keep |
| `POSTGRES_USER` | Initialize the PostgreSQL admin login and connect Temporal | Temporal image, scripts/maintenance/archive_historical_orphan.py | `DB_USERNAME` | Both | no | AUTOMATIC | DB_USERNAME | — | keep |
| `PUID` | Container process user ID | Python/NGINX runtime, _docker_production/env/identity.env | `1000` | Both | no | AUTOMATIC | — | — | keep |
| `QDRANT_API_KEY` | Authenticate QDRANT service requests | backend/datasets/catalog.py, backend/text_ingestion/settings.py | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `QDRANT_COLLECTION` | Default collection for the standalone vector adapter | packages/vector_store/…/vector_store/settings.py | `hawki_docs` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_COUNT_TIMEOUT` | Bound time spent on qdrant count requests | packages/vector_store/…/vector_store/settings.py | `QDRANT_TIMEOUT` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_DELETE_TIMEOUT` | Bound time spent on qdrant delete requests | packages/vector_store/…/vector_store/settings.py | `QDRANT_TIMEOUT` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_FALLBACK_ALL` | Qdrant fallback all | packages/vector_store/…/vector_store/settings.py | `true` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_FALLBACK_PER_COLLECTION` | Qdrant fallback per collection | packages/vector_store/…/vector_store/settings.py | `0` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_HOST` | Build the retrieval adapter's vector endpoint | packages/vector_store/…/vector_store/settings.py | `qdrant` | Both | no | DEFAULT | QDRANT_HTTP_URL | yes | compatibility |
| `QDRANT_HTTP_URL` | Canonical HTTP(S) destination for query, indexing, catalog and deletion | packages/vector_store/…/settings.py, backend/datasets/catalog.py, backend/text_ingestion/settings.py | `http://qdrant:6333` | Both | no | DEFAULT | QDRANT_SCHEME + QDRANT_HOST + QDRANT_PORT | — | keep |
| `QDRANT_LOG_LATENCY` | Qdrant log latency | packages/vector_store/…/vector_store/settings.py | `false` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_PORT` | Select the retrieval adapter's vector listener port | packages/vector_store/…/vector_store/settings.py | `6333` | Both | no | DEFAULT | QDRANT_HTTP_URL | yes | compatibility |
| `QDRANT_RETRY_ATTEMPTS` | Qdrant retry attempts | packages/vector_store/…/vector_store/settings.py | `3` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_RETRY_ATTEMPTS_COLLECTION_CREATE` | Bound Qdrant retries for collection create operations | packages/vector_store/…/vector_store/settings.py | `QDRANT_RETRY_ATTEMPTS` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_RETRY_ATTEMPTS_COUNT` | Bound Qdrant retries for count operations | packages/vector_store/…/vector_store/settings.py | `QDRANT_RETRY_ATTEMPTS` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_RETRY_ATTEMPTS_DELETE` | Bound Qdrant retries for delete operations | packages/vector_store/…/vector_store/settings.py | `QDRANT_RETRY_ATTEMPTS` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_RETRY_ATTEMPTS_READ` | Bound Qdrant retries for read operations | packages/vector_store/…/vector_store/settings.py | `QDRANT_RETRY_ATTEMPTS` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_RETRY_ATTEMPTS_SCROLL` | Bound Qdrant retries for scroll operations | packages/vector_store/…/vector_store/settings.py | `QDRANT_RETRY_ATTEMPTS` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_RETRY_ATTEMPTS_SEARCH` | Bound Qdrant retries for search operations | packages/vector_store/…/vector_store/settings.py | `QDRANT_RETRY_ATTEMPTS` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_RETRY_ATTEMPTS_UPSERT` | Bound Qdrant retries for upsert operations | packages/vector_store/…/vector_store/settings.py | `QDRANT_RETRY_ATTEMPTS` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_SCHEME` | Select HTTP or HTTPS for the retrieval adapter | packages/vector_store/…/vector_store/settings.py | `http` | Both | no | DEFAULT | QDRANT_HTTP_URL | yes | compatibility |
| `QDRANT_SEARCH_ALL` | Qdrant search all | packages/vector_store/…/vector_store/settings.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_SEARCH_ALL_PER_COLLECTION` | Qdrant search all per collection | packages/vector_store/…/vector_store/settings.py | `0` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_SEARCH_TIMEOUT` | Bound time spent on qdrant search requests | packages/vector_store/…/vector_store/settings.py | `QDRANT_TIMEOUT` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_TEXT_FALLBACK_TERMS` | Bound terms used for fallback text search | packages/vector_store/…/vector_store/settings.py | `3` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_TEXT_SCROLL_BATCH` | Set the number of points requested per text scroll | packages/vector_store/…/vector_store/settings.py | `256` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_TEXT_SCROLL_HARD_CAP` | Bound total points scanned for fallback text matching | packages/vector_store/…/vector_store/settings.py | `50000` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_TEXT_SCROLL_LIMIT` | Qdrant text scroll limit | packages/retrieval/…/rag_retrieval/query/fallback.py | `200` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_TIMEOUT` | Bound time spent on qdrant requests | packages/vector_store/…/vector_store/settings.py | `30` | Both | no | DEFAULT | — | — | keep |
| `QDRANT_UPSERT_TIMEOUT` | Bound time spent on qdrant upsert requests | packages/vector_store/…/vector_store/settings.py | `QDRANT_TIMEOUT` | Both | no | DEFAULT | — | — | keep |
| `QDRANT__SERVICE__API_KEY` | Require API-key authentication on the Qdrant server | Qdrant image | `unset` | Prod | when selected | SECURITY-CRITICAL | — | — | keep |
| `RAGANYTHING_SUPPORTED_UPLOAD_EXTENSIONS` | Native parser extension allowlist | backend/managed_documents/service.py, backend/ops/service.py | `pdf,doc,docx,ppt,pptx,xls,xlsx,jpg,jpeg,png,bmp,tif,tiff,gif,webp,txt,md` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_AUTH_ALGORITHMS` | Allow only configured JWT signing algorithms | backend/settings.py, _docker_production/env/backend.env | `RS256 (Compose)` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_AUDIENCE` | Require the token target audience | backend/settings.py, scripts/setup/provision_local_api.py | `hawki-backend` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_CLIENTS` | Map issuer client IDs to allowed principal types | backend/settings.py, scripts/setup/provision_local_api.py | `local management + query clients / registered production clients` | Both | prod | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_ISSUER` | Require an exact token issuer | backend/settings.py, scripts/setup/provision_local_api.py | `local HTTPS issuer / operator value in production` | Both | prod | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_JWKS_CACHE_TTL_SECONDS` | Set the normal signing key cache lifetime | backend/settings.py | `600` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_JWKS_MAX_BYTES` | Bound the size of a fetched signing key set | backend/settings.py | `524288` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_JWKS_MAX_STALE_SECONDS` | Bound use of cached signing keys during issuer outages | backend/settings.py | `3600` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_JWKS_MIN_REFRESH_SECONDS` | Rate-limit key refreshes for unknown key IDs | backend/settings.py | `60` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_JWKS_TIMEOUT_SECONDS` | Bound the issuer key fetch | backend/settings.py | `3` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_JWKS_URL` | Resolve signing keys from the trusted HTTPS endpoint | backend/settings.py, scripts/setup/provision_local_api.py | `local issuer /jwks.json / operator value in production` | Both | prod | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_LEEWAY_SECONDS` | Allow bounded clock skew in token verification | backend/settings.py | `30` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_MAX_TOKEN_TTL_SECONDS` | Reject tokens with excessive lifetimes | backend/settings.py | `3600` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_AUTH_TENANT_CLAIM` | Read tenant identity from a verified claim | backend/settings.py, scripts/crawler/run_crawler.py | `tenant_id` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_CUSTOM_UPLOADS_ENABLED` | Custom uploads enabled | backend/ops/service.py, _docker_production/env/backend.env | `false` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_DATASET_CLEANUP_ENABLED` | Gate background dataset cleanup | backend/main.py | `false` | Both | no | SECURITY-CRITICAL | — | yes | keep |
| `RAG_BACKEND_DATASET_CLEANUP_INTERVAL_SECONDS` | Dataset cleanup interval seconds | backend/main.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_DATASET_EMBEDDING_MODEL` | Choose the embedding model recorded for newly created datasets | backend/main.py, backend/ops/service.py | `bge-m3 locally / hawki-openai-embedding in production` | Both | when selected | REQUIRED | — | — | keep |
| `RAG_BACKEND_DATASET_EMBEDDING_PROVIDER` | Choose the embedding provider recorded for newly created datasets | backend/main.py, backend/ops/service.py | `ollama locally / litellm in production template` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_DATASET_GRAPH_ENABLED` | Choose whether new datasets include graph storage by default | backend/main.py | `true locally / false in production template` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_DB_CONNECT_TIMEOUT_SECONDS` | Bound database connection establishment | backend/settings.py | `3` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_DB_DSN` | Restricted application connection, or explicit Alembic operator connection | backend/settings.py, scripts/setup/bootstrap_local_database.py | `generated locally / required in production` | Both | prod | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_DB_POOL_RECYCLE_SECONDS` | Retire aged pooled database connections | backend/settings.py | `300` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_DB_POOL_SIZE` | Bound persistent application database connections per pool | backend/settings.py | `5` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_DB_POOL_TIMEOUT_SECONDS` | Bound waiting for a pooled database connection | backend/settings.py | `3` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_DB_STATEMENT_TIMEOUT_MS` | Cancel database statements exceeding the runtime time budget | backend/settings.py | `2000` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_HISTORICAL_ARCHIVE_ROOT` | Locate preserved evidence and enforce reservations | backend/historical_archive.py, _docker_production/env/backend.env | `/shared/.historical-orphans in Compose` | Both | no | SECURITY-CRITICAL | — | yes | keep |
| `RAG_BACKEND_IMAGE` | Select the published backend image by tag or digest | _docker_production/docker-compose.yml | `operator-supplied image reference` | Prod | prod | REQUIRED | — | — | keep |
| `RAG_BACKEND_LOCAL_HEALTH_URL` | Local health url | backend/readiness.py | `http://127.0.0.1/v1/health` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_MANAGED_DOCUMENTS_ENABLED` | Enable the managed document lifecycle | backend/deployment.py, backend/main.py | `true (Compose)` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_QUERY_DATASETS` | Static authorized dataset registry for isolated environment mode | backend/deployment.py, backend/query/settings.py | `unset in database mode` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_QUERY_DATASET_SOURCE` | Select trusted dataset authority | backend/deployment.py, backend/main.py | `database (Compose)` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_QUERY_MODELS` | Select allowed query and vision models per provider | backend/query/settings.py, scripts/setup/provision_local_api.py | `Ollama registry locally / required in production` | Both | prod | REQUIRED | — | — | keep |
| `RAG_BACKEND_QUERY_RERANKER` | Choose the reranking strategy for authorized results | backend/query/settings.py, backend/readiness.py | `none on fresh local / external in production; previous local fallback preserved` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_QUERY_RERANKER_MIX_MODE` | Query reranker mix mode | backend/query/settings.py | `true` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_QUERY_RERANKER_MIX_WEIGHT` | Query reranker mix weight | backend/query/settings.py | `0.5` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_QUERY_RERANK_TOP_N` | Bound candidates passed to reranking | backend/query/settings.py | `20` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_READINESS_JWKS_KEY_ID` | Probe the public signing key by ID | backend/readiness.py, scripts/setup/provision_local_api.py | `local signing key ID / operator value in production` | Both | prod | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_REQUIRE_READY_SCHEMA` | Check schema revision and runtime grants before starting recovery | backend/main.py | `true (Compose)` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_SERVICE_ONLY` | Enforce service principals | backend/auth/dependencies.py, backend/deployment.py | `true (Compose)` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_BACKEND_TEXT_INGESTION_ENABLED` | Enable admission and processing of direct text | backend/deployment.py, backend/readiness.py | `true` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_TEXT_INGESTION_QDRANT_API_KEY` | Authenticate RAG BACKEND TEXT INGESTION QDRANT service requests | backend/text_ingestion/settings.py | `shared client key locally unless explicitly overridden / independent in production` | Both | when selected | SECURITY-CRITICAL | QDRANT_API_KEY | — | keep |
| `RAG_BACKEND_TEXT_INGESTION_QDRANT_URL` | Text ingestion qdrant url | backend/text_ingestion/settings.py | `QDRANT_HTTP_URL` | Both | no | DEFAULT | QDRANT_HTTP_URL | — | standalone override |
| `RAG_BACKEND_TEXT_INGESTION_SHARED_ROOT` | Locate direct-text artifacts shared with the workers | backend/readiness.py, backend/text_ingestion/settings.py | `RAG_TEMPORAL_SHARED_ROOT` | Both | no | DEFAULT | RAG_TEMPORAL_SHARED_ROOT | — | standalone override |
| `RAG_BACKEND_URL_INGESTION_ENABLED` | Allow the backend to dispatch URL ingestion | backend/deployment.py, backend/readiness.py | `false` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_URL_RECONCILE_ENABLED` | Recover unfinished URL operations on the configured schedule | backend/main.py | `true` | Both | no | DEFAULT | — | — | keep |
| `RAG_BACKEND_URL_RECONCILE_INTERVAL_SECONDS` | Url reconcile interval seconds | backend/main.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `RAG_CONTEXT_DOCS` | Bound documents included in answer context | packages/retrieval/…/rag_retrieval/query/settings.py | `6` | Both | no | DEFAULT | — | — | keep |
| `RAG_CONTEXT_TOKENS` | Limit tokens passed to answer generation | packages/retrieval/…/rag_retrieval/query/settings.py | `MAX_CONTEXT_TOKENS_DEFAULT` | Both | no | DEFAULT | — | — | keep |
| `RAG_EXHAUSTIVE_TEXT` | Exhaustive text | packages/retrieval/…/rag_retrieval/query/fallback.py | `false` | Both | no | DEFAULT | — | — | keep |
| `RAG_FUSION_SEM_WEIGHT` | Weight semantic retrieval when combining scores | packages/retrieval/…/rag_retrieval/query/settings.py | `0.6` | Both | no | DEFAULT | — | — | keep |
| `RAG_FUSION_STR_WEIGHT` | Weight structural retrieval when combining scores | packages/retrieval/…/rag_retrieval/query/settings.py | `0.4` | Both | no | DEFAULT | — | — | keep |
| `RAG_GENERATE_ANSWER` | Generate an answer from authorized search results | packages/retrieval/…/rag_retrieval/query/settings.py, _docker_production/env/backend.env | `true` | Both | no | DEFAULT | — | — | keep |
| `RAG_GRAPH_PREVIEW_DOC_LIMIT` | Graph preview doc limit | services/hawki_indexer_worker/…/indexer_worker/indexing/summary.py | `0` | Both | no | DEFAULT | — | — | keep |
| `RAG_GRAPH_TERMS_PER_HIT` | Graph terms per hit | packages/retrieval/…/rag_retrieval/query/settings.py | `12` | Both | no | DEFAULT | — | — | keep |
| `RAG_GRAPH_TERM_LIMIT` | Graph term limit | packages/retrieval/…/rag_retrieval/query/settings.py | `30` | Both | no | DEFAULT | — | — | keep |
| `RAG_IMAGE_REPOSITORY` | Select the published runtime image repository | _docker_production/docker-compose.with-ollama-and-gpu.yml, _docker_production/docker-compose.yml | `digitalenvironments/hawki-rag` | Prod | when selected | REQUIRED | — | — | keep |
| `RAG_ITERATIVE_RETRIEVAL` | Iterative retrieval | packages/retrieval/…/rag_retrieval/query/settings.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `RAG_MIN_SCORE` | Min score | packages/retrieval/…/rag_retrieval/query/settings.py | `0.1` | Both | no | DEFAULT | — | — | keep |
| `RAG_MIN_SCORE_FALLBACK` | Min score fallback | packages/retrieval/…/rag_retrieval/query/settings.py | `0.2` | Both | no | DEFAULT | — | — | keep |
| `RAG_OLLAMA_MODELS` | Select models pulled by the production Ollama addon | _docker_production/env/ollama.env, _docker_production/ollama/ollama-entrypoint.sh | `bge-m3 llama3.1:8b llama3.2:1b qwen2.5vl:7b` | Prod | no | DEFAULT | — | — | keep |
| `RAG_RERANKER_API_KEY` | Authenticate RAG RERANKER service requests | services/hawki_reranker/…/reranker/settings.py, docker/env/reranker.env | `RERANKER_API_KEY if set` | Both | when selected | SECURITY-CRITICAL | RERANKER_API_KEY | — | keep |
| `RAG_RERANKER_HOST` | Reranker host | services/hawki_reranker/…/reranker/settings.py | `0.0.0.0` | Both | no | DEFAULT | — | — | keep |
| `RAG_RERANKER_MODEL` | Reranker model | packages/retrieval/…/rag_retrieval/adapters/reranker_factory.py, services/hawki_reranker/…/reranker/settings.py | `mixedbread-ai/mxbai-rerank-base-v1` | Both | no | DEFAULT | RERANKER_MODEL | — | keep |
| `RAG_RERANKER_PORT` | Reranker port | services/hawki_reranker/…/reranker/settings.py | `8000` | Both | no | DEFAULT | — | — | keep |
| `RAG_SCRAPER_IMAGE` | Select the optional production scraper image | _docker_production/docker-compose.scraper.yml | `digitalenvironments/hawki-rag-scraper:latest` | Prod | no | DEFAULT | — | — | keep |
| `RAG_SCRAPER_ORIGIN` | Scraper origin | _docker_production/env/website-scraper.env | `unset` | Prod | no | DEFAULT | — | — | keep |
| `RAG_SEARCH_TOP_K_CAP` | Search top k cap | packages/retrieval/…/rag_retrieval/query/settings.py | `50` | Both | no | DEFAULT | — | — | keep |
| `RAG_SEARCH_TOP_K_MULT` | Search top k mult | packages/retrieval/…/rag_retrieval/query/settings.py | `3` | Both | no | DEFAULT | — | — | keep |
| `RAG_STRUCTURAL_HOPS` | Limit graph traversal depth during retrieval | packages/retrieval/…/rag_retrieval/query/settings.py | `default_hops` | Both | no | DEFAULT | — | — | keep |
| `RAG_STRUCTURAL_LIMIT` | Bound structural retrieval results | packages/retrieval/…/rag_retrieval/query/settings.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `RAG_TEMPORAL_CONVERTER_LOG_PATH` | Temporal converter log path | packages/worker_runtime/…/worker_runtime/logging.py | `/shared/logs/converter_worker.log` | Both | no | DEFAULT | — | — | keep |
| `RAG_TEMPORAL_INDEXER_LOG_PATH` | Temporal indexer log path | packages/worker_runtime/…/worker_runtime/logging.py | `/shared/logs/indexer_worker.log` | Both | no | DEFAULT | — | — | keep |
| `RAG_TEMPORAL_SCRAPER_LOG_PATH` | Temporal scraper log path | packages/worker_runtime/…/worker_runtime/logging.py | `/shared/logs/scraper_worker.log` | Both | no | DEFAULT | — | — | keep |
| `RAG_TEMPORAL_SHARED_ROOT` | Locate durable artifacts shared by the API and workers | backend/readiness.py, backend/text_ingestion/settings.py | `/shared` | Both | no | DEFAULT | — | — | keep |
| `RAG_TEMPORAL_WORKER_LOG_PATH` | Temporal worker log path | packages/worker_runtime/…/worker_runtime/logging.py | `per-stage log path` | Both | no | DEFAULT | — | — | keep |
| `RAG_URL_SITE_PROFILE_ROOT` | Server-owned approved crawler profiles | backend/url_ingestion/settings.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `RAG_VERSION` | Select the matched release tags for production images | _docker_production/docker-compose.with-ollama-and-gpu.yml, _docker_production/docker-compose.yml | `operator-supplied release` | Prod | prod | REQUIRED | — | — | keep |
| `RAG_WORKER_CALLBACK_MAX_AGE_SECONDS` | Reject stale signed callbacks | backend/deployment.py, _docker_production/env/backend.env | `300` | Both | no | SECURITY-CRITICAL | — | — | keep |
| `RAG_WORKER_CALLBACK_RETRY_ATTEMPTS` | Bound callback retries | services/hawki_converter_worker/…/converter_worker/settings.py, services/hawki_indexer_worker/…/indexer_worker/settings.py | `3` | Both | no | DEFAULT | — | — | keep |
| `RAG_WORKER_CALLBACK_SECRET` | Sign and verify internal callbacks | backend/deployment.py, backend/main.py | `generated locally / required in production` | Both | prod | SECURITY-CRITICAL | — | — | keep |
| `RAG_WORKER_CALLBACK_TIMEOUT_SECONDS` | Bound each callback HTTP request | services/hawki_converter_worker/…/converter_worker/settings.py, services/hawki_indexer_worker/…/indexer_worker/settings.py | `10` | Both | no | DEFAULT | — | — | keep |
| `RAG_WORKER_CALLBACK_URL` | Route signed worker status events to the backend | backend/deployment.py, services/hawki_converter_worker/…/converter_worker/settings.py | `http://rag_backend/internal/pipeline/worker-events` | Both | no | DEFAULT | — | — | keep |
| `RAG_WORKFLOW_CONTROL_ENABLED` | Enable authenticated workflow control operations | backend/deployment.py, backend/main.py | `true` | Both | no | DEFAULT | — | — | keep |
| `RAG_WORKFLOW_CONTROL_URL` | Route the signed workflow control relay to the backend | backend/deployment.py, backend/readiness.py | `http://rag_backend` | Both | no | DEFAULT | — | — | keep |
| `RAG_WORKING_DIR` | Working dir | services/hawki_indexer_worker/…/indexer_worker/settings.py | `/app/rag_storage` | Both | no | DEFAULT | — | — | keep |
| `RAWKI_API_BASE_URL` | Reach the backend from an operator's API client | scripts/shared/local_api_client.py | `unset` | Both | when selected | REQUIRED | — | — | keep |
| `RAWKI_API_TOKEN_FILE` | Read an operator-provided short-lived service token | scripts/shared/local_api_client.py | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `RAWKI_LOCAL_DATABASE_BOOTSTRAP` | Guard the local administrator operation | scripts/setup/bootstrap_local_database.py | `true only in explicit local bootstrap` | Local | no | SECURITY-CRITICAL | — | — | keep |
| `RAWKI_LOCAL_ORPHAN_ARCHIVE` | Authorize explicit archival of the documented historical orphan | scripts/maintenance/archive_historical_orphan.py | `off` | Local | no | SECURITY-CRITICAL | — | yes | keep |
| `RERANKER_API_DIALECT` | Select the wire format for the HTTP reranker | packages/retrieval/…/rag_retrieval/adapters/external_reranker.py, _docker_production/env/backend.env | `hawki-cohere-v1` | Both | no | DEFAULT | — | — | keep |
| `RERANKER_API_KEY` | Authenticate RERANKER service requests | packages/retrieval/…/rag_retrieval/adapters/external_reranker.py, services/hawki_reranker/…/reranker/settings.py | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |
| `RERANKER_API_URL` | Reranker api url | packages/retrieval/…/rag_retrieval/adapters/external_reranker.py, _docker_production/env/backend.env | `http://rag_reranker/v1/rerank` | Both | no | DEFAULT | — | — | keep |
| `RERANKER_FALLBACK_MODEL` | Select a fallback reranking model | packages/retrieval/…/rag_retrieval/adapters/reranker_factory.py | `unset` | Both | no | DEFAULT | — | — | keep |
| `RERANKER_MODEL` | Reranker model | packages/retrieval/…/rag_retrieval/adapters/external_reranker.py, packages/retrieval/…/rag_retrieval/adapters/reranker_factory.py | `mixedbread-ai/mxbai-rerank-base-v1` | Both | no | DEFAULT | — | — | keep |
| `RERANKER_PROVIDER` | Choose the scoring implementation for external reranking | backend/readiness.py, packages/retrieval/…/rag_retrieval/adapters/reranker_factory.py | `cohere` | Both | no | DEFAULT | — | — | keep |
| `SKIP_DB_CREATE` | Control database creation by the Temporal image | Temporal image | `false` | Prod | no | DEFAULT | — | — | keep |
| `SKIP_SCHEMA_SETUP` | Control Temporal's own schema bootstrap | Temporal image | `false` | Prod | no | DEFAULT | — | — | keep |
| `SSL_CERT_FILE` | HTTPS trust bundle for the local issuer | Python/OpenSSL HTTPS trust loader, backend/settings.py | `/opt/rawki-trust/ca-bundle.pem locally` | Local | no | SECURITY-CRITICAL | — | — | keep |
| `TEMPORAL_ADDRESS` | Connect application clients and workers to Temporal | packages/worker_runtime/…/worker_runtime/settings.py, packages/workflow_control/…/workflow_control/settings.py | `temporal:7233` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_INGEST_WORKFLOW_TYPE` | Temporal ingest workflow type | packages/workflow_control/…/workflow_control/settings.py | `IngestSourceWorkflow` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_NAMESPACE` | Isolate workflows within their Temporal namespace | packages/worker_runtime/…/worker_runtime/settings.py, packages/workflow_control/…/workflow_control/settings.py | `default` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_RAG_ACTIVITY_WORKER_THREADS` | Limit activity execution threads per worker | packages/worker_runtime/…/worker_runtime/settings.py, services/hawki_converter_worker/…/converter_worker/settings.py | `4 (worker default)` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_RAG_CONVERTER_TASK_QUEUE` | Route converter tasks to the matching worker | backend/workflow_control/service.py, services/hawki_converter_worker/…/converter_worker/settings.py | `rawki-local-converter / rawki-python-converter` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_RAG_EXTERNAL_POLL_INTERVAL_SECONDS` | Temporal rag external poll interval seconds | services/hawki_converter_worker/…/converter_worker/settings.py, services/hawki_scraper_worker/…/scraper_worker/settings.py | `5` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_RAG_EXTERNAL_POLL_TIMEOUT_SECONDS` | Temporal rag external poll timeout seconds | services/hawki_converter_worker/…/converter_worker/settings.py, services/hawki_scraper_worker/…/scraper_worker/settings.py | `43200` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_RAG_HTTP_RETRY_ATTEMPTS` | Temporal rag http retry attempts | services/hawki_converter_worker/…/converter_worker/settings.py, services/hawki_scraper_worker/…/scraper_worker/settings.py | `3` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_RAG_HTTP_TIMEOUT_SECONDS` | Temporal rag http timeout seconds | services/hawki_converter_worker/…/converter_worker/settings.py, services/hawki_scraper_worker/…/scraper_worker/settings.py | `1800` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_RAG_INDEXER_TASK_QUEUE` | Route indexer tasks to the matching worker | backend/workflow_control/service.py, services/hawki_indexer_worker/…/indexer_worker/settings.py | `rawki-local-indexer / rawki-python-indexer` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_RAG_INGESTION_TASK_QUEUE` | Support the older indexer queue name | backend/workflow_control/service.py, services/hawki_indexer_worker/…/indexer_worker/settings.py | `same queue as indexer in Compose` | Both | no | DEFAULT | TEMPORAL_RAG_INDEXER_TASK_QUEUE | yes | keep |
| `TEMPORAL_RAG_SCRAPER_TASK_QUEUE` | Route scraper tasks to the matching worker | backend/workflow_control/service.py, packages/workflow_control/…/workflow_control/settings.py | `rawki-local-scraper / rawki-python-scraper` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_RAG_WORKFLOW_TASK_QUEUE` | Route workflow tasks to the matching worker | backend/workflow_control/service.py, packages/workflow_control/…/workflow_control/settings.py | `rawki-local-workflow / rawki-python-workflow` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_WORKFLOW_EXECUTION_TIMEOUT` | Bound a workflow execution including retries | packages/workflow_control/…/workflow_control/settings.py | `172800` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_WORKFLOW_RUN_TIMEOUT` | Bound one Temporal workflow run | packages/workflow_control/…/workflow_control/settings.py | `86400` | Both | no | DEFAULT | — | — | keep |
| `TEMPORAL_WORKFLOW_TASK_TIMEOUT` | Bound one Temporal workflow task | packages/workflow_control/…/workflow_control/settings.py | `30` | Both | no | DEFAULT | — | — | keep |
| `TOGETHERAI_API_KEY` | Authenticate direct Together AI SDK reranking | LiteLLM provider SDK, _docker_production/env/backend.env | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | provider only |
| `TZ` | Tz | Python/NGINX runtime, _docker_production/env/identity.env | `Europe/Berlin` | Both | no | DEFAULT | — | — | keep |
| `VISIBILITY_DBNAME` | Temporal visibility database | Temporal image | `temporal_visibility (Temporal image)` | Prod | no | DEFAULT | — | — | keep |
| `VOYAGE_API_KEY` | Authenticate VOYAGE service requests | Model SDK | `unset` | Both | when selected | SECURITY-CRITICAL | — | — | keep |

## Make and build tooling

27 distinct names.

| Name | Purpose | Consumer | Default | Scope | Manual | Classification | Related setting | Historical | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `BASE_COMPOSE_FILE` | Base compose file | Makefile | `docker-compose.yml` | Make | no | DEFAULT | — | — | keep |
| `BUILD_STACK` | Build local runtime images before startup | Makefile | `1` | Make | no | DEFAULT | — | — | keep |
| `COMPOSE_BIN` | Compose bin | Makefile | `docker compose` | Make | no | DEFAULT | — | — | keep |
| `COMPOSE_FILE_LIST` | Select the ordered Compose files for Make-managed commands | Makefile | `selected overlays` | Make | no | DEFAULT | COMPOSE_FILE | — | keep |
| `COMPOSE_FILE_SEP` | Compose file sep | Makefile | `:` | Make | no | DEFAULT | — | — | keep |
| `COMPOSE_PARALLEL_LIMIT` | Compose parallel limit | Compose CLI, Makefile | `1` | Make | no | DEFAULT | — | — | keep |
| `COMPOSE_PROFILES` | Compose profiles | Compose CLI, Makefile | `none` | Make | no | DEFAULT | — | — | keep |
| `CORE_PROFILES_BASE` | Core profiles base | Makefile | `unset` | Make | no | DEFAULT | — | — | keep |
| `DOCKER_DEFAULT_PLATFORM` | Clear inherited platform on Darwin before invoking Compose | Makefile, Docker CLI | `cleared on Darwin` | Make | no | AUTOMATIC | — | — | keep |
| `ENV_FILE` | Select the local Compose project environment | Makefile | `.env if present, else .env.example` | Make | no | DEFAULT | — | — | keep |
| `EXTERNAL_MODELS_COMPOSE` | External models compose | Makefile | `docker-compose.external-models.yml` | Make | no | DEFAULT | — | — | keep |
| `FILE_CONVERTER_CONTAINER` | Locate the optional file converter for local networking | Makefile | `hawki-toolkit-file-converter-file-converter-1` | Make | no | DEFAULT | — | — | keep |
| `FILE_CONVERTER_DIR` | File converter dir | Makefile | `../hawki-toolkit-file-converter` | Make | no | DEFAULT | — | — | keep |
| `FILE_CONVERTER_PROJECT` | File converter project | Makefile | `hawki-toolkit-file-converter` | Make | no | DEFAULT | — | — | keep |
| `GPU_OVERRIDE_COMPOSE` | Gpu override compose | Makefile | `docker-compose-gpu-override.yml` | Make | no | DEFAULT | — | — | keep |
| `KEEP_OLLAMA_MODELS` | Retain downloaded models during an explicit teardown | Makefile | `0` | Make | no | DEFAULT | — | — | keep |
| `LOCAL_OVERRIDE_COMPOSE` | Local override compose | Makefile | `docker-compose.local.yml` | Make | no | DEFAULT | — | — | keep |
| `OLLAMA_CONTAINER` | Ollama container | Makefile | `hawki_ollama` | Make | no | DEFAULT | — | — | keep |
| `PYTEST_DISABLE_PLUGIN_AUTOLOAD` | Pytest disable plugin autoload | Makefile | `1 (RAG tests)` | Make | no | DEFAULT | — | — | keep |
| `PYTHON_RERANKER_ENV` | Isolate the reranker dependency environment | Makefile | `.venv-reranker` | Make | no | DEFAULT | — | — | keep |
| `PYTHON_TORCH_EXTRA` | Python torch extra | Makefile | `unset` | Make | no | DEFAULT | — | — | keep |
| `PYTHON_UV_CACHE` | Locate the uv cache for Make-managed Python tasks | Makefile | `/tmp/rawki-uv-cache` | Make | no | DEFAULT | — | — | keep |
| `TEARDOWN_DATA_VOLUMES` | Teardown data volumes | Makefile | `hawki-rag_hawki_postgres_data hawki-rag_qdrant_data hawki-rag_neo4j_data rawki_shared_storage` | Make | no | DEFAULT | — | — | keep |
| `USE_OLLAMA_GPU` | Request CPU, GPU or automatic device selection | Makefile | `auto` | Make | no | DEFAULT | — | — | keep |
| `UV_CACHE_DIR` | Uv cache dir | Makefile | `PYTHON_UV_CACHE` | Make | no | DEFAULT | — | — | keep |
| `UV_PROJECT_ENVIRONMENT` | Uv project environment | Makefile | `selected uv environment` | Make | no | DEFAULT | — | — | keep |
| `WITH_OLLAMA` | Start and pull bundled models | Makefile | `1` | Make | no | DEFAULT | — | — | keep |

## Image build and process settings

28 distinct names.

| Name | Purpose | Consumer | Default | Scope | Manual | Classification | Related setting | Historical | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `CGO_ENABLED` | Cgo enabled | docker/ollama.Dockerfile | `1` | Image | no | AUTOMATIC | — | — | keep |
| `CUDA_DOCKER_ARCH` | Cuda docker arch | docker/ollama.Dockerfile | `89` | Image | no | AUTOMATIC | — | — | keep |
| `DEBIAN_FRONTEND` | Debian frontend | docker/ollama.Dockerfile | `noninteractive` | Image | no | AUTOMATIC | — | — | keep |
| `GGML_CUDA` | Ggml cuda | docker/ollama.Dockerfile | `1` | Image | no | AUTOMATIC | — | — | keep |
| `GO_VERSION` | Go version | docker/ollama.Dockerfile | `1.24.1` | Image | no | AUTOMATIC | — | — | keep |
| `GUNICORN_WORKERS` | Gunicorn workers | python_backend/Dockerfile, python_rag/Dockerfile | `1` | Image | no | AUTOMATIC | — | — | keep |
| `GUNICORN_WORKER_CLASS` | Gunicorn worker class | python_backend/Dockerfile, python_rag/Dockerfile | `uvicorn.workers.UvicornWorker` | Image | no | AUTOMATIC | — | — | keep |
| `HF_HOME` | Hf home | python_rag/Dockerfile | `/home/rawki/.cache/huggingface` | Image | no | AUTOMATIC | — | — | keep |
| `HOME` | Home | python_backend/Dockerfile, python_rag/Dockerfile | `/home/rawki` | Image | no | AUTOMATIC | — | — | keep |
| `OLLAMA_ARM_CPU_ARCH` | Ollama arm cpu arch | docker/ollama.Dockerfile | `armv8.6-a` | Image | no | AUTOMATIC | — | — | keep |
| `OLLAMA_GIT_REF` | Ollama git ref | docker/ollama.Dockerfile | `main` | Image | no | AUTOMATIC | — | — | keep |
| `OLLAMA_HOST` | Ollama host | docker/ollama.Dockerfile | `0.0.0.0:11434` | Image | no | AUTOMATIC | — | — | keep |
| `PATH` | Path | docker/ollama.Dockerfile | `/usr/local/go/bin:$PATH` | Image | no | AUTOMATIC | — | — | keep |
| `PYTHONDONTWRITEBYTECODE` | Pythondontwritebytecode | python_backend/Dockerfile, python_rag/Dockerfile | `1` | Image | no | AUTOMATIC | — | — | keep |
| `PYTHONUNBUFFERED` | Pythonunbuffered | python_backend/Dockerfile, python_rag/Dockerfile | `1` | Image | no | AUTOMATIC | — | — | keep |
| `PYTHON_APP_MODULE` | Python app module | python_backend/Dockerfile, python_rag/Dockerfile | `target-specific ASGI entry point` | Image | no | AUTOMATIC | — | — | keep |
| `PYTHON_NGINX_IMAGE` | Python nginx image | python_backend/Dockerfile, python_rag/Dockerfile | `pinned Python/NGINX digest` | Image | no | AUTOMATIC | — | — | keep |
| `PYTHON_WORKER_COMMAND` | Python worker command | python_rag/Dockerfile | `worker-specific python -m entry point` | Image | no | AUTOMATIC | — | — | keep |
| `PYTHON_WORKER_PROCESS_COUNT` | Python worker process count | python_rag/Dockerfile | `1` | Image | no | AUTOMATIC | — | — | keep |
| `PYTHON_WORKER_STOP_WAIT_SECS` | Python worker stop wait secs | python_rag/Dockerfile | `10` | Image | no | AUTOMATIC | — | — | keep |
| `RAG_BACKEND_RERANKER_EXTRA` | Reranker extra | docker-compose.yml, python_backend/Dockerfile | `empty` | Image | no | AUTOMATIC | — | — | keep |
| `TARGETARCH` | Targetarch | docker/ollama.Dockerfile | `BuildKit target architecture` | Image | no | AUTOMATIC | — | — | keep |
| `TORCH_HOME` | Torch home | python_rag/Dockerfile | `/home/rawki/.cache/torch` | Image | no | AUTOMATIC | — | — | keep |
| `TORCH_VARIANT` | Torch variant | python_rag/Dockerfile | `cpu` | Image | no | AUTOMATIC | — | — | keep |
| `UV_LINK_MODE` | Uv link mode | python_backend/Dockerfile, python_rag/Dockerfile | `copy` | Image | no | AUTOMATIC | — | — | keep |
| `UV_NO_PROGRESS` | Uv no progress | python_backend/Dockerfile, python_rag/Dockerfile | `1` | Image | no | AUTOMATIC | — | — | keep |
| `UV_PYTHON` | Uv python | python_backend/Dockerfile, python_rag/Dockerfile | `/usr/local/bin/python3.13` | Image | no | AUTOMATIC | — | — | keep |
| `UV_PYTHON_DOWNLOADS` | Uv python downloads | python_backend/Dockerfile, python_rag/Dockerfile | `never` | Image | no | AUTOMATIC | — | — | keep |

## Integration test inputs

36 distinct names.

| Name | Purpose | Consumer | Default | Scope | Manual | Classification | Related setting | Historical | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `RAG_BACKEND_DB_TESTING` | Unlock disposable PostgreSQL integration tests together with a test DSN | python_backend/tests/persistence/guard.py, python_backend/tests/persistence/test_guard.py | `off` | Tests | when selected | SECURITY-CRITICAL | — | — | keep |
| `RAG_EPOCH10_TEST_DSN` | Select a disposable PostgreSQL database for this integration suite | python_backend/tests/managed_documents/test_postgres.py | `unset` | Tests | when selected | DEFAULT | — | — | keep |
| `RAG_EPOCH11_TEMPORAL_ADDRESS` | Epoch11 temporal address | python_backend/tests/url_ingestion/test_temporal_dispatch_recovery.py, python_backend/tests/url_ingestion/test_temporal_terminal_acknowledgement.py | `unset` | Tests | no | DEFAULT | — | — | keep |
| `RAG_EPOCH11_TEMPORAL_NAMESPACE` | Epoch11 temporal namespace | python_backend/tests/url_ingestion/test_temporal_dispatch_recovery.py | `default` | Tests | no | DEFAULT | — | — | keep |
| `RAG_EPOCH11_TEST_DSN` | Select a disposable PostgreSQL database for this integration suite | python_backend/tests/url_ingestion/test_postgres.py | `unset` | Tests | when selected | DEFAULT | — | — | keep |
| `RAG_EPOCH14_NEO4J_URI` | Epoch14 neo4j uri | python_backend/tests/ops/test_live.py | `unset` | Tests | no | DEFAULT | — | — | keep |
| `RAG_EPOCH14_QDRANT_URL` | Epoch14 qdrant url | python_backend/tests/ops/test_live.py | `unset` | Tests | no | DEFAULT | — | — | keep |
| `RAG_EPOCH14_TEST_DSN` | Select a disposable PostgreSQL database for this integration suite | python_backend/tests/ops/test_postgres.py | `unset` | Tests | when selected | DEFAULT | — | — | keep |
| `RAG_EPOCH15C_PG_CONTAINER` | Epoch15c pg container | python_backend/tests/test_postgres_readiness_privileges.py | `unset` | Tests | no | DEFAULT | — | — | keep |
| `RAG_EPOCH9_LIVE` | Epoch9 live | python_backend/tests/text_ingestion/test_live_writer_fence.py | `unset` | Tests | when selected | DEFAULT | — | — | keep |
| `RAG_EPOCH9_TEST_DSN` | Select a disposable PostgreSQL database for this integration suite | python_backend/tests/text_ingestion/test_postgres.py | `unset` | Tests | when selected | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_BACKEND_URL` | Integration backend url | python_rag/tests/end_to_end/integration/test_direct_text_ingestion.py, python_rag/tests/end_to_end/test_direct_text_contract.py | `http://127.0.0.1:8080` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_INGEST_TIMEOUT` | Bound time spent on rawki integration ingest requests | python_rag/tests/end_to_end/integration/test_direct_text_ingestion.py | `300` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_LITELLM_API_URL` | Integration litellm api url | packages/model_providers/tests/integration/conftest.py | `LITELLM_API_URL` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_MODEL_TIMEOUT` | Bound time spent on rawki integration model requests | packages/model_providers/tests/integration/test_litellm.py, packages/model_providers/tests/integration/test_ollama.py | `120` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_NEO4J_URI` | Integration neo4j uri | packages/graph_store/tests/integration/conftest.py | `unset` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_OLLAMA_API_URL` | Integration ollama api url | packages/model_providers/tests/integration/conftest.py | `OLLAMA_API_URL` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_PROBE_TIMEOUT` | Bound time spent on rawki integration probe requests | packages/graph_store/tests/integration/conftest.py, packages/model_providers/tests/integration/conftest.py | `1.5` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_QDRANT_COLLECTION` | Integration qdrant collection | python_rag/tests/end_to_end/integration/test_direct_text_ingestion.py, python_rag/tests/end_to_end/test_direct_text_contract.py | `unset` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_QDRANT_URL` | Integration qdrant url | packages/retrieval/tests/integration/conftest.py, python_rag/tests/end_to_end/integration/test_direct_text_ingestion.py | `http://127.0.0.1:6333` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_REQUIRED` | Integration required | packages/graph_store/tests/integration/conftest.py, packages/model_providers/tests/integration/conftest.py | `unset` | Tests | when selected | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_SERVICE_TOKEN` | Integration service token | python_rag/tests/end_to_end/integration/test_direct_text_ingestion.py, python_rag/tests/end_to_end/test_direct_text_contract.py | `unset` | Tests | when selected | SECURITY-CRITICAL | — | — | keep |
| `RAWKI_INTEGRATION_TEMPORAL_ADDRESS` | Integration temporal address | python_rag/tests/end_to_end/integration/test_temporal_ingestion.py | `unset` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_INTEGRATION_TEXT_INGEST_DATASET_ID` | Integration text ingest dataset id | python_rag/tests/end_to_end/integration/test_direct_text_ingestion.py, python_rag/tests/end_to_end/test_direct_text_contract.py | `unset` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_LOCAL_RERANKER_SMOKE` | Local reranker smoke | packages/reranking/tests/integration/test_local_reranker_smoke.py | `unset` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_MANAGED_DELETION_LIVE` | Managed deletion live | services/hawki_indexer_worker/tests/integration/test_managed_deletion_live.py, services/hawki_indexer_worker/tests/integration/test_managed_writer_live.py | `unset` | Tests | when selected | DEFAULT | — | — | keep |
| `RAWKI_MANAGED_TEST_DISPOSABLE` | Managed test disposable | services/hawki_indexer_worker/tests/integration/test_managed_deletion_live.py | `1` | Tests | when selected | SECURITY-CRITICAL | — | — | keep |
| `RAWKI_MANAGED_TEST_NEO4J_DATABASE` | Managed test neo4j database | services/hawki_indexer_worker/tests/integration/test_managed_deletion_live.py | `neo4j` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_MANAGED_TEST_NEO4J_PASSWORD` | Managed test neo4j password | services/hawki_indexer_worker/tests/integration/test_managed_deletion_live.py | `test-password` | Tests | no | SECURITY-CRITICAL | — | — | keep |
| `RAWKI_MANAGED_TEST_NEO4J_URI` | Managed test neo4j uri | services/hawki_indexer_worker/tests/integration/test_managed_deletion_live.py | `bolt://127.0.0.1:17687` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_MANAGED_TEST_NEO4J_USER` | Managed test neo4j user | services/hawki_indexer_worker/tests/integration/test_managed_deletion_live.py | `neo4j` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_MANAGED_TEST_QDRANT_API_KEY` | Authenticate RAWKI MANAGED TEST QDRANT service requests | services/hawki_indexer_worker/tests/integration/test_managed_deletion_live.py | `unset` | Tests | when selected | SECURITY-CRITICAL | — | — | keep |
| `RAWKI_MANAGED_TEST_QDRANT_URL` | Managed test qdrant url | services/hawki_indexer_worker/tests/integration/test_managed_deletion_live.py | `http://127.0.0.1:16333` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_MANAGED_TEST_TEMPORAL_ADDRESS` | Managed test temporal address | services/hawki_indexer_worker/tests/integration/test_managed_deletion_live.py | `127.0.0.1:17233` | Tests | no | DEFAULT | — | — | keep |
| `RAWKI_MANAGED_TEST_TEMPORAL_NAMESPACE` | Managed test temporal namespace | services/hawki_indexer_worker/tests/integration/test_managed_deletion_live.py | `default` | Tests | no | DEFAULT | — | — | keep |
| `RUN_MINERU_MODEL_TESTS` | Run mineru model tests | services/hawki_indexer_worker/tests/integration/test_mineru_pipeline.py | `unset` | Tests | no | DEFAULT | — | — | keep |

## Retired configuration

The following spellings had no effective RAWKI runtime behavior. Remove them from operator files during routine cleanup. No values are translated.

| Area | Retired names |
| --- | --- |
| Storage and monitoring | `RAG_PIPELINE_ROOT`, `RAG_CRAWLED_DATA_ROOT`, `DEFAULT_CRAWLED_ROOT`, `RAG_RAGANYTHING_LOG_PATH`, `PIPELINE_SHARED_STORAGE_UID`, `SCRAPE_STORAGE_PATH`, `SHARED_STORAGE_ROOT`, `RAG_MONITOR_RETENTION_DAYS` |
| Conversion | `FILE_CONVERTER_URL`, `FILE_CONVERTER_INTEGRATION_URL`, `FILE_CONVERTER_HEALTH_URL`, `FILE_CONVERTER_RETRIES` |
| Temporal | `TEMPORAL_CLIENT_IDENTITY`, `TEMPORAL_RAG_DAILY_CRON`, `TEMPORAL_RAG_WEEKLY_CRON`, `TEMPORAL_RAG_MONTHLY_CRON`, `RAG_TEMPORAL_ENABLED` |
| Graph | `RAG_INGEST_GRAPH`, `GRAPH_ENGINE`, `GRAPH_STRIP_PIPES`, `GRAPH_DISABLE_GLEANING`, `GRAPH_PROMPT_MAX_EXAMPLES`, `GRAPH_OLLAMA_RAG_MODEL`, `GRAPH_OLLAMA_VISION_MODEL`, `KG_MAX_GLEANING`, `KG_LANGUAGE`, `KG_ENTITY_TYPES` |
| Models and retrieval | `OLLAMA_CHAT_MODELS`, `OLLAMA_EMBED_MODELS`, `OLLAMA_VISION_MODELS`, `OLLAMA_NUM_GPU`, `OLLAMA_GPU_LAYERS`, `QDRANT_DISTANCE`, `QUERY_MODE`, `RERANKER_MODE`, `RERANKER_MIX_MODE`, `RERANKER_MIX_WEIGHT` |
| Startup | `STARTUP_CHECKS_ENABLED`, `STARTUP_CHECK_ATTEMPTS`, `STARTUP_CHECK_BACKOFF_SECONDS`, `STARTUP_CHECK_TIMEOUT_SECONDS` |
| Former integrations | `WEB_SEARCH_PROVIDER`, `BRAVE_SEARCH_API_KEY`, `TAVILY_SEARCH_API_KEY`, `CRAWL4AI_API_TOKEN`, `MEMCACHED_HOST`, `AWS_BUCKET`, `AWS_USE_PATH_STYLE_ENDPOINT` |

Use `ENV_FILE` with Make to select the project file. The former `RAG_COMPOSE_ENV_FILE` selector is retired. The Ollama provider still rejects `OLLAMA_BASE_URL` and reports the supported `OLLAMA_API_URL` spelling.
