"""The explicit local helper issues only bounded service credentials."""

import asyncio
import hashlib
import importlib.util
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import httpx
import jwt
import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "rawki_development_issuer", ROOT / "docker/local_auth/server.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.fixture
def issuer(tmp_path, monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    (tmp_path / "signing.pem").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    (tmp_path / "issuer.json").write_text(
        json.dumps(
            {
                "issuer": module.ISSUER,
                "audience": "hawki-backend",
                "kid": "test-key",
                "clients": {
                    "rag-management": {
                        "sha256": hashlib.sha256(b"unit-service").hexdigest(),
                        "tenant_id": "default",
                        "scopes": ["rag:query"],
                    }
                },
            }
        )
    )
    monkeypatch.setattr(module, "MATERIAL", tmp_path)
    return key


def request(method, path, **kwargs):
    async def call():
        async with module.app.router.lifespan_context(module.app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=module.app), base_url=module.ISSUER
            ) as client:
                return await client.request(method, path, **kwargs)

    return asyncio.run(call())


def test_service_token_has_exact_issuer_audience_client_tenant_and_lifetime(issuer):
    response = request(
        "POST",
        "/token",
        auth=("rag-management", "unit-service"),
        data={"grant_type": "client_credentials", "scope": "rag:query"},
    )
    assert response.status_code == 200
    [published] = request("GET", "/jwks.json").json()["keys"]
    assert set(published) == {"kid", "use", "alg", "kty", "n", "e", "key_ops"}
    assert (
        jwt.PyJWK(published).key.public_numbers()
        == issuer.public_key().public_numbers()
    )
    claims = jwt.decode(
        response.json()["access_token"],
        issuer.public_key(),
        algorithms=["RS256"],
        issuer=module.ISSUER,
        audience="hawki-backend",
    )
    assert claims["tenant_id"] == "default"
    assert claims["azp"] == claims["sub"] == "rag-management"
    assert claims["scope"] == "rag:query"
    # Local tools obtain the token once and reuse it, so it carries one fixed
    # expiry instead of a lifetime. The backend accepts that expiry only for
    # this local issuer (hawki_backend.auth.jwt); see the runtime guide.
    assert claims["exp"] == module.TOKEN_EXPIRATION == 253402300799
    assert response.json()["expires_in"] == module.TOKEN_EXPIRATION - claims["iat"]
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "auth,data,status",
    [
        (None, {"grant_type": "client_credentials"}, 401),
        (("rag-management", "wrong"), {"grant_type": "client_credentials"}, 401),
        (
            ("rag-management", "unit-service"),
            {"grant_type": "client_credentials", "scope": "rag:datasets:manage"},
            403,
        ),
        (("rag-management", "unit-service"), {"grant_type": "password"}, 400),
        (
            ("rag-management", "unit-service"),
            {"grant_type": "client_credentials", "tenant_id": "other"},
            400,
        ),
    ],
)
def test_token_client_scope_and_grant_constraints(issuer, auth, data, status):
    assert request("POST", "/token", auth=auth, data=data).status_code == status


@pytest.mark.parametrize("path", ["/authorize", "/login", "/logout", "/session"])
def test_local_issuer_has_no_browser_guard_or_human_login_route(issuer, path):
    response = request("GET", path)
    assert response.status_code == 404
    assert "www-authenticate" not in response.headers
    assert "set-cookie" not in response.headers


def test_browser_operator_cannot_obtain_a_service_token(issuer):
    response = request(
        "POST",
        "/token",
        auth=("local-management", "old-browser-password"),
        data={"grant_type": "client_credentials"},
    )
    assert response.status_code == 401


def test_local_issuer_refuses_other_issuer_material(issuer):
    path = module.MATERIAL / "issuer.json"
    config = json.loads(path.read_text())
    path.write_text(json.dumps({**config, "issuer": "https://other.invalid"}))
    with pytest.raises(RuntimeError, match="local development issuer"):
        request("GET", "/health")
