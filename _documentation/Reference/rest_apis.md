# REST APIs

The service API is available at `http://rag_backend/v1` from the private Docker network.
Read the machine-readable contract at `/v1/openapi.json`. Send the caller's
issuer-provided service JWT as an `Authorization: Bearer` header on
protected routes. Workers authenticate internal callbacks with separate signatures.
The generated schema includes graph operations, stats, and config. Graph
reads require `rag:query` and an exact dataset query grant. Graph clearing,
stats, and config require `rag:datasets:manage`.

| Family | Current routes / authorization |
| --- | --- |
| Retrieval | `/v1/query`, `/v1/query/datasets`; query scope and exact dataset query grant |
| Datasets | `/v1/datasets`, creation/deletion and self-grants; management/query/ingest scopes according to action |
| Managed documents | `/v1/documents` accepts files and inline text. Batch upload, read, update, delete and upload download use exact ingest or query grants. |
| Pipeline | `/v1/pipeline/tasks`, start/read/cancel/retire, recovery and stage logs; ingest scope and ownership |
| Graph/ops | `/v1/ops/*`; query or management scopes, dataset scope where applicable |

Mutations use stable idempotency keys and existing generation/writer barriers. Metadata cannot override tenant or physical storage targets. Read readiness and error bodies without logging credentials. The registered routers under `python_backend/src/hawki_backend` are authoritative for request schemas and optional compatibility routes.

See [deployment](../Operations/python_runtime.md), [text and file ingestion](direct_text_ingestion.md) and [authorization](../Core%20Concepts/authorization_dataset_scope.md).

## Query request

Send `dataset_id` and `query` to `POST /v1/query`. The API schema defines
options such as `top_k`, `generate`, and `fast_mode`. The backend selects the
storage scope from the authorized dataset.

Use `metadata_filters` to select chunks by public source metadata. Use
`filters` for flat equality matches on top-level payload attributes such as
`source_format`. When both fields are supplied, a chunk must match both.
The API rejects protected names and storage paths.

```json
{
  "dataset_id": "design",
  "query": "interaction design",
  "generate": false,
  "metadata_filters": {
    "and": [
      {"field": "course", "op": "eq", "value": "design"},
      {"field": "semester", "op": "eq", "value": "ws2025"},
      {"field": "year", "op": "gte", "value": 2025}
    ]
  }
}
```

The response contains ranked hits and their validated source metadata. This
excerpt shows one hit and the retrieval diagnostics for the filtered query.

```json
{
  "ok": true,
  "count": 1,
  "hits": [{
    "id": "7146e239-cebb-4088-8b2d-dfbb98dd8dad",
    "score": 0.81,
    "payload": {"content": "Interaction design focuses on how people interact with digital products."},
    "metadata": {"course": "design", "semester": "ws2025", "language": "en", "year": 2025}
  }],
  "kg": [],
  "answer": "",
  "retrieval": {"dataset_id": "design", "graph_enabled": false, "graph_disabled_reason": "metadata_filters"}
}
```

### Predicates and groups

| Operator | Comparison value | Match |
| --- | --- | --- |
| `eq` | One scalar | Exact, case-sensitive equality. On a stored string list, any element may equal the supplied string. |
| `neq` | One scalar | The key exists and none of its values equal the scalar. |
| `in`, `not_in` | A nonempty array of up to 32 scalars | At least one stored value equals one supplied value, or for `not_in`, the key exists and no values match. Each operand retains its own type. |
| `gt`, `gte`, `lt`, `lte` | One number | Numeric comparison. Only numeric fields can match. |
| `exists` | Optional boolean, default `true` | Selects a present key with `true` and an absent key with `false`. An empty list and an empty string are present. |

Scalars are strings, signed 64-bit integers, finite binary64 numbers and booleans. Integral numbers in the signed 64-bit range normalize to integers at ingestion and query time. The string `"2025"` and the integer `2025` select different values. Boolean `true` is distinct from the number `1`. Whitespace and case in strings are significant. String lists retain their stored order in a hit. Filtering compares individual elements. Whole-list equality, nested values, null operands and coercion are unsupported.

A missing key fails every comparison, including `neq` and `not_in`. An empty list matches `exists`, `neq` and `not_in`, since it is present and has no matching elements. `and` requires every child, `or` requires at least one child and `not` complements its single child within the authorized dataset. Thus `not` of an equality also matches a missing key.

This query includes sources tagged `ux` or `design`, as well as sources that omit the key.

```json
{
  "dataset_id": "design",
  "query": "course material",
  "metadata_filters": {
    "or": [
      {"field": "tags", "op": "in", "value": ["ux", "design"]},
      {"not": {"field": "tags", "op": "exists"}}
    ]
  }
}
```

### Limits, scope and retrieval

Field names use the ingestion key policy. They are case-sensitive and must match `[A-Za-z][A-Za-z0-9_]{0,63}`. Tenant, dataset, credentials, storage routing, writer, workflow and ownership names are reserved. Use the plain public key in each predicate. Strings have a 4,096-character limit and must contain valid, NUL-free Unicode. The filter allows six levels including the root, 32 total nodes including groups, 32 operands per membership predicate, and 65,536 bytes of normalized compact ASCII-escaped JSON. Invalid expressions receive HTTP 422.

The service authenticates the JWT and checks `rag:query` and the exact grant for the active dataset in the JWT tenant. A denied or unknown dataset returns the same HTTP 404. The server resolves the physical collection and combines its mandatory dataset predicate with caller filters. Semantic search, lexical search, scroll and high-recall retries all use that intersection in Qdrant. Only matching candidates reach ranking and answer generation. An allowed query with no matches returns HTTP 200 with `count: 0`, empty `hits` and `kg`, and an empty answer.

A metadata-filtered query skips both structural graph candidates and related graph facts, including in deep mode. Current Neo4j reads cannot verify each fact against the public source metadata. Qdrant searches select chunk evidence, including older chunks with an unset component type. Inline text supplies typed metadata on indexed chunks. File upload `metadata_json` belongs to the document record and URL task `metadata` belongs to the crawler request. File and URL chunks have an empty public metadata view for retrieval and can match an absence predicate.

## Query over MCP

Connect from the private Docker network to `http://rag_backend/mcp` using
Streamable HTTP and an `Authorization: Bearer <service JWT>` header. The
`query_search` tool requires `rag:query` and the same exact dataset grant as
`POST /v1/query`. Pass the REST request object under `request` in the tool
arguments.

```json
{
  "request": {
    "dataset_id": "design",
    "query": "What is interaction design?",
    "generate": false,
    "top_k": 5
  }
}
```

The tool returns the same structured hits, graph facts, optional answer, and
retrieval diagnostics as REST. The same connection also offers
[`submit_document`](direct_text_ingestion.md#submit-through-local-mcp) for
services with `rag:ingest`.
