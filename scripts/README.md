# RAWKI scripts

These scripts support local development, external crawler imports and
operational checks. Paths below are relative to the repository root.
Script dependencies come from the existing Python environments.

## Layout

| Directory | Scripts and configuration |
| --- | --- |
| [crawler](crawler/) | `run_crawler.py` runs or resumes a CustomCrawler job and can import its completed Markdown into RAWKI. `crawler_contract.py` implements the crawler HTTP and saved-file contract. Set `EXTERNAL_SCRAPER_URL` (or `CUSTOM_CRAWLER_URL`) and, for imports, the RAWKI API URL and service JWT file. |
| [setup](setup/) | `provision_local_api.py` provisions local issuer material and backend settings using the local Docker context and Compose environment. `bootstrap_local_database.py` handles local PostgreSQL role and schema setup from the backend container with the checkout mounted. |
| [deployment](deployment/) | `gpu_guard.sh` is the development Compose entry point for Ollama. It uses `GPU_MIN_FREE_MB` when `nvidia-smi` is available. |
| [maintenance](maintenance/) | `archive_historical_orphan.py` records evidence for a specific historical orphan. It reads JSON from standard input and requires the guarded local backend environment with PostgreSQL, Temporal and shared storage access. |
| [diagnostics](diagnostics/) | `audit_local_graph.py` checks graph smoke-test cleanup. Run it in the local backend environment with database, Qdrant, Neo4j, Temporal and shared storage access. It reads the smoke report from standard input. |
| [testing](testing/) | `smoke_local_graph.py` exercises graph ingestion and retrieval. `benchmark_local_ingestion.py` times ingestion and `benchmark_local_pdf_queue.py` compares PDF queue behavior. These tools use an authorized RAWKI service JWT and create disposable datasets. Run the PDF queue benchmark from the repository root so its Docker Compose calls use the local stack. `benchmark_temporal_history.py` reads explicit workflow IDs from standard input and is invoked in the backend container by the PDF queue benchmark. |
| [shared](shared/) | `local_api_client.py` loads `RAWKI_API_BASE_URL` and `RAWKI_API_TOKEN_FILE` for crawler imports and the API smoke and benchmark scripts. It has no command-line entry point. |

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
