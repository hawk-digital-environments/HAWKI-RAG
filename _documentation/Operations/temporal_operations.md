# Temporal Operations

Laravel owns ingestion metadata and calls the bridge's Temporal controls.
The bridge starts/cancels/schedules executions; deterministic workflows dispatch
activities to workers. Temporal owns execution history and task routing.

## Workflows and worker ownership

```mermaid
flowchart TB
    Bridge["Bridge Temporal client"] --> Workflow["Workflow queue"]
    Workflow --> Source["IngestSourceWorkflow"]
    Workflow --> Text["IngestTextWorkflow"]
    Source --> Scrape["scrape_source<br/>scraper queue"]
    Scrape --> Convert["inspect_and_convert_files<br/>converter queue"]
    Convert --> Index["ingest_markdown_files<br/>indexer queue"]
    Text --> Index
    Index --> Ready["mark_source_ready<br/>indexer queue"]
```

Uploads use the source workflow but stage the existing upload instead of
crawling. Direct text uses the text workflow and supplies the Markdown artifact.

| Setting | Template default | Owner |
|---|---|---|
| `HAWKI_RAG_TEMPORAL_ENABLED` | `true` | Laravel orchestration switch |
| `TEMPORAL_ADDRESS` | `temporal:7233` | Bridge and workers |
| `TEMPORAL_NAMESPACE` | `default` | Bridge and workers; default namespace image adapter |
| `TEMPORAL_INGEST_WORKFLOW_TYPE` | `IngestSourceWorkflow` | Bridge source-workflow start |
| `TEMPORAL_RAG_WORKFLOW_TASK_QUEUE` | `rag-workflow-task-queue` | Bridge / workflow worker |
| `TEMPORAL_RAG_SCRAPER_TASK_QUEUE` | `rag-scraper-task-queue` | Workflow payload / scraper worker |
| `TEMPORAL_RAG_CONVERTER_TASK_QUEUE` | `rag-converter-task-queue` | Workflow payload / converter worker |
| `TEMPORAL_RAG_INDEXER_TASK_QUEUE` | `rag-ingestion-task-queue` | Workflow payload / indexer worker |
| `TEMPORAL_RAG_INGESTION_TASK_QUEUE` | `rag-ingestion-task-queue` | COMPATIBILITY queue |
| `HAWKI_RAG_BRIDGE_TIMEOUT` | Laravel fallback `30` seconds | Laravel Temporal-control HTTP call |

Client and workers must agree on address, namespace, registered workflow type,
and queue names. A new namespace must exist in the Temporal deployment.
Do not confuse task queues with Laravel's PostgreSQL-backed application queue.

## Server startup and upgrades

Compose runs `temporalio/server` and uses `temporalio/admin-tools` for two
one-shot services. `temporal-schema` prepares the persistence and visibility
databases before the server starts. `temporal-namespace` ensures the configured
namespace exists before Laravel, the bridge, and the workers start.
Both deployments load the job definitions from the shared Temporal Compose
file.

The switch from `temporalio/auto-setup` keeps the server at 1.25.2 for the
first rollout. Back up the Temporal persistence and visibility databases,
deploy the updated Compose files and the `temporal/` directory, and keep the
existing PostgreSQL volume and Compose project name. After startup, confirm
that a known execution is still visible and a new ingestion completes.

Rehearse the version upgrade on restored copies of both databases. For each
row, set the two values in the deployment environment and apply the same
Compose configuration. Remove `SKIP_SCHEMA_SETUP=true` before advancing to
1.26. Compose runs the target schema job before starting the server. Verify
workflow history and a new ingestion before proceeding to the next row.

On the Compose host, use `docker compose up -d temporal-namespace` with the
deployment's usual project and file options to apply just the Temporal
services. Then run `docker compose wait temporal-namespace` to verify the
one-shot job succeeded.

| `TEMPORAL_SERVER_VERSION` | `TEMPORAL_ADMIN_TOOLS_IMAGE` |
|---|---|
| `1.25.2` | `temporalio/admin-tools:1.25.2-tctl-1.18.1-cli-1.1.1` |
| `1.26.3` | `temporalio/auto-setup:1.26.3` |
| `1.27.4` | `temporalio/auto-setup:1.27.4` |
| `1.28.4` | `temporalio/admin-tools:1.28.4-tctl-1.18.4-cli-1.6.2` |
| `1.29.7` | `temporalio/admin-tools:1.29.7-tctl-1.18.4-cli-1.7.2` |
| `1.30.10` | `temporalio/admin-tools:1.30.10` |
| `1.31.6` | `temporalio/admin-tools:1.31.6` |
| `1.32.3` | `temporalio/admin-tools:1.32.3` |

