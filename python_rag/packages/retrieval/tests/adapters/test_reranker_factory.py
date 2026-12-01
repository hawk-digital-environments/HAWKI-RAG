import json

import httpx
import pytest

from hawki_rag_retrieval.adapters.reranker_factory import build_document_reranker


@pytest.mark.parametrize(
    "model",
    [
        "cohere/rerank-v3.5",
        "jina_ai/jina-reranker-v3",
        "voyage/rerank-2.5",
        "huggingface/BAAI/bge-reranker-base",
        "together_ai/some-reranker",
        "infinity/mixedbread-ai/mxbai-rerank-base-v1",
    ],
)
def test_native_rerank_provider_requires_no_gateway(model):
    reranker = build_document_reranker(
        {"RERANKER_PROVIDER": "litellm", "RERANKER_MODEL": model}
    )
    assert reranker.model == model
    assert reranker.fallback_model is None


@pytest.mark.parametrize("provider", ["cohere", "legacy_http", "LEGACY_HTTP"])
def test_http_provider_uses_existing_transport(provider):
    assert build_document_reranker({"RERANKER_PROVIDER": provider}) is None


@pytest.mark.parametrize(
    ("config", "error"),
    [
        ({"RERANKER_MODEL": "plain-model"}, "provider/model"),
        ({"RERANKER_MODEL": "openai/gpt-4o"}, "does not support reranking"),
        ({"RERANKER_MODEL": "ollama/mxbai-rerank"}, "does not support reranking"),
        ({"RERANKER_MODEL": "local/model"}, "cannot resolve"),
        ({"RERANKER_FALLBACK_MODEL": "cohere/rerank-v3.5"}, "same LiteLLM gateway"),
        (
            {"LITELLM_PROXY_API_BASE": "https://user:pass@gateway.invalid/v1"},
            "gateway URL",
        ),
        ({"LITELLM_PROXY_API_KEY": ""}, "LITELLM_PROXY_API_KEY"),
        ({"RERANKER_FALLBACK_MODEL": "litellm_proxy/main"}, "different from primary"),
    ],
)
def test_invalid_sdk_configuration_fails_before_network(config, error):
    with pytest.raises(ValueError, match=error):
        build_document_reranker(
            {
                "RERANKER_PROVIDER": "litellm",
                "RERANKER_MODEL": "litellm_proxy/main",
                "LITELLM_PROXY_API_BASE": "https://gateway.invalid/v1",
                "LITELLM_PROXY_API_KEY": "synthetic",
                **config,
            }
        )


@pytest.mark.parametrize(
    ("model", "key_env", "url", "response_key"),
    [
        (
            "cohere/rerank-v3.5",
            "COHERE_API_KEY",
            "https://api.cohere.com/v2/rerank",
            "results",
        ),
        (
            "jina_ai/jina-reranker-v3",
            "JINA_AI_API_KEY",
            "https://api.jina.ai/v1/rerank",
            "results",
        ),
        (
            "voyage/rerank-2.5",
            "VOYAGE_API_KEY",
            "https://api.voyageai.com/v1/rerank",
            "data",
        ),
        (
            "litellm_proxy/synthetic",
            None,
            "https://gateway.invalid/v1/rerank",
            "results",
        ),
    ],
)
def test_sdk_sends_document_indices_through_provider_wire_contract(
    monkeypatch, model, key_env, url, response_key
):
    if key_env:
        monkeypatch.setenv(key_env, "synthetic-key")
    calls = []

    def send(_client, request, **_kwargs):
        calls.append(request)
        return httpx.Response(
            200,
            request=request,
            json={response_key: [{"index": 0, "relevance_score": 0.9}]},
        )

    monkeypatch.setattr(httpx.Client, "send", send)
    reranker = build_document_reranker(
        {
            "RERANKER_PROVIDER": "litellm",
            "RERANKER_MODEL": model,
            "LITELLM_PROXY_API_BASE": "https://gateway.invalid/v1/",
            "LITELLM_PROXY_API_KEY": "synthetic-key",
        }
    )
    assert reranker.rerank("topic", ["candidate"], 1).results == [
        {"index": 0, "relevance_score": 0.9}
    ]
    assert len(calls) == 1
    assert str(calls[0].url) == url
    assert calls[0].headers["Authorization"] == "Bearer synthetic-key"
    body = json.loads(calls[0].content)
    assert body["model"] == model.split("/", 1)[1]
    assert body["documents"] == ["candidate"]


