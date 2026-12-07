"""Upgrade entry points must reject missing, replaced, and mismatched storage."""

from pathlib import Path
import runpy
from unittest.mock import MagicMock

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
DEPLOYMENT = ROOT / "scripts/deployment"


def test_compose_manages_the_standard_named_volumes():
    base = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    runtime = yaml.safe_load((ROOT / "docker/compose/runtime.yml").read_text())
    assert base["name"] == "rawki"
    assert base["volumes"] == {
        "hawki_postgres_data": None,
        "qdrant_data": None,
        "neo4j_data": None,
        "shared_storage": {"name": "rawki_shared_storage"},
        "hf_models": {"name": "hawki_rag_hf_models"},
        "ollama": None,
    }
    assert base["services"]["postgres"]["volumes"] == [
        "hawki_postgres_data:/var/lib/postgresql/data"
    ]
    assert runtime["services"]["qdrant"]["volumes"] == ["qdrant_data:/qdrant/storage"]
    assert runtime["services"]["neo4j"]["volumes"] == ["neo4j_data:/data"]
    assert base["services"]["ollama"]["volumes"] == ["ollama:/root/.ollama"]
    assert base["services"]["rag_reranker"]["volumes"] == [
        "hf_models:/home/rawki/.cache/huggingface"
    ]


def test_root_has_the_standard_entry_and_the_gpu_override():
    entries = {
        file.name
        for pattern in ("compose*.y*ml", "docker-compose*.y*ml")
        for file in ROOT.glob(pattern)
    }
    assert entries == {"docker-compose.yml", "docker-compose-gpu-override.yml"}


def test_local_runtime_mounts_only_the_files_each_service_reads():
    overlay = yaml.safe_load((ROOT / "docker/compose/local.yml").read_text())
    services = overlay["services"]
    issuer = [
        mount
        for mount in services["rawki_local_auth"]["volumes"]
        if isinstance(mount, dict)
    ]
    backend = services["rag_backend"]["volumes"]
    assert {Path(mount["source"]).name for mount in issuer} == {
        "issuer.json",
        "signing.pem",
        "server.key",
        "server.pem",
        "ca.pem",
    }
    assert [mount["target"] for mount in backend] == ["/run/rawki-trust/ca-bundle.pem"]
    for mount in issuer + backend:
        assert mount["source"].startswith("${HOME}/.local/share/rawki/")
        assert mount["read_only"] and not mount["bind"]["create_host_path"]


@pytest.mark.parametrize(
    ("setting", "expected"),
    [
        ({}, "disposable"),
        ({"RAG_BACKEND_AUTH_AUDIENCE": "hawki-backend"}, "disposable"),
        ({"RAG_BACKEND_AUTH_ISSUER": ""}, "managed"),
        ({"RAG_BACKEND_AUTH_JWKS_URL": "https://issuer.example/jwks"}, "managed"),
        ({"RAG_BACKEND_AUTH_CLIENTS": "{}"}, "managed"),
    ],
)
def test_source_authentication_does_not_fall_back_on_partial_identity(
    setting, expected
):
    check = runpy.run_path(str(DEPLOYMENT / "check_storage.py"))
    services = {
        "rag_backend": {"environment": setting},
        "scraper_worker": {},
    }
    assert check["source_authentication"](services) == expected
    if expected == "managed":
        with pytest.raises(ValueError, match="Managed deployment requires"):
            check["managed_settings"](services)


def test_managed_source_startup_accepts_an_empty_readiness_key_id():
    check = runpy.run_path(str(DEPLOYMENT / "check_storage.py"))
    services = {
        "rag_backend": {
            "environment": {
                "RAG_BACKEND_AUTH_ISSUER": "https://issuer.example",
                "RAG_BACKEND_AUTH_JWKS_URL": "https://issuer.example/jwks",
                "RAG_BACKEND_AUTH_CLIENTS": '{"fixture":"service"}',
                "RAG_BACKEND_DB_DSN": "postgresql+psycopg://hawki_backend_app:fixture@postgres/hawki_rag",
                "RAG_WORKER_CALLBACK_SECRET": "fixture",
                "RAG_BACKEND_READINESS_JWKS_KEY_ID": "",
            },
        },
        "postgres": {"environment": {"POSTGRES_PASSWORD": "fixture-admin"}},
        "neo4j": {"environment": {"NEO4J_AUTH": "neo4j/fixture"}},
        "scraper_worker": {},
    }
    assert check["source_authentication"](services) == "managed"
    check["managed_settings"](services)


def test_source_startup_refuses_missing_worker_and_privileged_overlay():
    check = runpy.run_path(str(DEPLOYMENT / "check_storage.py"))[
        "source_authentication"
    ]
    with pytest.raises(ValueError, match="requires the scraper worker"):
        check(
            {
                "rag_backend": {
                    "environment": {"RAG_BACKEND_URL_INGESTION_ENABLED": "yes"}
                }
            }
        )
    for services in (
        {"rag_backend": {"environment": {}}, "rawki_local_auth": {}},
        {"rag_backend": {"environment": {"POSTGRES_PASSWORD": "fixture"}}},
    ):
        with pytest.raises(ValueError, match="base runtime files"):
            check(services)


