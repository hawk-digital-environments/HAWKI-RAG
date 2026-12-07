# RAWKI scripts

These scripts support local development, external crawler imports and
operational checks. Paths below are relative to the repository root.
Script dependencies come from the existing Python environments.

## Layout

| Directory | Scripts and configuration |
| --- | --- |
| [crawler](crawler/) | `run_crawler.py` runs or resumes a CustomCrawler job and can import its completed Markdown into RAWKI. `crawler_contract.py` implements the crawler HTTP and saved-file contract. Set `EXTERNAL_SCRAPER_URL` (or `CUSTOM_CRAWLER_URL`) and, for imports, the RAWKI API URL and service JWT file. |
| [setup](setup/) | `make up` calls `provision_local_api.py` to prepare local credentials and `bootstrap_local_database.py` to initialize an empty PostgreSQL database or verify an existing schema and runtime login. |
| [deployment](deployment/) | `check_readiness.py --live` checks backend and worker configuration, callback agreement, and indexer access to Qdrant. `gpu_guard.sh` is the development Compose entry point for Ollama. It uses `GPU_MIN_FREE_MB` when `nvidia-smi` is available. |
| [maintenance](maintenance/) | `archive_historical_orphan.py` records evidence for a specific historical orphan. It reads JSON from standard input and requires the one-off `docker/compose/maintenance.yml` overlay with PostgreSQL, Temporal and shared storage access. |
| [diagnostics](diagnostics/) | `audit_local_graph.py` checks graph smoke-test cleanup. Run it in the local backend environment with database, Qdrant, Neo4j, Temporal and shared storage access. It reads the smoke report from standard input. |
| [testing](testing/) | `smoke_local_graph.py` exercises graph ingestion and retrieval. `benchmark_local_ingestion.py` times ingestion and `benchmark_local_pdf_queue.py` compares PDF queue behavior. These tools use an authorized RAWKI service JWT and create disposable datasets. Run the PDF queue benchmark from the repository root so its Docker Compose calls use the local stack. `benchmark_temporal_history.py` reads explicit workflow IDs from standard input and is invoked in the backend container by the PDF queue benchmark. |
| [shared](shared/) | `local_api_client.py` acquires local service tokens on demand and reuses them in memory for crawler imports, smoke tests, and benchmarks. Managed clients can supply `RAWKI_API_BASE_URL` and `RAWKI_API_TOKEN_FILE`. |

## Run a script

```sh
python scripts/crawler/run_crawler.py --help
python scripts/crawler/run_crawler.py --list-profiles
python_backend/.venv/bin/python scripts/testing/benchmark_local_ingestion.py --help
python_backend/.venv/bin/python scripts/testing/benchmark_local_pdf_queue.py --help
```

See the [crawler operator guide](../_documentation/Operations/external_crawler_import.md)
for HAWK task selection, service grants and job resume. See the [local runtime
guide](../_documentation/Operations/python_runtime.md) for provisioning,
bootstrap, local API access and historical preservation rules.
