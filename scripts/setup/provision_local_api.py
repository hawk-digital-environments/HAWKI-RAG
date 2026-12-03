"""Generate ignored development credentials and the backend-only local env.

Run with python_backend/.venv/bin/python. This step never connects to a database
or changes running containers. It refuses remote Docker endpoints.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import NamedTemporaryFile

import certifi
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from sqlalchemy.engine import make_url, URL

ROOT = Path(__file__).resolve().parents[2]
MATERIAL = ROOT / ".secrets/local-api"
ISSUER = "https://rawki-local-auth:8443"
KID = "rawki-local-development-1"
BACKEND_ENV = MATERIAL / "backend.env"


def docker_json(*arguments):
    result = subprocess.run(
        ["docker", *arguments], cwd=ROOT, text=True, capture_output=True, check=True
    )
    return json.loads(result.stdout)


def write(path, value, mode=0o600):
    with NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(value if isinstance(value, bytes) else value.encode())
            output.flush()
            os.fsync(output.fileno())
            temporary.chmod(mode)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def secret(name):
    path = MATERIAL / name
    try:
        value = path.read_text().strip()
    except FileNotFoundError:
        value = secrets.token_urlsafe(48)
        write(path, value + "\n")
    if len(value) < 32 or any(char.isspace() for char in value):
        raise ValueError("Existing local credential has an invalid format")
    return value


def provision_callback_secret(directory: Path) -> None:
    """Keep a local default while allowing Compose to apply an explicit override."""
    path = directory / "worker-callback.env"
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(
                "RAG_WORKER_CALLBACK_SECRET=${RAG_WORKER_CALLBACK_SECRET:-"
                + secrets.token_urlsafe(48)
                + "}\n"
            )
    except FileExistsError:
        return


def key(path):
    if path.exists():
        result = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(result, rsa.RSAPrivateKey) or result.key_size < 3072:
            raise ValueError("Unexpected development key type")
        return result
    result = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    write(
        path,
        result.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )
    return result


def certificate_material(private):
    now = datetime.now(timezone.utc)
    ca_key = key(private / "ca.key")
    ca_path = private / "ca.pem"
    if ca_path.exists():
        ca = x509.load_pem_x509_certificate(ca_path.read_bytes())
    else:
        name = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, "RAWKI local development CA")]
        )
        ca = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(ca_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
                critical=False,
            )
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                critical=False,
            )
            .add_extension(
                x509.KeyUsage(
                    True, False, False, False, False, True, True, False, False
                ),
                critical=True,
            )
            .sign(ca_key, hashes.SHA256())
        )
        write(ca_path, ca.public_bytes(serialization.Encoding.PEM), 0o644)
    leaf_key = key(private / "server.key")
    leaf_path = private / "server.pem"
    if not leaf_path.exists():
        import ipaddress

        leaf = (
            x509.CertificateBuilder()
            .subject_name(
                x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "rawki-local-auth")])
            )
            .issuer_name(ca.subject)
            .public_key(leaf_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=30))
            .add_extension(
                x509.BasicConstraints(ca=False, path_length=None), critical=True
            )
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(leaf_key.public_key()),
                critical=False,
            )
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                critical=False,
            )
            .add_extension(
                x509.KeyUsage(
                    True, False, True, False, False, False, False, False, False
                ),
                critical=True,
            )
            .add_extension(
                x509.SubjectAlternativeName(
                    [
                        x509.DNSName("rawki-local-auth"),
                        x509.DNSName("localhost"),
                        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                    ]
                ),
                critical=False,
            )
            .add_extension(
                x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),
                critical=False,
            )
            .sign(ca_key, hashes.SHA256())
        )
        write(leaf_path, leaf.public_bytes(serialization.Encoding.PEM), 0o644)
    trust = MATERIAL / "trust"
    trust.mkdir(exist_ok=True, mode=0o755)
    trust.chmod(0o755)
    write(
        trust / "ca-bundle.pem",
        Path(certifi.where()).read_bytes() + b"\n" + ca_path.read_bytes(),
        0o644,
    )


def env_value(value):
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"


def _model_settings(base: dict[str, str]) -> dict[str, str]:
    query_models = base.get("RAG_BACKEND_QUERY_MODELS")
    if not query_models:
        query_models = json.dumps(
            {
                "ollama": {
                    "chat_model": base["OLLAMA_RAG_MODEL"],
                    "vision_model": base["OLLAMA_VISION_MODEL"],
                }
            },
            separators=(",", ":"),
        )
    provider = base.get("RAG_BACKEND_DATASET_EMBEDDING_PROVIDER", "ollama")
    embedding_model = base.get("RAG_BACKEND_DATASET_EMBEDDING_MODEL")
    if not embedding_model and provider == "ollama":
        embedding_model = base["OLLAMA_EMBED_MODEL"]
    if not embedding_model:
        raise ValueError(
            "Set RAG_BACKEND_DATASET_EMBEDDING_MODEL for local development"
        )
    return {
        "RAG_BACKEND_QUERY_MODELS": query_models,
        "RAG_BACKEND_DATASET_EMBEDDING_PROVIDER": provider,
        "RAG_BACKEND_DATASET_EMBEDDING_MODEL": embedding_model,
    }


def runtime_dsn(base: dict[str, str], previous: str | None) -> str:
    explicit = base.get("RAG_BACKEND_DB_DSN")
    # Older templates supplied this placeholder, which provisioning ignored.
    placeholder = (
        "postgresql+psycopg://hawki_backend_app:change_me@postgres:5432/hawki_rag"
    )
    if explicit and explicit != placeholder:
        return explicit

    legacy = MATERIAL / "runtime-db-password"
    if previous:
        password = make_url(previous).password
    elif legacy.is_file():
        password = legacy.read_text(encoding="utf-8").strip()
    else:
        password = secrets.token_urlsafe(48)
    if not password or password == "change_me":
        raise ValueError("A restricted runtime credential is required")
    return URL.create(
        "postgresql+psycopg",
        username="hawki_backend_app",
        password=password,
        host="postgres",
        port=5432,
        database=base["DB_DATABASE"],
    ).render_as_string(hide_password=False)


def local_reranker_setting(env_file: Path) -> str:
    """Preserve the implicit mode of installations using an older custom env."""
    prefix = "RAG_BACKEND_QUERY_RERANKER=${RAG_BACKEND_QUERY_RERANKER:-"
    default = "none"
    if BACKEND_ENV.is_file():
        for line in BACKEND_ENV.read_text(encoding="utf-8").splitlines():
            if line in (prefix + "none}", prefix + "external}"):
                return line
        if env_file.resolve() != (ROOT / ".env.example").resolve():
            default = "external"
    return prefix + default + "}"


def main():
    if os.environ.get("DOCKER_HOST") and not os.environ["DOCKER_HOST"].startswith(
        "unix://"
    ):
        raise ValueError("A local Unix Docker endpoint is required")
    context = docker_json("context", "inspect")[0]
    if not context["Endpoints"]["docker"]["Host"].startswith("unix://"):
        raise ValueError("A local Unix Docker context is required")
    env_file = os.environ.get("ENV_FILE") or (
        ".env" if (ROOT / ".env").is_file() else ".env.example"
    )
    files = ("-f", "docker-compose.yml")
    has_existing_config = BACKEND_ENV.is_file()
    if has_existing_config:
        files += ("-f", "docker-compose.local.yml")
    config = docker_json(
        "compose", "--env-file", env_file, *files, "config", "--format", "json"
    )
    services = config["services"]
    if "change_me" in (
        os.environ.get("RAG_WORKER_CALLBACK_SECRET"),
        services["rag_backend"]["environment"].get("RAG_WORKER_CALLBACK_SECRET"),
    ):
        raise ValueError("The callback signing credential must not be a placeholder")
    base = config["x-local-provisioning"]
    if base.get("DB_HOST") != "postgres":
        raise ValueError("Local provisioning requires the Compose postgres service")
    model_settings = _model_settings(base)
    (ROOT / ".secrets").mkdir(exist_ok=True, mode=0o700)
    (ROOT / ".secrets").chmod(0o700)
    MATERIAL.mkdir(exist_ok=True, mode=0o755)
    MATERIAL.chmod(0o755)
    provision_callback_secret(MATERIAL)
    private = MATERIAL / "issuer"
    private.mkdir(exist_ok=True, mode=0o700)
    private.chmod(0o700)
    previous = (
        services["rag_backend"]["environment"].get("RAG_BACKEND_DB_DSN")
        if has_existing_config
        else None
    )
    management_secret = secret("management-client.secret")
    hawki_secret = secret("hawki-client.secret")
    certificate_material(private)
    key(private / "signing.pem")
    scopes = ["rag:query", "rag:ingest", "rag:datasets:manage"]
    config = {
        "issuer": ISSUER,
        "audience": "hawki-backend",
        "kid": KID,
        "clients": {
            name: {
                "sha256": hashlib.sha256(value.encode()).hexdigest(),
                "tenant_id": "default",
                "scopes": allowed,
            }
            for name, value, allowed in [
                ("rag-management", management_secret, scopes),
                ("hawki-service", hawki_secret, ["rag:query"]),
            ]
        },
    }
    write(private / "issuer.json", json.dumps(config))
    values = {
        "RAG_BACKEND_DB_DSN": runtime_dsn(base, previous),
        "RAG_BACKEND_AUTH_ISSUER": ISSUER,
        "RAG_BACKEND_AUTH_AUDIENCE": config["audience"],
        "RAG_BACKEND_AUTH_JWKS_URL": ISSUER + "/jwks.json",
        "RAG_BACKEND_AUTH_CLIENTS": json.dumps(
            dict.fromkeys(config["clients"], "service")
        ),
        "RAG_BACKEND_READINESS_JWKS_KEY_ID": KID,
        **model_settings,
    }
    output = (
        "# Ignored local development settings. Never commit or print values.\n"
        + "".join(
            name + "=" + env_value(value) + "\n" for name, value in values.items()
        )
    )
    write(BACKEND_ENV, output + local_reranker_setting(ROOT / env_file) + "\n")
    print("Local material provisioned; values suppressed.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            "Local provisioning failed: "
            + type(error).__name__
            + "; secret values suppressed."
        )
        raise SystemExit(1) from None