@pytest.fixture
def model():
    return {
        "name": "fixture",
        "volumes": {
            key: {"name": "fixture_" + key}
            for key in (
                "hawki_postgres_data",
                "qdrant_data",
                "neo4j_data",
                "shared_storage",
            )
        },
        "services": {
            "postgres": {
                "image": "postgres:16",
                "volumes": [
                    {
                        "type": "volume",
                        "source": "hawki_postgres_data",
                        "target": "/var/lib/postgresql/data",
                    }
                ],
            }
        },
    }


def test_disposable_freshness_requires_no_previous_installation(model):
    check = runpy.run_path(str(DEPLOYMENT / "check_storage.py"))["storage_state"]
    assert check(model, "disposable", set(), "", "") == ""
    available = {volume["name"] for volume in model["volumes"].values()}
    assert (
        check(model, "managed", available, "", "")
        == "fixture_hawki_postgres_data postgres:16"
    )
    for policy, mounted, previous in [
        ("managed", "", ""),
        ("disposable", "", "credentials"),
        ("disposable", "postgres []", ""),
    ]:
        with pytest.raises(ValueError, match="Missing data volumes"):
            check(model, policy, set(), mounted, previous)
    with pytest.raises(ValueError, match="fixture_hawki_postgres_data"):
        check(model, "disposable", {"fixture_shared_storage"}, "", "")


def test_existing_container_keeps_its_old_mount_until_cutover(model):
    check = runpy.run_path(str(DEPLOYMENT / "check_storage.py"))["storage_state"]
    mounted = (
        'postgres [{"Destination":"/var/lib/postgresql/data","Name":"old_postgres"}]'
    )
    with pytest.raises(ValueError, match="already mounts different storage"):
        check(model, "disposable", set(), mounted, "")


def test_existing_managed_backend_needs_its_identity_settings(model):
    check = runpy.run_path(str(DEPLOYMENT / "check_storage.py"))["storage_state"]
    mounted = 'rag_backend [{"Destination":"/shared","Name":"shared"}]'
    with pytest.raises(ValueError, match="Restore the managed backend"):
        check(model, "disposable", set(), mounted, "credentials")


def test_local_bootstrap_refuses_unpaired_historical_storage(tmp_path, monkeypatch):
    from types import SimpleNamespace

    main = runpy.run_path(str(ROOT / "scripts/setup/bootstrap_local_database.py"))[
        "main"
    ]
    for key, value in {
        "RAWKI_LOCAL_DATABASE_BOOTSTRAP": "true",
        "DB_HOST": "postgres",
        "POSTGRES_DB": "hawki_rag",
        "RAG_BACKEND_DB_DSN": "postgresql+psycopg://hawki_backend_app:fixture@postgres/hawki_rag",
    }.items():
        monkeypatch.setenv(key, value)
    (tmp_path / ".historical-orphans").mkdir()

    def failed_readiness(_env):
        raise ValueError("Database is empty")

    monkeypatch.setitem(main.__globals__, "check_database", failed_readiness)
    monkeypatch.setitem(
        main.__globals__,
        "INSTALLATION_MARKER",
        SimpleNamespace(
            parent=SimpleNamespace(is_mount=lambda: True, iterdir=tmp_path.iterdir)
        ),
    )
    with pytest.raises(SystemExit, match="shared storage is not empty"):
        main(fresh_only=True)


@pytest.mark.parametrize(
    "file_identity,db_identity",
    [(None, "a" * 32), ("a" * 32, "b" * 32), ("x" * 32, "x" * 32)],
)
def test_marker_pair_checked_even_with_archive(
    tmp_path, monkeypatch, file_identity, db_identity
):
    verify = runpy.run_path(str(DEPLOYMENT / "check_installation.py"))["verify"]
    marker = tmp_path / ".rawki-installation"
    if file_identity:
        marker.write_text(file_identity)
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value.scalar.return_value = (
        "rawki-fresh:" + db_identity
    )
    for name, value in {
        "INSTALLATION_MARKER": marker,
        "build_engine": lambda _: engine,
        "load_auth_settings": lambda: object(),
        "load_database_settings": lambda: None,
        "check_database": lambda _: None,
    }.items():
        monkeypatch.setitem(verify.__globals__, name, value)
    with pytest.raises((ValueError, FileNotFoundError)):
        verify()


def test_recovered_database_attestation_must_match_archive_digest(
    tmp_path, monkeypatch
):
    verify = runpy.run_path(str(DEPLOYMENT / "check_installation.py"))["verify"]
    marker = tmp_path / ".rawki-installation"
    marker.write_text(f"{'a' * 32}:{'b' * 64}")
    engine = MagicMock()
    lookup = engine.connect.return_value.__enter__.return_value.scalar
    for name, value in {
        "INSTALLATION_MARKER": marker,
        "build_engine": lambda _: engine,
        "load_auth_settings": lambda: object(),
        "load_database_settings": lambda: None,
        "check_database": lambda _: None,
        "require_unreserved": lambda _: None,
    }.items():
        monkeypatch.setitem(verify.__globals__, name, value)
    monkeypatch.setenv("RAG_BACKEND_HISTORICAL_ARCHIVE_ROOT", str(tmp_path))
    lookup.side_effect = ["fixture", f"rawki-fresh:{'a' * 32}:{'c' * 64}"]
    with pytest.raises(ValueError, match="different installations"):
        verify()
    lookup.side_effect = ["fixture", f"rawki-fresh:{'a' * 32}:{'b' * 64}"]
    assert verify() == []
