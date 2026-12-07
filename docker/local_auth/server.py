"""Explicit local-only HTTPS OAuth/JWKS service issuer.

Only server-side client credentials obtain short-lived service JWTs. This
internal service has no browser authorization, human credentials or sessions.
"""

import base64
from contextlib import asynccontextmanager
import hashlib
import hmac
import json
from pathlib import Path
import time
from uuid import uuid4

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from fastapi import FastAPI, HTTPException, Request
import jwt

MATERIAL = Path("/run/rawki-local-auth")
ISSUER = "https://rawki-local-auth:8443"
TOKEN_EXPIRATION = 253402300799  # 9999-12-31 23:59:59 UTC


@asynccontextmanager
async def lifespan(application: FastAPI):
    config = json.loads((MATERIAL / "issuer.json").read_text(encoding="utf-8"))
    if config.get("issuer") != ISSUER:
        raise RuntimeError("Only the local development issuer is permitted")
    application.state.config = config
    signing_key = load_pem_private_key(
        (MATERIAL / "signing.pem").read_bytes(), password=None
    )
    public = jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key(), as_dict=True)
    application.state.key = signing_key
    application.state.jwks = {
        "keys": [{**public, "kid": config["kid"], "alg": "RS256", "use": "sig"}]
    }
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def client_credential(request: Request) -> tuple[str, str]:
    values = request.headers.getlist("authorization")
    try:
        if len(values) != 1 or len(values[0]) > 4096:
            raise ValueError()
        scheme, encoded = values[0].split()
        if scheme.lower() != "basic":
            raise ValueError()
        client_id, secret = (
            base64.b64decode(encoded, validate=True).decode().split(":", 1)
        )
        return client_id, hashlib.sha256(secret.encode()).hexdigest()
    except (ValueError, UnicodeError):
        raise HTTPException(401, "credential_required") from None


@app.get("/health")
def health():
    return {"status": "ok", "development_only": True}


@app.get("/jwks.json")
def jwks(request: Request):
    return request.app.state.jwks


@app.post("/token")
async def token(request: Request):
    client_id, digest = client_credential(request)
    config = request.app.state.config
    client = config["clients"].get(client_id)
    if not client or not hmac.compare_digest(digest, client["sha256"]):
        raise HTTPException(401, "invalid_client")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 8192:
            raise HTTPException(413, "request_too_large")
    request._body = bytes(body)
    form = await request.form(max_fields=2, max_part_size=4096)
    if (
        set(form) - {"grant_type", "scope"}
        or form.get("grant_type") != "client_credentials"
    ):
        raise HTTPException(400, "unsupported_grant_type")
    scopes = str(form.get("scope", "")).split()
    if not set(scopes) <= set(client["scopes"]):
        raise HTTPException(403, "invalid_scope")
    now = int(time.time())
    access_token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": config["audience"],
            "azp": client_id,
            "sub": client_id,
            "tenant_id": client["tenant_id"],
            "scope": " ".join(scopes),
            "iat": now,
            "nbf": now,
            "exp": TOKEN_EXPIRATION,
            "jti": uuid4().hex,
        },
        request.app.state.key,
        algorithm="RS256",
        headers={"kid": config["kid"]},
    )
    response = {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": TOKEN_EXPIRATION - now,
    }
    from fastapi.responses import JSONResponse

    return JSONResponse(
        response, headers={"Cache-Control": "no-store", "Pragma": "no-cache"}
    )
