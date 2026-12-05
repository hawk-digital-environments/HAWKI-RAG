# Import a CustomCrawler task

Run `scripts/crawler/run_crawler.py` from a trusted Python 3.11+ client on Linux or
macOS with network access to CustomCrawler and RAWKI. CustomCrawler owns the
profile, task, browser, discovery rules and output. The client sends each
selected Markdown page to RAWKI's private document API. The converter and
indexer process it as a vector-only managed upload. [Document API](../Reference/direct_text_ingestion.md)

## Connect the client

Export the following variables in the shell that runs the script.

| Variable | Value |
| --- | --- |
| `EXTERNAL_SCRAPER_URL` | Crawler base URL serving both the control API and JSON catalog. `CUSTOM_CRAWLER_URL` is the fallback. |
| `EXTERNAL_SCRAPER_TOKEN` | Optional bearer for a trusted crawler gateway. The verified local crawler accepts anonymous requests. |
| `RAWKI_API_BASE_URL` | Defaults to the local host endpoint `http://127.0.0.1:18080/v1`. For a managed deployment, use its reachable private HTTP(S) URL ending in `/v1`. |
| `RAWKI_API_TOKEN_FILE` | For managed deployments, a private JWT file for a service with `rag:ingest`, `rag:query` and existing grants for the destination dataset. |
| `RAG_BACKEND_AUTH_TENANT_CLAIM` | Match the verifier if its tenant claim differs from `tenant_id`. |
| `RAG_TEMPORAL_SHARED_ROOT` | For jobs started outside this CLI, a read-only mount of the crawler's actual shared volume including its historical reservation archive. |

