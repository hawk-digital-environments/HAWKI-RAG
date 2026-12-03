# Reranking clients

This package provides synchronous LiteLLM SDK and CrossEncoder clients. FastAPI
selects a client when `RAG_BACKEND_QUERY_RERANKER=external`. The dataset grant and
metadata filters are applied before retrieval passes candidates to the reranker.

| `RERANKER_PROVIDER` | Model and connection |
| --- | --- |
| `cohere` (default), `legacy_http` | Existing HTTP contract. Set `RERANKER_API_URL`, `RERANKER_API_DIALECT`, and `RERANKER_MODEL`. Use `RERANKER_API_KEY` if required. |
| `litellm` | SDK inference. Set `RERANKER_MODEL` to `provider/model` and supply credentials for that provider. |
| `local` | In-process CrossEncoder. Set `RAG_RERANKER_MODEL` and install the local CPU or GPU extra. The default is `mixedbread-ai/mxbai-rerank-base-v1`. |

## SDK configuration

The SDK can call a provider directly. These examples use provider-issued keys.

| `RERANKER_MODEL` | Credential |
| --- | --- |
| `cohere/rerank-v3.5` | `COHERE_API_KEY` |
| `jina_ai/jina-reranker-v3` | `JINA_AI_API_KEY` |
| `voyage/rerank-2.5` | `VOYAGE_API_KEY` |
| `together_ai/<model>` | `TOGETHERAI_API_KEY` |

For an existing LiteLLM gateway, use `RERANKER_MODEL=litellm_proxy/<alias>`,
`LITELLM_PROXY_API_BASE`, and `LITELLM_PROXY_API_KEY`. The base may include a
trailing `/v1`. The embedding and generation gateway has separate settings.
The SDK works without a local LiteLLM service.

`RERANKER_FALLBACK_MODEL` defaults to disabled. An explicit, distinct
`litellm_proxy/<alias>` on the same gateway gets one attempt after a connection
failure, timeout, rate limit, or upstream server error. Both aliases use the same
credentials. Authentication, configuration, and malformed responses bypass
fallback. SDK reranking disables automatic retries and uses a 30-second request
timeout. When reranking fails, the retrieval stage keeps its original ordering.

The gateway can route an alias to its configured provider internally. A client
HTTP redirect is a separate operation. SDK reranking follows up to five
redirects within the original scheme, hostname and effective port. A redirect
refused by this policy does not trigger a model fallback.

Remote reranking sends the query and candidate text to the configured provider.
Select a route approved for the datasets served by this backend. The live
readiness command also sends a fixed synthetic rerank request and may incur
provider usage charges. With a gateway fallback configured, a healthy fallback
can satisfy the reranker probe.

## In-process CrossEncoder

For a local FastAPI image, set `RAG_BACKEND_RERANKER_EXTRA=local-reranker-cpu`
and rebuild `rag_backend`. For a supported Linux NVIDIA host, select
`local-reranker-gpu` and include `docker-compose-gpu-override.yml` so the backend
gets a device reservation. The CPU and GPU extras resolve separate Torch wheels.
The default backend image requires neither extra. FastAPI loads the configured
local model and checks synthetic inference at startup. The readiness command
checks the serving backend at `http://127.0.0.1/v1/health` without loading another
model. Set `RAG_BACKEND_LOCAL_HEALTH_URL` if the readiness command runs separately
from the backend or the backend listens on a different port.

For package development in the `python_rag` workspace, the corresponding package
extras are `local-cpu` and `local-gpu`. See [benchmark commands](../../benchmarks/rerank/README.md)
for deterministic and opt-in model runs.

For a cached-weight smoke test, sync the package's `local-cpu` extra and run
`RAWKI_LOCAL_RERANKER_SMOKE=1 .venv/bin/python -m pytest packages/reranking/tests/integration`
from `python_rag`. The test requires the Mixedbread model in the Hugging Face
cache and runs offline. The standalone HTTP service supports optional startup
inference through `HAWKI_RERANKER_PRELOAD=true`; the default loads on demand.

For a supported AWS-backed SDK route, inject `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` into the inference client. Temporary credentials also use `AWS_SESSION_TOKEN`. The SDK can read `AWS_REGION` or `AWS_DEFAULT_REGION`. The Compose backend adapter accepts these optional values. A separately managed gateway owns its own cloud credentials.
