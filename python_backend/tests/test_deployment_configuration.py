"""Keep the documented deployment environment valid for the runtime loaders."""

import json
from pathlib import Path
import runpy
from unittest.mock import Mock

import pytest
import yaml

from hawki_backend.managed_documents.artifacts import UploadStorage
from hawki_backend.query.settings import load_query_settings
from hawki_backend.settings import load_auth_settings, load_database_settings
from hawki_backend.text_ingestion.settings import load_text_ingestion_settings
from hawki_backend.url_ingestion.settings import load_url_ingestion_settings

REPOSITORY = Path(__file__).resolve().parents[2]


def test_environment_example_matches_runtime_settings() -> None:
    """Operator examples must pass startup validation without contacting services."""
    example = Path(__file__).resolve().parents[1] / ".env.example"
    environ = {}
    for line in example.read_text(encoding="utf-8").splitlines():
        if line.startswith("RAG_BACKEND_"):
            name, value = line.split("=", 1)
            environ[name] = value

    assert load_auth_settings(environ) is not None
    assert load_database_settings(environ) is not None
    resolver = Mock()
    query = load_query_settings(environ, dataset_scope_resolver=resolver)
    assert query is not None
    assert query.dataset_scope_resolver is resolver
    assert not query.datasets
    assert query.models_for("ollama") is not None


def test_standalone_reranker_requires_opt_in() -> None:
    compose = yaml.safe_load(
        (REPOSITORY / "docker-compose.yml").read_text(encoding="utf-8")
    )
    services = compose["services"]

    assert services["rag_reranker"]["profiles"] == ["local-reranker"]
    for service in services.values():
        assert "rag_reranker" not in service.get("depends_on", {})


@pytest.mark.parametrize(
    "service",
    [
        "rag_backend",
        "scraper_worker",
        "converter_worker",
        "indexer_worker",
    ],
)
def test_artifact_services_share_the_configured_persisted_root(service: str) -> None:
    compose = yaml.safe_load(
        (REPOSITORY / "docker-compose.yml").read_text(encoding="utf-8")
    )
    environ = dict(
        line.split("=", 1)
        for line in (REPOSITORY / "_docker_production/env/backend.env")
        .read_text(encoding="utf-8")
        .splitlines()
        if line and not line.startswith("#") and "=" in line
    )
    assert environ["RAG_TEMPORAL_SHARED_ROOT"] == "${RAG_TEMPORAL_SHARED_ROOT:-/shared}"
    environ = {
        "RAG_TEMPORAL_SHARED_ROOT": "/shared",
        "RAG_BACKEND_TEXT_INGESTION_ENABLED": "true",
    }
    managed_root = UploadStorage(environ["RAG_TEMPORAL_SHARED_ROOT"]).root
    text_root = Path(load_text_ingestion_settings(environ).shared_root)
    url_root = Path(load_url_ingestion_settings(environ).shared_root)
    assert managed_root == text_root == url_root == Path("/shared")
    assert f"shared_storage:{managed_root}" in compose["services"][service]["volumes"]
    assert compose["volumes"]["shared_storage"]["name"] == "rawki_shared_storage"


def test_backend_reuses_worker_permissions_after_volume_initialization() -> None:
    compose = yaml.safe_load(
        (REPOSITORY / "docker-compose.yml").read_text(encoding="utf-8")
    )
    backend = compose["services"]["rag_backend"]
    worker = compose["services"]["converter_worker"]
    assert backend["group_add"] == worker["group_add"] == ["${PGID:-1000}"]
    assert "hawki_rag_app" not in backend["depends_on"]
    backend_image = (REPOSITORY / "python_backend/Dockerfile").read_text(
        encoding="utf-8"
    )
    worker_image = (REPOSITORY / "python_rag/Dockerfile").read_text(encoding="utf-8")
    for shared_setup in (
        "COPY docker/python_rag/80-rawki-runtime-permissions.sh /container/custom/entrypoint/80-rawki-runtime-permissions.sh",
    ):
        assert shared_setup in backend_image
        assert shared_setup in worker_image


@pytest.mark.parametrize(
    "compose_file",
    [
        REPOSITORY / "docker-compose.yml",
        REPOSITORY / "_docker_production/docker-compose.yml",
    ],
)
def test_backend_and_infrastructure_stay_private(compose_file):
    services = yaml.safe_load(compose_file.read_text())["services"]
    assert {
        "hawki_rag_frontend",
        "hawki_rag_ui_gateway",
        "temporal-ui",
        "hawki_rag_app",
        "hawki_rag_bridge",
        "migrator",
    }.isdisjoint(services)
    backend = services["rag_backend"]
    assert not backend.get("ports")
    assert set(backend.get("networks", ["default"])) == {"default"}
    assert set(services.get("workflow_worker", {}).get("environment", {})) <= {
        "OLLAMA_EMBED_MODEL",
        "OLLAMA_RAG_MODEL",
        "OLLAMA_VISION_MODEL",
        "OLLAMA_API_URL",
    }
    assert all(
        "environment" not in svc
        for name, svc in services.items()
        if name != "workflow_worker"
    )
    runtime_env = (compose_file.parent / backend["env_file"][-1]).read_text()
    assert "RAG_BACKEND_SERVICE_ONLY=true" in runtime_env.splitlines()
    assert "RAG_BACKEND_REQUIRE_READY_SCHEMA=true" in runtime_env.splitlines()
    assert "RAG_BACKEND_DATASET_CLEANUP_ENABLED=false" in runtime_env.splitlines()
    assert "RAG_BACKEND_QUERY_DATASET_SOURCE=database" in runtime_env.splitlines()
    assert "RAG_UI_" not in runtime_env
    for role in ("postgres", "qdrant", "neo4j", "temporal"):
        assert not services[role].get("ports")