The 1.26 and 1.27 jobs use the matching tools and schemas bundled in the
legacy images. Their Compose entrypoints invoke the schema and namespace
commands directly. For a fresh install with empty Temporal databases, start
with the final row. For an existing installation, review each release's
requirements and plan for the PostgreSQL visibility rebuilds in 1.30 and 1.31.
See the [Temporal upgrade guide](https://docs.temporal.io/self-hosted-guide/upgrade-server).

## Activity budgets and retries

These activity deadlines and the five-attempt retry policy are **hard-coded in
the current workflow implementation**. They are not dotenv controls. Workflow
execution/run/task budgets and external HTTP/callback settings below are
operator-configurable; changing them does not rewrite existing workflow history.

| Activity | Start-to-close (one attempt) | Schedule-to-close (total, including queue/retries) | Heartbeat timeout |
|---|---|---|---|
| Scrape | 13 hours | 14 hours | 2 minutes |
| Convert | 2 hours | 3 hours | Not set by workflow |
| Index | 4 hours | 6 hours | Not set by workflow |
| Terminal callback | 5 minutes | 15 minutes | Not set by workflow |

All use at most **five attempts**, initial retry interval 5 seconds, exponential
coefficient 2, and maximum interval 5 minutes. Raised retryable errors consume
that policy. A returned `failed`/`skipped` result is data; it is not itself a
Temporal exception.

Source workflows can return a failure envelope after an unsuccessful stage.
Text workflows pass the index result to the terminal projection, which maps it
to ready, skipped, or failed. Inspect workflow output as well as execution status.

| Workflow setting | Template and bridge fallback | Meaning |
|---|---|---|
| `TEMPORAL_WORKFLOW_EXECUTION_TIMEOUT` | `172800` seconds | 48-hour execution budget |
| `TEMPORAL_WORKFLOW_RUN_TIMEOUT` | `86400` seconds | 24-hour run budget |
| `TEMPORAL_WORKFLOW_TASK_TIMEOUT` | `30` seconds | Workflow task processing |

Use integer seconds: bridge settings parse integers. Laravel config still has
different string fallbacks when dotenv is absent; the bridge supplies these
actual Temporal start budgets.

### External HTTP budgets

| Setting | Default |
|---|---|
| `TEMPORAL_RAG_HTTP_TIMEOUT_SECONDS` | 1800 seconds per request |
| `TEMPORAL_RAG_HTTP_RETRY_ATTEMPTS` | 3 |
| `TEMPORAL_RAG_EXTERNAL_POLL_INTERVAL_SECONDS` | 5 seconds |
| `TEMPORAL_RAG_EXTERNAL_POLL_TIMEOUT_SECONDS` | 43200 seconds (12 hours) |

These do not override activity deadlines. In particular, conversion's two-hour
attempt/three-hour total can expire before the external poll budget.
The scraper heartbeats the external job ID to resume polling on retry.
Indexer execution is in-process and has no ingestion HTTP timeout.

## Schedules

`pipeline:start-task --refresh-cadence=daily|weekly|monthly` creates a schedule.
Omit cadence for one-off work.

| Cadence | Actual bridge cron | Timezone |
|---|---|---|
| Daily | `0 2 * * *` | UTC |
| Weekly | `0 2 * * 0` | UTC |
| Monthly | `0 2 1 * *` | UTC |

The bridge uses skip-overlap policy and a one-hour catch-up window. Schedule
actions retain their workflow input and timeout values.

:::warning Cron variables are not active bridge controls

`TEMPORAL_RAG_DAILY_CRON`, `TEMPORAL_RAG_WEEKLY_CRON`, and
`TEMPORAL_RAG_MONTHLY_CRON` are read by Laravel config, but the current
`BridgeSettings.cron_for_cadence()` hard-codes the expressions above.
Editing those dotenv variables does not change created Temporal schedules.
Changing this behavior requires application code.

:::

Schedule upsert deletes then creates; it is not atomic. The bridge suppresses
schedule-delete errors, so a successful delete response is not proof that a
schedule disappeared. Verify it in Temporal.

## Cancellation and source deletion

The internal `/temporal/workflows/cancel` operation requests cancellation;
acknowledgment alone is not proof that an active execution has closed.
Direct-text deletion uses `/temporal/workflows/cancel-and-wait` to establish
closure before removing source vectors and artifacts. Laravel exposes this
through the [source deletion contract](../Reference/direct_text_ingestion.md#delete-a-source).

## Dataset deletion in the background

`DELETE /api/datasets/{datasetId}/storage` commits `archived` and returns **202**
without contacting Temporal or the sinks. The dataset is hidden and unavailable
for new ingestion, prepared dispatch, retries and authorized queries. Acceptance
does not mean physical cleanup is complete.

Laravel's scheduler scans archived datasets every minute, reusing their existing
managed-document operations and historical Qdrant/Neo4j scopes. Active writers
are canceled in the background; cleanup waits for confirmed writer drain. A signed
release resumes pending document cleanup. Failures remain discoverable in SQL and
are retried by later scans, including after restarts. Other datasets, shared graph
provenance and recovery evidence remain intact.

After all owned sources and scoped sink counts are verified clean, the dataset
becomes `deleted`. Its row remains as a tombstone so the identity cannot be reused.
Repeated DELETE is idempotent. Ambiguous or legacy writer evidence still requires
the existing `documents:reconcile-writer` procedure after independent physical
quiescence; cancellation alone is insufficient.

Rebuild and restart the app image to run `php artisan schedule:work` under the
existing Supervisor. Outside that image, run Laravel's standard scheduler every
minute. Confirm `php artisan schedule:list` includes `dataset-cleanup`. A crashed
scan's overlap lock expires within five minutes. Pending cleanup/retry errors are
logged with the dataset ID; no browser request is needed to resume them.

## Signed worker callbacks

Workers post to `/api/internal/pipeline/worker-events`.
Laravel validates typed events and applies metadata/monitor artifacts in a
database transaction. This is the Python-to-Laravel application-state write
boundary; workers do not issue application SQL.

| Setting | Default | Owner |
|---|---|---|
| `HAWKI_RAG_WORKER_CALLBACK_URL` | `http://hawki_rag_app/api/internal/pipeline/worker-events` | Activity workers |
| `HAWKI_RAG_WORKER_CALLBACK_SECRET` | Empty; must be set | Laravel and activity workers |
| `HAWKI_RAG_WORKER_CALLBACK_MAX_AGE_SECONDS` | 300 | Laravel |
| `HAWKI_RAG_WORKER_CALLBACK_TIMEOUT_SECONDS` | Code fallback 10 | Activity workers |
| `HAWKI_RAG_WORKER_CALLBACK_RETRY_ATTEMPTS` | Code fallback 3 | Activity workers |

Signature input is timestamp, a literal dot, and the **exact transmitted JSON
bytes**, signed with HMAC-SHA256. Headers are `X-Hawki-Timestamp` and
`X-Hawki-Signature: v1=<hex-digest>`. Laravel rejects timestamps outside the
configured absolute age/skew window.

The event ID is stable for workflow/run/activity/attempt/status. Duplicate
delivery of the same event is acknowledged without repeating the transition;
the same ID with a different payload is a collision, not an idempotent retry.
Stale executions or deleted-source transitions may be acknowledged as ignored.

Callback delivery retries transport errors, 429/5xx, and the allowlisted
temporary target/state-unavailable 409 responses. Other 4xx responses and event
ID collisions are not retried by that HTTP layer.

Rotate the secret in Laravel and all three activity workers together, then
recreate them. Check host clocks when signatures expire. The
`mark_source_ready` activity lets terminal delivery retry without rerunning
indexing.

## Queue migrations and replay

<details>
<summary>Indexer queue and terminal-callback compatibility markers</summary>

The source workflow records `hawki-rag-indexer-task-queue-v1` before selecting
`task_queues.indexer`. Pre-patch histories keep `task_queues.ingestion`.
The indexer polls its configured indexer queue and configured legacy queue,
deduplicating them when equal.

A second marker, `hawki-rag-indexer-terminal-callback-v1`, preserves the old
handling of non-success index results while allowing newer histories to emit
their terminal callback.

Keep old queues/workflow code until affected histories drain and replay has been
verified. Recreating workers together does not rewrite queued commands or
existing histories. The checkout has branch-compatibility tests but no supplied
production-history replay corpus.

`TEMPORAL_CLIENT_IDENTITY` is retained in Laravel config; the current bridge
connect call does not use it as an explicit client identity.

</details>

## Diagnostics

```bash
docker exec hawki_rag_app php artisan pipeline:workers
make up-monitor-workflows-tool
```

The first command prints **configured** workers/queues; it does not inspect
live Temporal pollers and currently lists only the source workflow.
The optional UI defaults to `http://127.0.0.1:8081`.
Inspect task-queue pollers, pending activities, attempts, results, and history there.

`make down-monitor-workflows-tool` removes the UI container without stopping
core services. See [Monitoring](./monitoring.md) for logs and
[Recovery](./ingestion_recovery.md) for choosing the next action.

