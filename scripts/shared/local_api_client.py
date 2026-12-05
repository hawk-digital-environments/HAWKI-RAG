"""Connect RAWKI operator tools to the local stack or a managed deployment."""

from __future__ import annotations

import base64
import http.client
import json
import os
from pathlib import Path
import re
import ssl
from threading import Lock
from typing import TYPE_CHECKING, Literal
from urllib.parse import urlencode, urlsplit

if TYPE_CHECKING:
    from httpx import Request

LOCAL_API_URL = "http://127.0.0.1:18080/v1"
ISSUER_PORT = 18443
MATERIAL = Path.home() / ".local/share/rawki"
Access = Literal["query", "ingest", "management"]
_CLIENTS = {
    "query": ("hawki-service", "hawki-client.secret", "rag:query"),
    "ingest": ("rag-management", "management-client.secret", "rag:query rag:ingest"),
    "management": (
        "rag-management",
        "management-client.secret",
        "rag:query rag:ingest rag:datasets:manage",
    ),
}
_tokens: dict[Access, str] = {}
_token_lock = Lock()


class ServiceTokenError(Exception):
    """A safe, user-facing error acquiring or reading a service token."""


def api_url() -> str:
    url = os.getenv("RAWKI_API_BASE_URL", "").strip().rstrip("/")
    if not url and "RAWKI_API_TOKEN_FILE" not in os.environ:
        return LOCAL_API_URL
    try:
        parts = urlsplit(url)
        valid = (
            parts.scheme in {"http", "https"}
            and parts.hostname
            and parts.port != 0
            and parts.path == "/v1"
            and not any(char.isspace() for char in url)
            and parts.username is None
            and parts.password is None
            and not (parts.query or parts.fragment)
        )
    except ValueError:
        valid = False
    if not valid:
        raise SystemExit("Set RAWKI_API_BASE_URL to an HTTP(S) API URL ending in /v1.")
    return url


def _read_credential(path: Path, label: str) -> str:
    try:
        credential = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        raise ServiceTokenError(f"Cannot read {label}.") from None
    if not credential or not credential.isascii() or not credential.isprintable():
        raise ServiceTokenError(f"Invalid {label}.")
    if any(char.isspace() for char in credential):
        raise ServiceTokenError(f"Invalid {label}.")
    return credential


def _request_local_token(access: Access) -> str:
    client, filename, scope = _CLIENTS[access]
    secret = _read_credential(
        MATERIAL / filename, "the provisioned RAWKI client credential"
    )
    auth = base64.b64encode(f"{client}:{secret}".encode()).decode("ascii")
    try:
        tls = ssl.create_default_context(cafile=str(MATERIAL / "issuer" / "ca.pem"))
        # The provisioned certificate already includes the loopback IP.
        issuer = http.client.HTTPSConnection(
            "127.0.0.1", ISSUER_PORT, timeout=5, context=tls
        )
        try:
            issuer.request(
                "POST",
                "/token",
                urlencode({"grant_type": "client_credentials", "scope": scope}),
                {
                    "Authorization": "Basic " + auth,
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
            with issuer.getresponse() as response:
                if response.status != 200:
                    raise ServiceTokenError(
                        f"Local RAWKI issuer rejected the token request (HTTP {response.status})."
                    )
                body = response.read(8193)
                if len(body) > 8192:
                    raise ValueError
                payload = json.loads(body)
        finally:
            issuer.close()
    except (OSError, http.client.HTTPException):
        raise ServiceTokenError(
            "Cannot reach or verify the local RAWKI issuer. Check make health."
        ) from None
    except (ValueError, RecursionError):
        raise ServiceTokenError(
            "Invalid response from the local RAWKI issuer."
        ) from None
    if isinstance(payload, dict):
        token = payload.get("access_token")
        if (
            payload.get("token_type") == "Bearer"
            and isinstance(token, str)
            and re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){2}", token)
        ):
            # A pre-upgrade issuer may still return a five-minute token.
            encoded = token.split(".")[1]
            try:
                claims = json.loads(
                    base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
                )
            except (ValueError, RecursionError):
                raise ServiceTokenError(
                    "Invalid response from the local RAWKI issuer."
                ) from None
            if isinstance(claims, dict) and claims.get("exp") == 253402300799:
                return token
            raise ServiceTokenError("Unexpected local RAWKI token expiry. Run make up.")
    raise ServiceTokenError("Invalid response from the local RAWKI issuer.")


def service_headers(access: Access = "query") -> dict[str, str]:
    """Read a managed token or acquire the scoped local token once per process."""
    filename = os.getenv("RAWKI_API_TOKEN_FILE")
    if filename is not None:
        if not filename:
            raise ServiceTokenError("RAWKI_API_TOKEN_FILE is empty.")
        token = _read_credential(Path(filename), "the external RAWKI service JWT file")
    else:
        if api_url() != LOCAL_API_URL:
            raise ServiceTokenError(
                "Set RAWKI_API_TOKEN_FILE for a managed RAWKI endpoint."
            )
        with _token_lock:
            if access not in _tokens:
                _tokens[access] = _request_local_token(access)
            token = _tokens[access]
    return {"Authorization": f"Bearer {token}"}


def management_auth(request: Request) -> Request:
    """Attach current management credentials to an outgoing HTTPX request."""
    if "RAWKI_API_TOKEN_FILE" not in os.environ and not str(request.url).startswith(
        LOCAL_API_URL + "/"
    ):
        raise ServiceTokenError("Local RAWKI tokens may only be sent to the local API.")
    request.headers.update(service_headers("management"))
    return request