def test_gpu_addon_grants_backend_device_without_overriding_the_published_image():
    compose = yaml.safe_load(
        (
            REPOSITORY / "_docker_production/docker-compose.with-ollama-and-gpu.yml"
        ).read_text(encoding="utf-8")
    )
    backend = compose["services"]["rag_backend"]
    assert set(backend) == {"deploy"}
    assert backend["deploy"]["resources"]["reservations"]["devices"] == [
        {"driver": "nvidia", "count": 1, "capabilities": ["gpu"]}
    ]


@pytest.fixture
def local_model_settings():
    tool = REPOSITORY / "scripts/setup/provision_local_api.py"
    return runpy.run_path(str(tool))["_model_settings"]


def test_local_issuer_keeps_configured_external_model_settings(local_model_settings):
    settings = {
        "RAG_BACKEND_QUERY_MODELS": '{"litellm":{"chat_model":"chat","vision_model":"vision"}}',
        "RAG_BACKEND_DATASET_EMBEDDING_PROVIDER": "litellm",
        "RAG_BACKEND_DATASET_EMBEDDING_MODEL": "embed",
    }
    assert local_model_settings(settings) == settings


def test_local_issuer_defaults_to_ollama_models_for_existing_configs(
    local_model_settings,
):
    settings = local_model_settings(
        {
            "OLLAMA_RAG_MODEL": "chat",
            "OLLAMA_VISION_MODEL": "vision",
            "OLLAMA_EMBED_MODEL": "embed",
        }
    )
    assert json.loads(settings["RAG_BACKEND_QUERY_MODELS"]) == {
        "ollama": {"chat_model": "chat", "vision_model": "vision"}
    }
    assert settings["RAG_BACKEND_DATASET_EMBEDDING_PROVIDER"] == "ollama"
    assert settings["RAG_BACKEND_DATASET_EMBEDDING_MODEL"] == "embed"


def test_local_provisioning_preserves_runtime_password_and_honors_override(
    tmp_path, monkeypatch
):
    make_dsn = runpy.run_path(str(REPOSITORY / "scripts/setup/provision_local_api.py"))[
        "runtime_dsn"
    ]
    monkeypatch.setitem(make_dsn.__globals__, "MATERIAL", tmp_path)
    base = {"DB_DATABASE": "hawki_rag"}
    previous = make_dsn(base, None)
    assert make_dsn(base, previous) == previous
    assert not list(tmp_path.iterdir())
    (tmp_path / "runtime-db-password").write_text("existing/credential")
    assert ":existing%2Fcredential@postgres:" in make_dsn(base, None)
    explicit = previous.replace("hawki_rag", "custom")
    assert make_dsn(base | {"RAG_BACKEND_DB_DSN": explicit}, previous) == explicit


def test_local_callback_default_is_random_private_and_reused(tmp_path):
    provision = runpy.run_path(
        str(REPOSITORY / "scripts/setup/provision_local_api.py")
    )["provision_callback_secret"]
    provision(tmp_path)
    path = tmp_path / "worker-callback.env"
    original = path.read_text()
    prefix = "RAG_WORKER_CALLBACK_SECRET=${RAG_WORKER_CALLBACK_SECRET:-"
    assert original.startswith(prefix)
    assert len(original.removeprefix(prefix).removesuffix("}\n")) >= 32
    assert path.stat().st_mode & 0o777 == 0o600
    provision(tmp_path)
    assert path.read_text() == original


@pytest.mark.parametrize("setting", ["ISSUER", "JWKS_URL"])
def test_local_identity_endpoints_require_the_development_overlay(setting):
    from hawki_backend.settings import AuthConfigurationError

    env = {
        "RAG_BACKEND_AUTH_ISSUER": "https://identity.example.test",
        "RAG_BACKEND_AUTH_JWKS_URL": "https://identity.example.test/jwks.json",
        "RAG_BACKEND_AUTH_AUDIENCE": "hawki-backend",
        "RAG_BACKEND_AUTH_CLIENTS": '{"service":"service"}',
    }
    env["RAG_BACKEND_AUTH_" + setting] = "https://RAWKI-LOCAL-AUTH.:8443"
    with pytest.raises(AuthConfigurationError, match="development trust bundle"):
        load_auth_settings(env)
    prod = (REPOSITORY / "_docker_production/env/backend.env").read_text()
    assert "SSL_CERT_FILE" not in prod
    assert "rawki-local-auth" not in prod