@pytest.mark.parametrize("suffix", ["", "/", "/v1", "/v1/"])
def test_gateway_url_forms_resolve_to_one_rerank_endpoint(monkeypatch, suffix):
    def send(_client, request, **_kwargs):
        assert str(request.url) == "https://gateway.invalid/v1/rerank"
        return httpx.Response(200, request=request, json={"results": []})

    monkeypatch.setattr(httpx.Client, "send", send)
    reranker = build_document_reranker(
        {
            "RERANKER_PROVIDER": "litellm",
            "RERANKER_MODEL": "litellm_proxy/synthetic",
            "LITELLM_PROXY_API_BASE": f"https://gateway.invalid{suffix}",
            "LITELLM_PROXY_API_KEY": "synthetic-key",
        }
    )
    assert reranker.rerank("topic", ["candidate"], 1).results == []


def test_sdk_does_not_log_gateway_body_or_retry_malformed_success(monkeypatch, caplog):
    calls = []

    def send(_client, request, **_kwargs):
        calls.append(request)
        return httpx.Response(200, request=request, text="private-response-marker")

    monkeypatch.setattr(httpx.Client, "send", send)
    reranker = build_document_reranker(
        {
            "RERANKER_PROVIDER": "litellm",
            "RERANKER_MODEL": "litellm_proxy/synthetic",
            "RERANKER_FALLBACK_MODEL": "litellm_proxy/fallback",
            "LITELLM_PROXY_API_BASE": "https://gateway.invalid/v1/",
            "LITELLM_PROXY_API_KEY": "synthetic-key",
        }
    )
    from hawki_reranking.litellm_reranker import litellm

    with pytest.raises(litellm.APIError):
        reranker.rerank("topic", ["candidate"], 1)
    assert len(calls) == 1
    assert "private-response-marker" not in caplog.text


@pytest.fixture
def mock_sdk_transport(monkeypatch):
    from hawki_reranking import litellm_reranker
    from litellm.caching.llm_caching_handler import LLMClientCache
    from litellm.llms.custom_httpx.http_handler import HTTPHandler

    monkeypatch.setattr(
        litellm_reranker.litellm, "in_memory_llm_clients_cache", LLMClientCache()
    )
    original_factory = litellm_reranker._rerank_http_handler
    original_factory.cache_clear()

    def install(respond):
        def create(handler):
            return httpx.Client(
                transport=httpx.MockTransport(respond),
                follow_redirects=handler.follow_redirects,
            )

        monkeypatch.setattr(HTTPHandler, "create_client", create)

    yield install
    original_factory.cache_clear()


def _gateway_reranker(fallback="litellm_proxy/fallback"):
    return build_document_reranker(
        {
            "RERANKER_PROVIDER": "litellm",
            "RERANKER_MODEL": "litellm_proxy/primary",
            "RERANKER_FALLBACK_MODEL": fallback,
            "LITELLM_PROXY_API_BASE": "https://gateway.invalid/v1/",
            "LITELLM_PROXY_API_KEY": "synthetic-key",
        }
    )


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_sdk_preserves_trusted_redirect_semantics(mock_sdk_transport, status):
    seen = []

    def respond(request):
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(
                status, headers={"Location": "https://gateway.invalid:443/rerank"}
            )
        return httpx.Response(
            200, json={"results": [{"index": 0, "relevance_score": 0.9}]}
        )

    mock_sdk_transport(respond)
    assert _gateway_reranker().rerank("query", ["document"], 1).results[0]["index"] == 0
    assert [row.url.path for row in seen] == ["/v1/rerank", "/rerank"]
    assert all(row.headers["Authorization"] == "Bearer synthetic-key" for row in seen)
    assert all(row.extensions["timeout"]["read"] == 30 for row in seen)
    if status in {307, 308}:
        assert seen[1].method == "POST"
        assert seen[1].content == seen[0].content
    else:
        assert seen[1].method == "GET"
        assert seen[1].content == b""


