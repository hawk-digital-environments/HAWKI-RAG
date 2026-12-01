# Query & Retrieval

Retrieval selects evidence from the dataset authorized by FastAPI. Semantic
search finds passages by meaning. Lexical search matches terms. The retrieval
package can also read graph relationships and pass selected evidence to a model.

Retrieval proceeds in this order.

1. **Semantic search** compares the query's embedding with chunk embeddings in
   Qdrant to find passages with similar meaning.
2. **Lexical search** finds query terms in chunk text and metadata, such as titles
   and tags. The retrieval package merges these results with the semantic results.
   A chunk found by both searches becomes one candidate with a combined score.
   Distinct chunks from the same document remain separate candidates.
3. **Optional graph search** uses query terms to find entities and relationships
   in Neo4j. The service combines these graph results with the already merged
   semantic and lexical candidates. Graph matches add a weighted relevance score
   to chunks from the same document. A document found through the graph alone
   can contribute a relationship as an additional candidate.
4. **Ranking and answer preparation** order and select the combined candidates,
   with an optional second retrieval pass. A later, separate Neo4j read uses terms
   from the query and selected results to gather related facts for answer context.
   When generation is enabled, the model receives the selected passages and facts.

Structural graph search adds candidates **after semantic and lexical fusion
and before reranking**.
The later fact read supplies answer context without changing the ranking. Both Neo4j reads require authorized graph access,
deep mode, and a query without a typed source-metadata filter.

## Runtime request options

