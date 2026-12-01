"""Remote reranking through the LiteLLM Python SDK."""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from functools import cache
import logging
from threading import Lock
from typing import TYPE_CHECKING

import litellm
from litellm.llms.custom_httpx.http_handler import (
    HTTPHandler,
    _default_cached_client_timeout,
)
from litellm.types.rerank import RerankResponse

if TYPE_CHECKING:
    import httpx

_MAX_REDIRECTS = 5
_rerank_in_progress = ContextVar("rerank_in_progress", default=False)
_sdk_cache_lock = Lock()


class _RerankLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not _rerank_in_progress.get()


# The SDK's rerank error log can include the upstream response body.
logging.getLogger("LiteLLM").addFilter(_RerankLogFilter())
litellm.suppress_debug_info = True


class _RerankRedirectRefused(ValueError):
    # LiteLLM otherwise maps exceptions without an HTTP status to retryable 5xx.
    status_code = 400


def _check_redirect(request: httpx.Request) -> None:
    if not _rerank_in_progress.get():
        return
    url = request.url
    origin = (url.scheme, url.host, url.port)
    # HTTPX copies extensions onto each redirect request before this hook runs.
    first_origin, hops = request.extensions.get("rawki_rerank_origin", (origin, 0))
    if origin != first_origin or url.userinfo:
        raise _RerankRedirectRefused("Rerank request must stay on its original origin")
    if hops > _MAX_REDIRECTS:
        raise _RerankRedirectRefused("Rerank redirect limit exceeded")
    request.extensions["rawki_rerank_origin"] = (first_origin, hops + 1)


class _RerankHTTPHandler(HTTPHandler):
    def create_client(self) -> httpx.Client:
        client = super().create_client()
        client.event_hooks["request"].append(_check_redirect)
        return client


@cache
def _rerank_http_handler() -> HTTPHandler:
    return _RerankHTTPHandler(timeout=_default_cached_client_timeout())


def rerank_with_sdk(*, model: str, **kwargs) -> RerankResponse:
    """Use LiteLLM provider routing with bounded same-origin HTTP redirects."""
    if (
        model.startswith("together_ai/")
        or kwargs.get("custom_llm_provider") == "together_ai"
    ):
        # LiteLLM 1.106.4's Together reranker ignores the `client` argument and
        # looks up the default synchronous handler. Keep that entry guarded across
        # calls, without imposing RAWKI's policy on other SDK users of the client.
        client_cache = litellm.in_memory_llm_clients_cache
        cache_key = "httpx_client"
        with _sdk_cache_lock:
            if not isinstance(client_cache.get_cache(cache_key), _RerankHTTPHandler):
                client = _RerankHTTPHandler(timeout=_default_cached_client_timeout())
                client_cache.delete_cache(
                    client_cache.update_cache_key_with_event_loop(cache_key)
                )
                client_cache.set_cache(cache_key, client, ttl=float("inf"))
                if client_cache.get_cache(cache_key) is not client:
                    raise _RerankRedirectRefused("Cannot register guarded SDK client")

    token = _rerank_in_progress.set(True)
    try:
        return litellm.rerank(model=model, client=_rerank_http_handler(), **kwargs)
    finally:
        _rerank_in_progress.reset(token)


class LiteLLMReranker:
    """Rerank text documents using a LiteLLM-supported remote provider.

    Create this adapter once for a model, then reuse it across requests.
    API keys are resolved by LiteLLM from the provider's environment settings.
    """

    def __init__(
        self,
        model: str,
        *,
        rerank_fn: Callable[..., RerankResponse] | None = None,
        fallback_model: str | None = None,
    ) -> None:
        if not model.strip():
            raise ValueError("model must be non-empty")
        if fallback_model is not None and (
            not fallback_model.strip() or fallback_model == model
        ):
            raise ValueError(
                "fallback_model must be non-empty and different from primary"
            )
        self.model = model
        self.fallback_model = fallback_model
        # Allow injecting a fake SDK call in unit tests.
        self._rerank_fn = rerank_fn if rerank_fn is not None else rerank_with_sdk

    def rerank(
        self,
        query: str,
        documents: list[str],
        top_n: int | None = None,
    ) -> RerankResponse:
        """Return the provider's relevance scores and original document indices.

        ``top_n`` limits the number of returned rankings (LiteLLM semantics).
        The caller separately decides how many hits to send for reranking.
        """
        if top_n is not None and top_n <= 0:
            raise ValueError("top_n must be positive when supplied")
        if not documents:
            return RerankResponse(results=[])

        arguments = dict(
            query=query, documents=documents, top_n=top_n, return_documents=False
        )
        try:
            response = self._call(self.model, arguments)
        except (
            litellm.APIConnectionError,
            litellm.Timeout,
            litellm.RateLimitError,
            litellm.InternalServerError,
            litellm.BadGatewayError,
            litellm.ServiceUnavailableError,
        ) as exc:
            original = exc.__cause__ or exc.__context__
            original_status = getattr(original, "status_code", None)
            if (
                self.fallback_model is None
                or isinstance(original, ValueError)
                or (isinstance(original_status, int) and 200 <= original_status < 300)
            ):
                raise
            # One direct attempt outside the primary try: never recurse or chain.
            # The injected transport retains gateway, key, timeout and retry options.
            # SDK exceptions may contain secrets, so do not log their contents.
            response = self._call(self.fallback_model, arguments)
        if not isinstance(response, RerankResponse):
            raise TypeError("LiteLLM rerank must return RerankResponse")
        return response

    def _call(self, model: str, arguments: dict) -> RerankResponse:
        token = _rerank_in_progress.set(True)
        try:
            return self._rerank_fn(model=model, **arguments)
        finally:
            _rerank_in_progress.reset(token)
