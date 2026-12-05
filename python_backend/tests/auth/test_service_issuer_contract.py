"""Verify service issuer output using the Python JWT/JWKS boundary."""

import asyncio
import base64
import hashlib
from pathlib import Path
import runpy
from types import SimpleNamespace

import httpx
import pytest
import jwt

from hawki_backend.auth.errors import AuthenticationError, AuthFailureReason
from hawki_backend.auth.jwks import JwksKeyProvider
from hawki_backend.auth.jwt import JwtAuthenticator
from hawki_backend.auth.models import PrincipalKind
from hawki_backend.authorization import InMemoryGrantReader, LocalGrantPolicy
from hawki_backend.main import create_app
from hawki_backend.settings import AuthSettings, load_auth_settings

from .conftest import JwksTransport, key_set

_TIME = 1_793_620_800


def _mint(key: object, variant: str) -> str:
    """Sign with an ephemeral test key; no service/user identity or stored credential."""
    issued = _TIME - (120 if variant == "expired" else 0)
    claims = {
        "iss": "https://wrong.example.test"
        if variant == "issuer"
        else "https://issuer.example.test",
        "aud": "wrong-audience" if variant == "audience" else "hawki-backend",
        "sub": "service:hawki-service",
        "client_id": "unknown-client" if variant == "client" else "hawki-service",
        "tenant_id": "default",
        "iat": issued,
        "nbf": issued,
        "exp": issued + 60,
        "jti": "ephemeral-test",
        "scope": "rag:query",
    }
    if variant == "scope":
        claims.pop("scope")
    return jwt.encode(
        claims,
        key,
        algorithm="RS256",
        headers={"kid": "unknown-key" if variant == "kid" else "service-test-key"},
    )


def _verifier(
    jwk: dict[str, str], *, settings: AuthSettings | None = None, now: int = _TIME
) -> JwtAuthenticator:
    """Resolve the public test JWK through the real HTTPS JWKS parser."""
    settings = settings or AuthSettings(
        issuer="https://issuer.example.test",
        audience="hawki-backend",
        jwks_url="https://issuer.example.test/.well-known/jwks.json",
        clients={"hawki-service": PrincipalKind.SERVICE},
        algorithms=("RS256",),
        max_token_ttl_seconds=60,
    )
    transport = JwksTransport(
        key_set(
            {**jwk, "kid": "service-test-key", "alg": "RS256", "key_ops": ["verify"]}
        )
    )
    return JwtAuthenticator(
        settings,
        JwksKeyProvider(settings, client=transport.client()),
        clock=lambda: now,
    )


def test_local_issuer_fixed_expiry_and_managed_lifetime_cap(
    monkeypatch, rsa_signing_key, rsa_public_jwk
) -> None:
    root = Path(__file__).resolve().parents[3]
    issuer = runpy.run_path(str(root / "docker/local_auth/server.py"))
    monkeypatch.setitem(
        issuer["token"].__globals__, "time", SimpleNamespace(time=lambda: _TIME)
    )
    issuer_url = "https://rawki-local-auth:8443"
    app = issuer["app"]
    app.state.key = rsa_signing_key
    app.state.config = {
        "audience": "hawki-backend",
        "kid": "service-test-key",
        "clients": {
            "hawki-service": {
                "sha256": hashlib.sha256(b"fixture-secret").hexdigest(),
                "tenant_id": "default",
                "scopes": ["rag:query"],
            }
        },
    }

    async def request() -> httpx.Response:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=issuer_url
        ) as client:
            return await client.post(
                "/token",
                auth=("hawki-service", "fixture-secret"),
                data={"grant_type": "client_credentials", "scope": "rag:query"},
            )

    expiry = 253402300799
    response = asyncio.run(request())
    assert response.status_code == 200
    token = response.json()["access_token"]
    assert response.json()["expires_in"] == expiry - _TIME
    local = load_auth_settings(
        {
            "RAG_BACKEND_AUTH_ISSUER": issuer_url,
            "RAG_BACKEND_AUTH_AUDIENCE": "hawki-backend",
            "RAG_BACKEND_AUTH_JWKS_URL": issuer_url + "/jwks.json",
            "RAG_BACKEND_AUTH_CLIENTS": '{"hawki-service":"service"}',
            "SSL_CERT_FILE": "/opt/rawki-trust/ca-bundle.pem",
        }
    )
    assert local is not None
    verified = _verifier(rsa_public_jwk, settings=local).authenticate(token)
    assert verified.expires_at.isoformat() == "9999-12-31T23:59:59+00:00"
    assert verified.tenant_id == "default"
    assert verified.scopes == frozenset({"rag:query"})
    assert verified.client_id == "hawki-service"
    with pytest.raises(AuthenticationError) as error:
        _verifier(rsa_public_jwk, settings=local, now=expiry).authenticate(token)
    assert error.value.reason is AuthFailureReason.EXPIRED_TOKEN

    claims = jwt.decode(
        token,
        rsa_signing_key.public_key(),
        algorithms=["RS256"],
        audience="hawki-backend",
        issuer=issuer_url,
        options={"verify_iat": False, "verify_nbf": False},
    )
    for settings, changes in (
        (None, {"iss": "https://issuer.example.test"}),
        (local, {"exp": expiry + 1}),
    ):
        modified = jwt.encode(
            claims | changes,
            rsa_signing_key,
            algorithm="RS256",
            headers={"kid": "service-test-key"},
        )
        with pytest.raises(AuthenticationError) as error:
            _verifier(rsa_public_jwk, settings=settings).authenticate(modified)
        assert error.value.reason is AuthFailureReason.LIFETIME_TOO_LONG