The local crawler publishes port 8041. A client on the host can use
`export EXTERNAL_SCRAPER_URL=http://127.0.0.1:8041`. The client sends each service
its own credentials and rejects HTTP redirects. Local imports automatically
request a JWT for the provisioned management client with only ingest and query
scopes, then reuse it in memory for the rest of the run. Existing grants for
that client are required.
[Local API access](python_runtime.md#client-access)

For managed deployments, use the deployment's credential tooling to replace
the JWT file atomically under the same tenant and client. The CLI rereads it
for every RAWKI request. Keep the file outside Git with mode 0600.

Preflight checks the existing ingest grant through a tokenless
`ingest-grants/self` replay and confirms query visibility for document lookup.
For a new dataset without a query-visible collection, a non-management service
token can replay its existing query grant. The caller must provision grants.

## Select and run

The Docker-served JSON catalog is `GET /ui/api/profiles` and
`GET /ui/api/tasks`. The profile ID is the profile filename stem. The CLI
also accepts an exact display name. Each saved task has an ID, a name and a
`profileId`. Schedules belong to the crawler. With multiple saved tasks, the
CLI lists the choices. Without a saved task it uses the crawler's available
manual profile task. Example templates are listed but cannot be executed.

```sh
cd scripts/crawler
python run_crawler.py --list-profiles
python run_crawler.py --profile hawk --task 'Arians Task' --crawl-only --dry-run
python run_crawler.py --profile hawk --task 'Arians Task' --dataset-id "${DATASET_ID:?set the authorized dataset ID}" \
  --exclude-seed --max-import-pages 10 --require-pages 10 --wait
```

For a crawl without a destination dataset, run this from `scripts/crawler/`.

```sh
python run_crawler.py --profile hawk --task 'Arians Task' --crawl-only
```

The live HAWK catalog also contains `HAWKI FULL`. The verified ID of
`Arians Task` is `hawk-1780413064471`. Add `--dry-run` to the dataset command
to check destination access before starting work.

CustomCrawler has no execute-by-task-ID endpoint. The client sends one
`POST /crawl` with the selected container profile path, the configured
starting host or sitemap and the crawl settings. The crawler reads site
extraction rules from its own profile. The API accepts one starting URL.
The HAWK profile's crawl limit is 20. The import cap applies after filtering
and cannot increase the number discovered.

## Import or resume a job

From the repository root, use the job ID printed before submission.

```sh
python scripts/crawler/run_crawler.py --job-id "${JOB_ID:?set the crawler job ID}" \
  --dataset-id "${DATASET_ID:?set the authorized dataset ID}" --wait
```

The private journal in `.local-runtime/crawler-imports/` binds the job to its
endpoint, profile scope, destination, selection options and page receipts.
Keep it across runs. Supply import options on the first import of a crawl-only
job. Subsequent resumes inherit them. The journal pins the crawler's observed
start and completion times, including for crawl-only runs. The journal stores hashes and identifiers.
Downloaded text lives in a temporary file until page submission finishes.

A submission timeout leaves the pre-recorded job ID available for investigation.
Resume polls `GET /status/{job_id}`. Only `completed` with a completion time
permits import. Paused, failed, cancelled, missing and unrecognized states
stop the run. The crawler can lose its in-memory registry on restart.
A surviving manifest alone cannot establish completion. The default polling
deadline is one hour per crawl or RAWKI task. Set `--timeout` in seconds.

For a job started by another client, supply `--profile` as its import scope.
A crawler UI job ID of the form `profile_timestamp` can supply that scope.
The API has no independently verifiable task receipt for these jobs. Their
document metadata omits the original task and profile. Unrecorded imports
require a readable historical reservation registry and a matching job
directory on the shared mount. Reserved jobs and symbolic links are refused.

To import an externally started, completed job with the HAWK scope, run this
from the repository root with the shared volume mounted. The CLI checks the
archived job IDs and the per-job reservation before reading its files.

```sh
python scripts/crawler/run_crawler.py --profile hawk --job-id "${JOB_ID:?set the existing job ID}" \
  --dataset-id "${DATASET_ID:?set the authorized dataset ID}" --wait
```

## Page selection and document identity

The client downloads `/jobs/{job_id}/files/completed_urls.json`. Its
`job_id`, `total_completed` and `records` describe the saved pages. Only
successful extractions with in-scope original and final URLs are eligible.
The optional seed filter also excludes its redirect target. The client
deduplicates URLs and identical Markdown within the selection, validates
the job-relative hashed `pages/…/content.md` paths and verifies SHA-256,
UTF-8, nonblank content and size before submitting any document.
Canonical link tags do not establish redirects. The crawler and its network
operator own DNS, connection, redirect and browser subrequest enforcement.

The destination dataset and normalized final URL determine the stable
`external_document_id` filename stem and initial create key. RAWKI assigns
the actual managed document ID. Authorized document lookup checks the URL,
dataset and filename. An existing checksum skips admission. New content
uses `PUT /v1/documents/{document_id}`, its crawl timestamp and a new key.
Use the same service principal for imports to a destination. RAWKI scopes
create idempotency to that principal. Missing pages keep their existing documents.

The dedicated `source_url` and `display_name` fields hold the final URL and
title. Typed metadata records `source_type=crawler`, `crawler_job_id` and
`crawled_at`, plus `crawler_profile` and `crawler_task` for CLI submissions.
The crawler task value is its stable ID. The backend owns the checksum
field. Unchanged bytes retain the provenance of the imported revision.
Retries reuse the exact request and key. With `--wait`, a confirmed pending
replacement repeats its saved PUT until RAWKI returns the indexing task or the
deadline expires. Without `--wait`, resume that job to continue. A concurrent mutation, ambiguous
URL match or older revision can require reconciliation.

The summary counts submissions, observed indexing completions, existing
receipts and failures separately. `--wait` checks the recorded managed task at
`GET /v1/pipeline/tasks/{task_id}`. For live acceptance, check the document's
`qdrant_point_count` and query with a phrase from the page, the intended dataset
and a query-authorized token. Indexed task status alone does not demonstrate a
retrieval hit. [Checking authorized retrieval](../Reference/rest_apis.md#query-request)

### Verify a retrieval hit

From `scripts/crawler/`, export `DATASET_ID`, a `DOCUMENT_ID` printed by the CLI and
`QUERY_TEXT` containing a distinctive phrase from that document. Use a fresh
query-authorized token. This check calls the dataset's configured retrieval
providers. Run it when inference on those providers is authorized.

```sh
PYTHONPATH=.. python - <<'PYTHON'
import os
from crawler_contract import Endpoint, identifier
from shared.local_api_client import api_url, service_headers

api = Endpoint(api_url(), "RAWKI", service_headers)
doc = api.request("GET", "/documents/" + identifier(os.environ["DOCUMENT_ID"]))["document"]
assert doc["dataset_id"] == os.environ["DATASET_ID"]
assert doc["status"] == "indexed" and doc["qdrant_point_count"] > 0
assert doc["neo4j_status"] == "disabled"
result = api.request("POST", "/query", {
    "dataset_id": doc["dataset_id"], "query": os.environ["QUERY_TEXT"],
    "top_k": 10, "generate": False,
    "metadata_filters": {"field": "crawler_job_id", "op": "eq",
                         "value": doc["metadata"]["crawler_job_id"]},
})
hits = [h["payload"] for h in result["hits"]]
assert any(h.get("source_id") == doc["latest_source_id"]
           or h.get("managed_document_id") == doc["document_id"] for h in hits)
print("Verified", doc["document_id"], "with", doc["qdrant_point_count"], "vector points")
PYTHON
```

## Optional local scraper worker

The base and production deployments retain the scraper worker. New managed
uploads start at conversion. A local development stack using this importer
can omit the scraper when managed URL admission is disabled and no scheduled,
in-flight or replayed work needs the scraper queue. Before selecting the overlay, disable URL admission and drain scheduled,
queued, in-flight and recoverable work on the existing worker. Compose leaves
an already-running worker alone when its profile is inactive. Stop it explicitly
only after the queue is drained.

```sh
export COMPOSE_FILE_LIST=docker-compose.yml:docker/compose/external-crawler.yml
make up
make health
python_backend/.venv/bin/python scripts/deployment/check_readiness.py --live --without-scraper
```

The overlay puts the worker in the `managed-crawler` Compose profile. Run
`make up COMPOSE_PROFILES=managed-crawler` with that file list to restore the
poller. The launcher refuses to omit the worker while URL admission is enabled. The importer's private journal
and document receipts concern only its own submissions. Managed URL admission,
schedules, cancellation, writer fences and historical reservations continue to
use the existing worker and `permanent-job-v2` contract. The generic external
job client also serves conversion. [Managed crawler setup](crawler_v2_local_upgrade.md)