def test_deployments_require_default_archive_even_for_blank_overrides():
    relative = "_docker_production/env/backend.env"
    for compose in ("docker-compose.yml", "_docker_production/docker-compose.yml"):
        assert "env/backend.env" in (REPOSITORY / compose).read_text()
    assert (
        "RAG_BACKEND_HISTORICAL_ARCHIVE_ROOT=${RAG_BACKEND_HISTORICAL_ARCHIVE_ROOT:-/shared/.historical-orphans}"
        in (REPOSITORY / relative).read_text().splitlines()
    )


def test_direct_text_inherits_destination_and_root_with_independent_credentials():
    env = {
        "QDRANT_HTTP_URL": "https://[::1]:7644/proxy",
        "QDRANT_API_KEY": "catalog",
        "RAG_TEMPORAL_SHARED_ROOT": "/artifacts",
    }
    settings = load_text_ingestion_settings(env)
    assert (settings.shared_root, settings.qdrant_url, settings.qdrant_api_key) == (
        "/artifacts",
        env["QDRANT_HTTP_URL"],
        "",
    )
    scoped = load_text_ingestion_settings(
        env | {"RAG_BACKEND_TEXT_INGESTION_QDRANT_API_KEY": "direct"}
    )
    assert scoped.qdrant_api_key == "direct"
    override = load_text_ingestion_settings(
        env
        | {
            "RAG_BACKEND_TEXT_INGESTION_QDRANT_URL": "https://legacy.example",
            "RAG_BACKEND_TEXT_INGESTION_SHARED_ROOT": "/old",
        }
    )
    assert (override.shared_root, override.qdrant_url, override.qdrant_api_key) == (
        "/old",
        "https://legacy.example",
        "",
    )


def test_local_reranker_preserves_the_previous_implicit_mode_on_upgrade(
    tmp_path, monkeypatch
):
    resolver = runpy.run_path(str(REPOSITORY / "scripts/setup/provision_local_api.py"))[
        "local_reranker_setting"
    ]
    generated = tmp_path / "backend.env"
    monkeypatch.setitem(resolver.__globals__, "BACKEND_ENV", generated)
    operator = tmp_path / ".env"
    fresh = resolver(operator)
    assert fresh == "RAG_BACKEND_QUERY_RERANKER=${RAG_BACKEND_QUERY_RERANKER:-none}"
    generated.write_text("RAG_BACKEND_DB_DSN=old-fixture\n")
    assert resolver(REPOSITORY / ".env.example") == fresh
    legacy = resolver(operator)
    assert (
        legacy == "RAG_BACKEND_QUERY_RERANKER=${RAG_BACKEND_QUERY_RERANKER:-external}"
    )
    for stored in (legacy, fresh):
        generated.write_text(stored + "\n")
        assert resolver(operator) == stored


@pytest.mark.parametrize("production", [False, True])
def test_service_env_files_limit_credentials_to_their_consumers(production):
    directory = REPOSITORY / "_docker_production" if production else REPOSITORY
    services = yaml.safe_load((directory / "docker-compose.yml").read_text())[
        "services"
    ]
    workflows = (
        [
            "hawki-rag-temporal-workflow-worker",
            "hawki-rag-temporal-scraper-worker",
            "hawki-rag-temporal-converter-worker",
            "hawki-rag-indexer-worker",
        ]
        if production
        else ["workflow_worker", "scraper_worker", "converter_worker", "indexer_worker"]
    )
    workflow, scraper, converter, indexer = workflows
    owners = {
        "POSTGRES_PASSWORD": {"postgres"},
        "POSTGRES_PWD": {"temporal"},
        "RAG_BACKEND_DB_DSN": {"rag_backend"},
        "RAG_WORKER_CALLBACK_SECRET": {"rag_backend", scraper, converter, indexer},
        "LITELLM_API_KEY": {"rag_backend", workflow, indexer},
        "LITELLM_PROXY_API_KEY": {"rag_backend"},
        "AWS_SECRET_ACCESS_KEY": {"rag_backend"},
        "EXTERNAL_SCRAPER_TOKEN": {scraper},
        "EXTERNAL_CONVERTER_TOKEN": {"rag_backend", converter},
        "NEO4J_PASSWORD": {"rag_backend", indexer},
        "QDRANT__SERVICE__API_KEY": {"qdrant"} if production else set(),
    }
    assigned = {}
    for service, config in services.items():
        keys = set(config.get("environment", {}))
        for entry in config.get("env_file", []):
            if isinstance(entry, dict):
                assert service == scraper and entry["path"] == "./.env.scraper-worker"
                continue
            assert entry.endswith(".env") and "/env/" in entry
            keys.update(
                line.split("=", 1)[0]
                for line in (directory / entry).read_text().splitlines()
                if line and not line.startswith("#")
            )
        assigned[service] = keys
    for secret, expected in owners.items():
        assert {name for name, keys in assigned.items() if secret in keys} == expected