For each `POST /v1/query` request, callers select one logical `dataset_id` and
can set `top_k`, `generate`, `fast_mode`, `smart_lookup`, `is_optimized`,
`preferred_tags`, flat payload `filters`, and typed `metadata_filters`.
FastAPI resolves the authorized dataset's physical scope and embedding model.
[Query request format and examples](../Reference/rest_apis.md#query-request)

Environment settings take effect when the affected services are recreated. For
example, `generate=false` applies to one query, while `RAG_GENERATE_ANSWER` controls
the service's generation capability. See
[Runtime options and system configuration](../Operations/5_environment_db_queue.md#runtime-options-and-system-configuration).

The server controls which [reranker](../Operations/5_environment_db_queue.md#reranking)
receives the leading candidates. The SDK and in-process CrossEncoder return a
score for each candidate by its original index. A malformed response or failed
call leaves the original retrieval ordering available for evidence selection.

## Execution order

```mermaid
flowchart TB
    Scope["FastAPI identity / grant checks<br/>AuthorizedQueryScope"] --> Prepare["Safety checks and query preparation"]
    Prepare --> Rewrite["Optional multimodal rewrite → query embedding"]
    Rewrite --> Dense["Scoped semantic search"]
    Dense --> Lexical["Scoped lexical search and scroll"]
    Lexical --> Merge["Normalize and merge matching chunk identities"]
    Merge --> Graph["Optional Neo4j search using query terms<br/>Combine graph scores with merged candidates"]
    Graph --> Rank["Rerank → lexical preference / score selection → deduplicate"]
    Rank --> Expand{"Second pass needed?"}
    Expand -->|"yes"| Recall["High-recall search → merge → rerank / select"]
    Expand -->|"no"| Context["Bound source snippets"]
    Recall --> Context
    Context --> KG["Optional second Neo4j read<br/>Related facts for answer context"]
    KG --> Answer["Optional grounded generation and output safety"]
```

The implementation entrypoint is
[execute_authorized_query](https://github.com/hawk-digital-environments/HAWKI-RAG/blob/main/python_rag/packages/retrieval/src/hawki_rag_retrieval/query/execution.py).

## 1. Bind trusted scope and prepare the query

FastAPI selects one concrete Qdrant collection and embedding provider/model.
The retrieval package locks the reader to that collection and adds a mandatory
`dataset_id` predicate to every vector and lexical path. For a typed metadata
filter, the Qdrant adapter adds the compiled predicate to candidate searches,
including scrolls and iterative retries.
It does not fall back to an unscoped collection or another embedding provider.
See [Authorization & Dataset Scope](./authorization_dataset_scope.md).

Prompt checks can block a query; a query empty after sanitization is rejected.
The configured chat/vision selection and authorized embedding model are applied
to the request-local provider.

**Rewrite is conditional**, even in deep mode: the query must mention visual
or structured content such as an image, figure, diagram, table, or equation
(including supported German terms). One chat call asks for a rewritten query,
high/low-level keys, entity terms, and modality hints. Provider errors or
unparseable JSON fall back to the original query. `rewrite.enabled` records
whether rewriting was attempted, not whether it produced useful output.

Lexical terms remove corpus-location phrases such as “in my documents”, retain
German ordinals, and add accent/transliteration variants. This affects text
matching, not authorization. The prepared query is embedded once; an initial
embedding failure stops the request.

## 2. Retrieve semantic candidates

Semantic search normally requests three times `top_k`, subject to the
configured cap. The cap can be lower than `top_k`. Filters or a small
collection can leave fewer matching candidates than the search requests.

| Condition, in precedence order | Semantic strategy |
|---|---|
| `smart_lookup=true` and not fast | Dense search constrained by query terms across payload fields; empty results retry basic search |
| `is_optimized=true` and not fast | Higher-recall HNSW search with a score threshold and optional preferred tags; empty results remove the threshold |
| Otherwise, including fast mode | Basic dense vector search |

The retrieval package applies these policies through the Qdrant adapter.
Preferred tags apply only to strategies that use them.

<details>
<summary>Semantic candidate limits and optimized threshold</summary>

The default multiplier is 3 and the default cap is 50. Configure them with
`RAG_SEARCH_TOP_K_MULT` and `RAG_SEARCH_TOP_K_CAP`.
The optimized strategy starts with score threshold 0.28.

</details>

## 3. Add lexical evidence

Lexical retrieval runs after semantic candidate retrieval, including in fast mode.
It reuses the query embedding for a search constrained by matching text and also
reads matching payload text through Qdrant scroll requests. The resulting lexical
candidates are merged with the semantic candidates in the next stage.

Text matching supplements dense similarity, including when semantic search
misses a literal phrase.

<details>
<summary>Lexical fields and scroll budgets</summary>

Search fields include content, title, source/page/canonical URLs, tags, and PDF
references. Scroll first requires all terms and relaxes to any term when empty.
The default scroll budget is `min(max(candidate_limit × 4, 20), 200)`.
The advanced exhaustive option selects the paginated scroll path.

</details>

A missing authorized collection propagates as `dataset_not_ready`; other
lexical search/scroll failures retain whatever other evidence is available.

## 4. Merge scores and preserve chunk identity

Matching chunks combine evidence from the retrieval sets. Distinct chunks from
one document remain separate candidates. Fusion uses scores, not reciprocal ranks.

<details>
<summary>Score normalization and identity precedence</summary>

When two non-empty retrieval sets are merged, each set is independently
min-max normalized. A tied retrieval set assigns 1.0 to all its hits.
Evidence for a matching identity is summed and divided by the number of active
sets; absence from one set contributes no evidence. Raw scores break ties.

Identity prefers point ID, then document/chunk identity, relative path with
chunk index, document with chunk index, and finally document ID.
Distinct chunks from the same document survive deduplication.

The service normalizes scores when it merges retrieval sets. Later stages
can add signals to those scores.

</details>

## 5. Add structural graph candidates

Structural search requires graph scope, non-fast mode, and a nonzero traversal
depth (default two hops). Reads carry both dataset ID and Neo4j namespace.
Returned relations receive a score based on inverse hop count.

This stage receives the merged semantic and lexical candidates. Graph evidence
adds relevance to their chunks using the shared document ID, or contributes a
relationship candidate for a document found through graph search alone.

<details>
<summary>Graph weights and retained candidate types</summary>

Graph scores aggregate by document and augment each chunk in the merged
semantic/lexical set for that document. The default weights are 0.6 for the merged
semantic/lexical score and 0.4 for structure. A document found only through graph
search retains one relationship candidate.
Only chunk/relation candidates and candidates with no component type continue.

</details>

Neo4j availability errors degrade to no graph evidence; authentication,
configuration, and other non-availability errors can fail the query.
There is no fallback to a different Neo4j database.

## 6. Rerank and select evidence

| Mode | Behavior |
|---|---|
| `external` | Sends the leading candidates to the configured API; the supplied stack uses its local Cohere-compatible reranker |
| `cosine` | Re-embeds bounded candidate text and computes cosine similarity |
| `jina` | Calls Jina when its API key is present |
| `none` | Preserves retrieval order |

Reranking changes candidate order before evidence selection. External failures
generally preserve retrieval ordering.

<details>
<summary>Reranker limits, normalization, and blending</summary>

The leading 20 candidates are reranked by default; the untouched tail is
retained. Reranker signals are normalized and optionally blended with retrieval
scores, using weight 0.5 by default. Tied multi-candidate reranker signals use
0.5, unlike the 1.0 used for tied retrieval stages. External failures generally
retain the original ordering; reranking does not switch embedding providers.

</details>

After reranking, lexical matches receive small term/title/URL bonuses. If a
sufficiently matching lexical set exists, that set is selected first. Otherwise,
selection tries the primary score threshold, then the fallback threshold, then
retains the top-k prefix even if no threshold passed. Selected hits are deduplicated.

:::note Thresholds are ranking heuristics

The default thresholds are 0.1 and 0.2. The second is stricter, so it does not
relax an empty first selection at those defaults. Low-score evidence can still
reach context through the final prefix fallback; these scores are not
calibrated confidence or a guaranteed abstention gate.

:::

## 7. Optionally expand once

With iterative retrieval enabled (the default), one additional pass can run
for no hits, too few hits, weak maximum scores, or sequencing/comparison wording.

Terms from first-pass content can be appended to the query. Expansion embedding
errors, wrong dimensions, non-numeric values, or non-finite values reuse the
original vector. A high-recall search uses the same scope; non-empty results
are merged and reranked again. An empty second pass preserves the first ranking.

**Fast and deep mode both allow this pass.** `iterative_pass=true` indicates an
attempt, even if no new hits were found.

## 8. Build context, fetch facts, and optionally generate

A small `top_k` is not a strict response-count ceiling. Source context is bounded
separately from the complete generation prompt.

<details>
<summary>Exact hit, snippet, and token limits</summary>

The raw hit limit is `max(top_k, RAG_CONTEXT_DOCS)`; with defaults, requesting
five can return six hits. Context uses at most six source snippets, each initially
capped at 1,200 characters, within an approximate 2,800-token source budget.

Token accounting uses a four-characters heuristic with truncation slack.
It is not tokenizer-exact, and it does not cover the whole prompt: system text,
the user query, and graph facts are added separately.

</details>

A **separate** related-graph read uses terms from the query and final hits to produce
`kg`. It leaves the ranked evidence unchanged. It requires hits, graph scope, and non-fast mode;
`structural_hops=0` disables structural candidates but does not disable this
separate fact read.

<details>
<summary>Related-fact limits</summary>

The related read uses at most 30 terms by default. Up to 20 facts are appended
to the generation prompt.

</details>

Generation requires request `generate=true`, process `RAG_GENERATE_ANSWER=true`,
and non-empty source context. Otherwise `answer` is an empty string.
The prompt treats source excerpts as untrusted evidence, asks for supported
claims and `[Source N]` citations, and instructs the model to acknowledge
insufficient evidence. Output safety runs afterward; citation-only output is
replaced with a message directing the reader to the sources. A generation
failure returns an error rather than a successful evidence-only response.

## Fast versus deep

| Capability | Fast | Deep |
|---|---|---|
| Semantic and lexical retrieval | Yes; basic semantic strategy | Yes; basic, smart, or optimized strategy |
| Multimodal rewrite | No | Conditional on wording |
| Structural candidates / related facts | No | Conditional on trusted graph scope |
| Reranking and second pass | Available | Available |
| Answer generation | Separately controlled | Separately controlled |

Graph query access follows the authorized dataset configuration. Enabling it
does not prove graph ingestion ran or facts exist.

## Failures and logging

| Failure | Current boundary behavior |
|---|---|
| Invalid query contract or mismatched embedding provider | Validation error |
| Blocked/empty sanitized query | HTTP 400 |
| Missing scoped Qdrant collection | HTTP 503, `dataset_not_ready`; no collection creation |
| Initial embedding failure | HTTP 500 |
| Main Qdrant transport failure | HTTP 503 |
| Rewrite / expansion embedding / reranker failure | Documented fallback above |
| Neo4j availability failure | Empty graph evidence |
| Generation failure | HTTP 502 |

The retrieval package logs stage counts, timings, provider, dataset and request IDs.
Rewrite/expansion warnings use exception classes and bounded reasons;
HTTP error translation redacts sensitive-looking values and returns stable
messages for known upstream failures. Keep provider credentials and full document content out of operational logs.

## Relationship to RAG-Anything

RAG-Anything describes a retrieval approach that combines semantic matching with
navigation through graph relationships and combines their relevance signals
before answer generation. HAWKI-RAG uses the RAG-Anything library during
[graph extraction at ingestion time](./Ingestion/graph_enrichment.md).
HAWKI-RAG implements the query workflow documented here, including lexical
retrieval, the order of merging and graph scoring, and the separate read of
related facts for answer context.

For the original framework and hybrid retrieval approach, see
Guo et al. (2025), [*RAG-Anything: All-in-One RAG Framework*](https://arxiv.org/abs/2510.12323),
especially [Section 2.3, Cross-Modal Hybrid Retrieval](https://arxiv.org/html/2510.12323v1#S2.SS3).
