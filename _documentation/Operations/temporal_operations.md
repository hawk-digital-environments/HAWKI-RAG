# Temporal operations

FastAPI saves the operation ID and workflow input before dispatch. Workers poll
the workflow, scraper, converter, or indexer queue. Temporal history records
execution. Check the backend receipt and stored artifacts or records to confirm
publication.

Configure Temporal address/namespace and `TEMPORAL_RAG_WORKFLOW_TASK_QUEUE`, `TEMPORAL_RAG_SCRAPER_TASK_QUEUE`, `TEMPORAL_RAG_CONVERTER_TASK_QUEUE` and `TEMPORAL_RAG_INDEXER_TASK_QUEUE` consistently. Local workers use dedicated `rawki-local-*` queues.

Workers report events to FastAPI on the private Docker network. The worker and
backend share a signing secret. The HMAC covers the Unix timestamp, a dot, and
the exact serialized callback body. Keep their clocks synchronized so the
timestamp reaches the backend within 300 seconds of its clock. Readiness checks
that `RAG_WORKER_CALLBACK_MAX_AGE_SECONDS` is between 1 and 3600. The callback
verifier always uses its fixed 300-second limit.

Publication and deletion checks use the recorded generation, workflow and run
IDs, source ID, and writer state.

Inspect execution history and pending activities before retries. Use canonical pipeline/document operations for cancellation, replacement and deletion. A retry must reconcile uncertain dispatch instead of starting duplicate work; cleanup must prove producer quiescence before removing owned contributions.

Keep historical executions, immutable receipts and original artifacts intact. See [recovery](ingestion_recovery.md), [monitoring](monitoring.md) and [deployment](python_runtime.md).

## Model warmup

Set `MODEL_WARMUP_ENABLED=true` on the workflow worker to run synthetic
inference at startup and once a day. Set the models explicitly with
`OLLAMA_EMBED_MODEL`, `OLLAMA_RAG_MODEL`, and optionally `OLLAMA_VISION_MODEL`.
The schedule defaults to `0 6 * * *` in `Europe/Berlin`. Use
`MODEL_WARMUP_SCHEDULE_CRON` and `MODEL_WARMUP_SCHEDULE_TZ` to change it.
`MODEL_WARMUP_INCLUDE_VISION=false` skips the vision model.

`MODEL_WARMUP_PROVIDER=litellm` uses the worker's existing LiteLLM gateway URL,
credential, and `LITELLM_EMBED_MODEL`, `LITELLM_CHAT_MODEL`, and
`LITELLM_VISION_MODEL` aliases. Enable it only when recurring inference on those
routes is approved. Activities read the current worker settings, so previously
scheduled work skips inference after you disable warmup and recreate the worker.

For retrieval warmup, set `MODEL_WARMUP_DATASET_ID` to an approved logical
dataset and mount a read-only token file at `MODEL_WARMUP_SERVICE_JWT_FILE`.
Provision a service principal with `rag:query` and a grant for that dataset.
Refresh its short-lived JWT before expiry. The worker reads the current token on
each attempt and calls `/v1/query` at `MODEL_WARMUP_API_URL`, which defaults to
`http://rag_backend`. `MODEL_WARMUP_QUERY` can set a diagnostic query that
returns evidence from the dataset. FastAPI applies its ordinary authentication
and dataset checks, and generation is disabled for this request.

## Dataset deletion in the background

Dataset retirement creates cleanup work for the sources owned by the dataset. Reconcile pending cleanup through the configured backend coordinator and canonical APIs. Do not substitute an unrelated queue task or a broad store deletion for ownership, writer release and quiescence evidence.
