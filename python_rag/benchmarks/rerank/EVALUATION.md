# Retrieval candidate evaluation

This workflow captures production retrieval candidates before reranking, then
evaluates a fixed snapshot locally or through the explicitly approved IxDLab gateway.
The old `dataset.json` remains a synthetic test fixture; it is not a real evaluation set.
`queries.json` contains 40 proposed English/German queries across eight topics.
Review them against the actual corpus; they are not observed user traffic or labels.

## Obtain an authorized request

Use a development dataset for which your service or user principal has a query
grant. Submit a representative `POST /v1/query` request with `generate=false`.
The FastAPI handler checks the query scope and grant and resolves the dataset's
collection, embedding model, and graph namespace. It builds an internal
`QueryRequest` with `QueryRequestBody.to_query_request()` in
`python_backend/src/hawki_backend/api/v1/query.py`.

In a development debugger, capture `internal_request.model_dump_json()` after scope
resolution and before calling `execute_authorized_query()`. The public request body omits
the resolved storage scope. Save only the internal query object, without the
bearer token, request headers, or other credentials. Use the same typed metadata
filters when capturing and running candidates. If a debugger is unavailable,
have an authorized development operator export the resolved request.

Use a private working directory and recapture the request if grants, dataset
scope, or model configuration change. The collector reads storage directly with
the operator's configured clients. The exported JSON carries no access grant.

## Capture candidates

Run from `python_rag` in the retrieval workspace environment with configured access
to its development Qdrant, Neo4j, and local Ollama services. Do not start services
or substitute other collections to make a request work. This initial collector
supports saved requests using the authorized local Ollama embedding route only.

```bash
# Validate the saved request and plan only; no service calls.
.venv/bin/python -B benchmarks/rerank/collect.py \
  --request /tmp/hawki-authorized-request.json \
  --output benchmarks/rerank/collected/candidates.json

# Only after the development request and service configuration are authorized:
.venv/bin/python -B benchmarks/rerank/collect.py \
  --request /tmp/hawki-authorized-request.json \
  --limit 50 --execute \
  --output benchmarks/rerank/collected/candidates.json
```

The collector reuses `build_query_runtime()`, `prepare_query()`, and
`retrieve_query_hits()` in `hawki_rag_retrieval.query.execution`. The
collector saves the return value before the pipeline expands and reranks the hits.
It does not perform iterative expansion, final filtering, reranking, or generation.
Vector, lexical, and structural fusion use the existing production functions.

Capture retains the first 20–50 requested candidates in fused retrieval order,
without padding if fewer exist. `below_target` identifies pools smaller than 20.
Production retrieval may include relation evidence as well as chunks; component
type is preserved in metadata. Graph outages can degrade to fewer graph results;
check service availability and snapshot coverage before treating graph examples as representative.

Each candidate preserves its original point ID, stable identity, metadata (including
document/chunk IDs), fused retrieval score, zero-based order, and the exact sanitized
text sent to rerankers. Text is sanitized without an arbitrary character cutoff;
sanitization is not anonymization. Never commit private snapshots or reports.
`collected/` and `evaluation-results/` are ignored; capture refuses to overwrite a file.

## Label the fixed pools

Edit only `candidates[].relevance` and each query's `judgment_status`:

```json
{"id": "point:original-id", "text": "captured text", "relevance": null}
```

Use 0 = irrelevant, 1 = useful background, 2 = partially answers, 3 = directly
answers the query. Start with null, not zero. Judge the captured reranking text
against `rerank_query`; use the metadata to inspect the original source as needed.
Mark `judgment_status` as `complete` only after every candidate has a grade.
Pending/partially judged queries receive latency measurements but **no quality metrics**.
Do not auto-label with retrieval scores or another reranker. Include enough
German/English source content and review the proposed queries for actual corpus coverage.

## Evaluate

```bash
# Offline plan and validation; no inference or downloads.
.venv/bin/python -B benchmarks/rerank/evaluate.py \
  --dataset benchmarks/rerank/collected/candidates.json

# Local models, one excluded warmup each, five timed repetitions per query.
.venv/bin/python -B benchmarks/rerank/evaluate.py \
  --dataset benchmarks/rerank/collected/candidates.json \
  --models local bge --execute --repetitions 5

# Explicitly authorize private text ONLY to IxDLab; 40 queries × 5 + 1 warmup = 201 calls.
.venv/bin/python -B benchmarks/rerank/evaluate.py \
  --dataset benchmarks/rerank/collected/candidates.json \
  --models local bge jina --execute --allow-gateway \
  --env-file ../.env --repetitions 5 --max-remote-calls 201
```

No real evaluation was run during implementation. Local weights must already be
cached; this evaluator does not offer downloads. Direct external providers are
rejected even if their keys exist. The existing model factory restricts gateway
traffic to `https://ai.ixdlab.hawk.de` and verifies the Jina alias before inference.
The SDK can follow up to five redirects within that same origin. Gateway model
aliases still use the gateway's internal provider routing.
Warmup and failed remote requests count against the cap; default cap is zero.
Warmup failure prevents measurement for that model. There are no automatic retries.

Results use the existing JSON/CSV exports under `evaluation-results/`. They contain
document IDs/rankings but no candidate text; treat IDs as private too. Reports add
a snapshot SHA-256, per-call candidate counts/text lengths, query coverage,
judged-query coverage, measured failure rates, and P50/P95 excluding initialization
and warmups. Warmup outcomes are in `results.json`; measurement failures are in `errors.csv`.
Use `--output` to keep separate runs; exports overwrite their existing output files.

nDCG@5/@10 uses grades 0–3; MRR@10 treats grades > 0 as relevant. Recall@10 is
relative to the completely judged **candidate pool**, not all relevant corpus
documents. Quality averages successful labeled calls; compare query coverage and
failure rates before comparing models. Use 5–10 repetitions and at least one warmup.

```bash
LITELLM_LOCAL_MODEL_COST_MAP=True PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -B -m pytest -q -p no:cacheprovider \
  benchmarks/rerank/test_evaluation.py benchmarks/rerank/test_benchmark.py
```

The metric engine, Pydantic result boundaries, standard qrels/run exports, and
library selection are described in [Evaluation method](README.md#evaluation-method-and-typed-boundaries).
`qrels.json` includes only completely judged queries; `runs.json` retains measured
runs separately per model/repetition. Candidate IDs and original labels are unchanged.

Runtime fallback is separate from this single-model evaluator:
`RERANKER_FALLBACK_MODEL` explicitly names another `litellm_proxy/` alias (for
example `litellm_proxy/jlu/jina-rerank`) and is read by the FastAPI backend. Evaluation runs test each alias separately. Gateway-managed failover remains
unverified; successful synthetic access tests do not establish that policy.