def test_service_signer_token_is_accepted(rsa_signing_key, rsa_public_jwk) -> None:
    """Issuer, audience, service, tenant, client, scope, lifetime and key agree."""
    principal = _verifier(rsa_public_jwk).authenticate(_mint(rsa_signing_key, "valid"))
    assert principal.kind is PrincipalKind.SERVICE
    assert principal.principal_id == "hawki-service"
    assert principal.tenant_id == "default"
    assert principal.client_id == "hawki-service"
    assert principal.scopes == frozenset({"rag:query"})
    assert principal.token_id
    assert principal.expires_at.timestamp() == _TIME + 60


@pytest.mark.parametrize(
    ("variant", "reason"),
    [
        ("issuer", AuthFailureReason.INVALID_ISSUER),
        ("audience", AuthFailureReason.INVALID_AUDIENCE),
        ("client", AuthFailureReason.CLIENT_NOT_ALLOWED),
        ("expired", AuthFailureReason.EXPIRED_TOKEN),
        ("kid", AuthFailureReason.UNKNOWN_KEY),
    ],
)
def test_service_token_mismatches_fail_closed(
    rsa_signing_key, rsa_public_jwk, variant, reason
) -> None:
    """A valid service signature cannot bypass another required JWT condition."""
    with pytest.raises(AuthenticationError) as error:
        _verifier(rsa_public_jwk).authenticate(_mint(rsa_signing_key, variant))
    assert error.value.reason is reason


def test_altered_service_signature_is_rejected(rsa_signing_key, rsa_public_jwk) -> None:
    """Changing signature bytes invalidates the token."""
    parts = _mint(rsa_signing_key, "valid").split(".")
    signature = bytearray(base64.urlsafe_b64decode(parts[2] + "=="))
    signature[0] ^= 1
    parts[2] = base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
    with pytest.raises(AuthenticationError) as error:
        _verifier(rsa_public_jwk).authenticate(".".join(parts))
    assert error.value.reason is AuthFailureReason.INVALID_SIGNATURE


def test_missing_service_scope_is_rejected_at_query_boundary(
    rsa_signing_key, rsa_public_jwk
) -> None:
    """An authenticated service token still needs rag:query before any grant lookup."""
    app = create_app(
        authenticator=_verifier(rsa_public_jwk),
        policy=LocalGrantPolicy(InMemoryGrantReader([])),
    )
    token = _mint(rsa_signing_key, "scope")

    async def request() -> httpx.Response:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            return await client.post(
                "/v1/query",
                json={"dataset_id": "dataset-a", "query": "Question"},
                headers={"Authorization": f"Bearer {token}"},
            )

    response = asyncio.run(request())
    assert response.status_code == 403
    assert response.json() == {"detail": "insufficient_scope"}