@pytest.mark.parametrize(
    ("status", "target"),
    [
        (301, "https://other.invalid/rerank"),
        (302, "https://gateway.invalid:444/rerank"),
        (307, "//other.invalid/rerank"),
        (308, "http://gateway.invalid/rerank"),
        (308, "https://user@gateway.invalid/rerank"),
    ],
)
def test_sdk_refuses_untrusted_redirect_without_fallback(
    mock_sdk_transport, status, target
):
    from hawki_reranking.litellm_reranker import litellm

    seen = []

    def respond(request):
        seen.append(request.url)
        return httpx.Response(status, headers={"Location": target})

    mock_sdk_transport(respond)
    with pytest.raises(litellm.BadRequestError, match="original origin"):
        _gateway_reranker().rerank("query", ["document"], 1)
    assert seen == [httpx.URL("https://gateway.invalid/v1/rerank")]


def test_sdk_redirect_loop_is_bounded_without_fallback(mock_sdk_transport):
    from hawki_reranking.litellm_reranker import litellm

    seen = []

    def respond(request):
        seen.append(json.loads(request.content)["model"])
        return httpx.Response(307, headers={"Location": "/v1/rerank"})

    mock_sdk_transport(respond)
    with pytest.raises(litellm.BadRequestError, match="redirect limit"):
        _gateway_reranker().rerank("query", ["document"], 1)
    assert seen == ["primary"] * 6


def test_sdk_model_fallback_keeps_the_gateway_origin(mock_sdk_transport):
    seen = []

    def respond(request):
        seen.append((request.url, json.loads(request.content)["model"]))
        if len(seen) == 1:
            return httpx.Response(503, json={"error": "unavailable"})
        return httpx.Response(200, json={"results": []})

    mock_sdk_transport(respond)
    assert _gateway_reranker().rerank("query", ["document"], 1).results == []
    gateway = httpx.URL("https://gateway.invalid/v1/rerank")
    assert seen == [(gateway, "primary"), (gateway, "fallback")]


@pytest.mark.parametrize(
    ("model", "key_env", "host"),
    [
        ("cohere/rerank-v3.5", "COHERE_API_KEY", "api.cohere.com"),
        ("jina_ai/jina-reranker-v3", "JINA_AI_API_KEY", "api.jina.ai"),
        ("voyage/rerank-2.5", "VOYAGE_API_KEY", "api.voyageai.com"),
        ("together_ai/reranker", "TOGETHERAI_API_KEY", "api.together.ai"),
    ],
)
def test_sdk_direct_dispatch_also_checks_redirects(
    monkeypatch, mock_sdk_transport, model, key_env, host
):
    from hawki_reranking.litellm_reranker import litellm

    seen = []

    def respond(request):
        seen.append(request.url.host)
        return httpx.Response(308, headers={"Location": "https://other.invalid/rerank"})

    monkeypatch.setenv(key_env, "synthetic-key")
    mock_sdk_transport(respond)
    reranker = build_document_reranker(
        {"RERANKER_PROVIDER": "litellm", "RERANKER_MODEL": model}
    )
    with pytest.raises(litellm.BadRequestError, match="original origin"):
        reranker.rerank("query", ["document"], 1)
    assert seen == [host]


def test_together_sdk_keeps_same_origin_redirect_support(
    monkeypatch, mock_sdk_transport
):
    seen = []

    def respond(request):
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(307, headers={"Location": "/rerank"})
        return httpx.Response(
            200, json={"results": [{"index": 0, "relevance_score": 0.9}]}
        )

    monkeypatch.setenv("TOGETHERAI_API_KEY", "synthetic-key")
    mock_sdk_transport(respond)
    reranker = build_document_reranker(
        {"RERANKER_PROVIDER": "litellm", "RERANKER_MODEL": "together_ai/reranker"}
    )
    assert reranker.rerank("query", ["document"], 1).results[0]["index"] == 0
    assert [str(row.url) for row in seen] == [
        "https://api.together.ai/v1/rerank",
        "https://api.together.ai/rerank",
    ]
    assert seen[0].content == seen[1].content
