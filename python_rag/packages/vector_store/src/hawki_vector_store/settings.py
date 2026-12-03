"""Settings for the Qdrant vector-store adapter."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import SplitResult, urlsplit


@dataclass(frozen=True)
class QdrantSettings:
    scheme: str
    host: str
    port: int | None
    collection: str
    api_key: str | None
    timeout: float
    max_attempts: int
    retry_attempts_by_operation: dict[str, int] = field(default_factory=dict)
    path_prefix: str = ""

    @property
    def base_url(self) -> str:
        host = self.host
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        port = f":{self.port}" if self.port is not None else ""
        return f"{self.scheme}://{host}{port}{self.path_prefix}"


@dataclass(frozen=True)
class QdrantHTTPSettings:
    log_latency: bool
    search_all: bool
    search_all_per_collection: int
    fallback_all: bool
    fallback_per_collection: int
    upsert_timeout: float
    search_timeout: float
    count_timeout: float
    delete_timeout: float
    text_timeout: float
    text_fallback_terms: int
    text_scroll_hard_cap: int
    text_scroll_batch: int


def _qdrant_endpoint(source: Mapping[str, str]) -> SplitResult:
    """Resolve the shared HTTP destination, including older component overrides."""
    url = (source.get("QDRANT_HTTP_URL") or "").strip().rstrip("/")
    if not url or any(
        source.get(name) for name in ("QDRANT_SCHEME", "QDRANT_HOST", "QDRANT_PORT")
    ):
        host = source.get("QDRANT_HOST") or "qdrant"
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        port = _int_env("QDRANT_PORT", 6333, env=source)
        legacy = f"{source.get('QDRANT_SCHEME') or 'http'}://{host}:{port}"
        if url and url != legacy:
            raise ValueError("Runtime Qdrant destinations conflict")
        url = legacy
    try:
        parts = urlsplit(url)
        if (
            parts.scheme in {"http", "https"}
            and parts.hostname
            and parts.port != 0
            and parts.username is None
            and parts.password is None
            and not parts.query
            and not parts.fragment
            and "\\" not in url
            and not any(ord(char) <= 32 or ord(char) == 127 for char in url)
        ):
            return parts
    except ValueError:
        pass
    raise ValueError("Invalid Qdrant HTTP endpoint")


def qdrant_settings_from_env(env=None) -> QdrantSettings:
    source = os.environ if env is None else env
    default_attempts = _int_env("QDRANT_RETRY_ATTEMPTS", 3, env=source)
    upsert_attempts = _int_env(
        "QDRANT_RETRY_ATTEMPTS_UPSERT", default_attempts, env=source
    )
    delete_attempts = _int_env(
        "QDRANT_RETRY_ATTEMPTS_DELETE", default_attempts, env=source
    )
    count_attempts = _int_env(
        "QDRANT_RETRY_ATTEMPTS_COUNT", default_attempts, env=source
    )
    search_attempts = _int_env(
        "QDRANT_RETRY_ATTEMPTS_SEARCH", default_attempts, env=source
    )
    scroll_attempts = _int_env(
        "QDRANT_RETRY_ATTEMPTS_SCROLL", default_attempts, env=source
    )
    collection_read_attempts = _int_env(
        "QDRANT_RETRY_ATTEMPTS_READ", default_attempts, env=source
    )
    collection_create_attempts = _int_env(
        "QDRANT_RETRY_ATTEMPTS_COLLECTION_CREATE", default_attempts, env=source
    )
    endpoint = _qdrant_endpoint(source)
    return QdrantSettings(
        scheme=endpoint.scheme,
        host=endpoint.hostname or "",
        port=endpoint.port,
        path_prefix=endpoint.path,
        collection=source.get("QDRANT_COLLECTION", "").strip(),
        api_key=source.get("QDRANT_API_KEY"),
        timeout=_float_env("QDRANT_TIMEOUT", 30.0, env=source),
        max_attempts=default_attempts,
        retry_attempts_by_operation={
            "qdrant.upsert_points": upsert_attempts,
            "qdrant.delete_by_filter": delete_attempts,
            "qdrant.points.count": count_attempts,
            "qdrant.points.search": search_attempts,
            "qdrant.points.scroll": scroll_attempts,
            "qdrant.collections.get": collection_read_attempts,
            "qdrant.collections.list": collection_read_attempts,
            "qdrant.collections.create": collection_create_attempts,
        },
    )


def qdrant_http_settings_from_env(
    base_timeout: float | None = None,
) -> QdrantHTTPSettings:
    fallback_timeout = 30.0 if base_timeout is None else float(base_timeout)
    return QdrantHTTPSettings(
        log_latency=_bool_env("QDRANT_LOG_LATENCY"),
        search_all=_bool_env("QDRANT_SEARCH_ALL"),
        search_all_per_collection=_int_env("QDRANT_SEARCH_ALL_PER_COLLECTION", 0),
        fallback_all=_bool_env("QDRANT_FALLBACK_ALL", True),
        fallback_per_collection=_int_env("QDRANT_FALLBACK_PER_COLLECTION", 0),
        upsert_timeout=_float_env("QDRANT_UPSERT_TIMEOUT", fallback_timeout),
        search_timeout=_float_env("QDRANT_SEARCH_TIMEOUT", fallback_timeout),
        count_timeout=_float_env("QDRANT_COUNT_TIMEOUT", fallback_timeout),
        delete_timeout=_float_env("QDRANT_DELETE_TIMEOUT", fallback_timeout),
        text_timeout=_float_env("QDRANT_SEARCH_TIMEOUT", fallback_timeout),
        text_fallback_terms=_int_env("QDRANT_TEXT_FALLBACK_TERMS", 3),
        text_scroll_hard_cap=_int_env("QDRANT_TEXT_SCROLL_HARD_CAP", 50000),
        text_scroll_batch=_int_env("QDRANT_TEXT_SCROLL_BATCH", 256),
    )


def _bool_env(name: str, default: bool = False) -> bool:
    """Parse common truthy env values with a fallback default."""
    value = os.environ.get(name)
    if value is None:
        return default
    return value.lower() in ("1", "true", "yes", "on")


def _int_env(name: str, default: int, *, env=None) -> int:
    source = os.environ if env is None else env
    try:
        return int(source.get(name, default))
    except Exception:
        return default


def _float_env(name: str, default: float, *, env=None) -> float:
    source = os.environ if env is None else env
    try:
        return float(source.get(name, default))
    except Exception:
        return default
