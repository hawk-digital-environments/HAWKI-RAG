"""Compose the selected reranker without making an inference request."""

import os
from collections.abc import Mapping
from functools import partial
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from hawki_reranking.litellm_reranker import LiteLLMReranker
    from hawki_reranking.local_reranker import LocalReranker


_COHERE_DIALECT_PROVIDERS = frozenset(
    {"cohere", "litellm_proxy", "bedrock", "infinity", "together_ai"}
)


def _gateway_base(url: str) -> str:
    parts = urlsplit(url)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
    ):
        raise ValueError("LITELLM_PROXY_API_BASE must be an HTTP(S) gateway URL")
    return url.rstrip("/").removesuffix("/v1")


def _validate_sdk_model(model: str, api_base: str | None, api_key: str | None) -> None:
    import litellm
    from litellm.types.utils import LlmProviders
    from litellm.utils import ProviderConfigManager

    try:
        _, provider, _, _ = litellm.get_llm_provider(
            model=model, api_base=api_base, api_key=api_key
        )
        config = ProviderConfigManager.get_provider_rerank_config(
            model, LlmProviders(provider), api_base, []
        )
    except Exception as exc:
        raise ValueError(
            f"LiteLLM cannot resolve the reranker model ({type(exc).__name__})"
        ) from None
    if config is None or (
        isinstance(config, (litellm.CohereRerankConfig, litellm.CohereRerankV2Config))
        and provider not in _COHERE_DIALECT_PROVIDERS
    ):
        raise ValueError("The configured LiteLLM provider does not support reranking")


def build_document_reranker(
    env: Mapping[str, str] | None = None,
    *,
    timeout: float = 30,
) -> "LiteLLMReranker | LocalReranker | None":
    """Return an in-process reranker, or select the existing HTTP path."""
    source = os.environ if env is None else env
    provider = source.get("RERANKER_PROVIDER", "cohere").strip().lower() or "cohere"
    if provider in {"cohere", "legacy_http"}:
        return None
    if provider == "local":
        from hawki_reranking.local_reranker import LocalReranker

        model = source.get("RAG_RERANKER_MODEL", "").strip()
        return LocalReranker(model) if model else LocalReranker()
    if provider != "litellm":
        raise ValueError(
            "RERANKER_PROVIDER must be cohere, legacy_http, local, or litellm"
        )

    from hawki_reranking.litellm_reranker import LiteLLMReranker, rerank_with_sdk

    model = source.get("RERANKER_MODEL", "").strip()
    prefix, _, name = model.partition("/")
    if not prefix or not name:
        raise ValueError("RERANKER_MODEL must use provider/model syntax")

    fallback = source.get("RERANKER_FALLBACK_MODEL", "").strip()
    fallback = None if fallback.lower() in {"", "none"} else fallback
    if fallback and (
        prefix != "litellm_proxy"
        or not fallback.startswith("litellm_proxy/")
        or not fallback.removeprefix("litellm_proxy/")
    ):
        raise ValueError("Primary and fallback must use the same LiteLLM gateway")

    api_base = None
    api_key = None
    options = {"timeout": timeout, "num_retries": 0, "max_retries": 0}
    if prefix == "litellm_proxy":
        api_base = _gateway_base(source.get("LITELLM_PROXY_API_BASE", "").strip())
        api_key = source.get("LITELLM_PROXY_API_KEY", "").strip()
        if not api_key:
            raise ValueError("LiteLLM gateway reranking requires LITELLM_PROXY_API_KEY")
        options.update(api_base=api_base, api_key=api_key)

    _validate_sdk_model(model, api_base, api_key)
    if fallback:
        _validate_sdk_model(fallback, api_base, api_key)
    return LiteLLMReranker(
        model,
        fallback_model=fallback,
        rerank_fn=partial(rerank_with_sdk, **options),
    )
