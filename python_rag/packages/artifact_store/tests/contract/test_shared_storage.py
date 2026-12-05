"""Python-owned schema, callback and shared-storage deployment contracts."""

from __future__ import annotations

from pathlib import Path
import yaml


PYTHON_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "uv.lock").is_file()
)
ROOT = PYTHON_ROOT.parent
COMPOSE_FILE = ROOT / "docker-compose.yml"
COMPOSE_FILES = (
    COMPOSE_FILE,
    ROOT / "docker/compose/local.yml",
    ROOT / "docker/compose/runtime.yml",
)
ENV_EXAMPLE_FILE = ROOT / ".env.example"
MAKEFILE = ROOT / "Makefile"
NEO4J_ENV_FILE = ROOT / "docker" / "env" / "neo4j.env"
GRAPH_PREPARE = (
    ROOT
    / "python_rag"
    / "services"
    / "hawki_indexer_worker"
    / "src"
    / "hawki_indexer_worker"
    / "indexing"
    / "graph_prepare.py"
)
PYTHON_PERMISSIONS_HOOK = (
    ROOT / "docker" / "python_rag" / "80-rawki-runtime-permissions.sh"
)


def _service(name: str) -> dict:
    return yaml.safe_load(COMPOSE_FILE.read_text())["services"][name]


def _runtime(name: str) -> dict:
    entry = _service(name)["extends"]
    return yaml.safe_load((ROOT / entry["file"]).read_text())["services"][
        entry["service"].split("}")[-1]
    ]


def test_compose_files_do_not_define_a_migrator_container() -> None:
    migrator_name = "hawki_rag_" + "migrator"

    for compose_file in COMPOSE_FILES:
        assert migrator_name not in compose_file.read_text(encoding="utf-8")
    assert migrator_name not in MAKEFILE.read_text(encoding="utf-8")


def test_make_uses_explicit_python_migrations() -> None:
    makefile = MAKEFILE.read_text(encoding="utf-8")

    assert "uv run --frozen alembic upgrade head" in makefile
    assert "php artisan" not in makefile
    assert "migrate-legacy" not in makefile


def test_backend_requires_live_readiness_and_removed_services_cannot_start() -> None:
    backend = _runtime("rag_backend")
    assert backend["healthcheck"]["test"] == [
        "CMD",
        "python",
        "-m",
        "hawki_backend.readiness",
        "--live",
    ]
    assert "hawki_rag_app:" not in COMPOSE_FILE.read_text()
    assert "hawki_rag_bridge:" not in COMPOSE_FILE.read_text()
    assert not (ROOT / "docker/laravel.Dockerfile").exists()


def test_writable_python_roles_use_root_bootstrap_and_nonroot_runtime_contract() -> (
    None
):
    runtime_env = (ROOT / "docker/env/identity.env").read_text(encoding="utf-8")
    permissions_hook = PYTHON_PERMISSIONS_HOOK.read_text(encoding="utf-8")

    assert "PUID=${PUID:-1000}" in runtime_env.splitlines()
    assert "PGID=${PGID:-1000}" in runtime_env.splitlines()
    assert 'shared_gid="${PIPELINE_SHARED_STORAGE_GID:-}"' in permissions_hook
    assert 'usermod --append --groups "$shared_group" www-data' in permissions_hook
    assert 'chown -R www-data:www-data "$writable_dir"' in permissions_hook

    for name in (
        "scraper_worker",
        "converter_worker",
        "indexer_worker",
    ):
        service = _service(name)
        runtime = _runtime(name)
        assert "user" not in service and "user" not in runtime
        assert service["build"]["dockerfile"] == "python_rag/Dockerfile"
        assert runtime["stop_grace_period"] == "15s"
        assert "hawki_rag_app" not in runtime["depends_on"]
        assert "rag_backend" in runtime["depends_on"]
        # URL readiness itself depends on the scraper worker polling Temporal.
        backend_condition = (
            "service_started" if name == "scraper_worker" else "service_healthy"
        )
        assert runtime["depends_on"]["rag_backend"]["condition"] == backend_condition
        assert service["group_add"] == ["${PGID:-1000}"]


def test_compose_keeps_security_settings_server_side() -> None:
    base_compose = COMPOSE_FILE.read_text(encoding="utf-8")
    assert "x-service-env: &service_env" not in base_compose
    assert "${RAG_COMPOSE_ENV_FILE:-.env}" not in base_compose
    backend = _service("rag_backend")
    backend_env = (ROOT / "_docker_production/env/backend.env").read_text()
    assert "./_docker_production/env/backend.env" in backend["env_file"]
    assert "RAG_BACKEND_SERVICE_ONLY=true" in backend_env.splitlines()
    assert "RAG_BACKEND_REQUIRE_READY_SCHEMA=true" in backend_env.splitlines()
    callback_env = (ROOT / "docker/env/worker-callback.env").read_text()
    assert (
        "RAG_WORKER_CALLBACK_URL=http://rag_backend/internal/pipeline/worker-events"
        in callback_env.splitlines()
    )
    for name in (
        "scraper_worker",
        "converter_worker",
        "indexer_worker",
    ):
        assert "./docker/env/worker-callback.env" in _service(name)["env_file"]
    assert "ports" not in backend and "ports" not in _runtime("rag_backend")


def test_neo4j_receives_only_its_server_auth_adapter() -> None:
    neo4j = _service("neo4j")
    neo4j_env = NEO4J_ENV_FILE.read_text(encoding="utf-8")

    assert neo4j["env_file"] == ["docker/env/neo4j.env"]
    assert "NEO4J_AUTH=${NEO4J_USER:-neo4j}/${NEO4J_PASSWORD:-change_me}" in neo4j_env
    assert "NEO4J_HTTP_URL" not in neo4j_env
    assert "NEO4J_URI" not in neo4j_env


def test_legacy_ui_json_artifacts_are_not_configured_or_generated() -> None:
    sources = (
        ENV_EXAMPLE_FILE.read_text(encoding="utf-8"),
        PYTHON_PERMISSIONS_HOOK.read_text(encoding="utf-8"),
        GRAPH_PREPARE.read_text(encoding="utf-8"),
    )
    legacy_names = (
        "RAG_INGEST_STATUS_PATH",
        "RAG_INGEST_STATUS_PATH_NEO4J",
        "RAG_GRAPH_VISUALIZATION_PATH",
        "neo4j_graph_visualization.json",
        "write_graph_visualization",
    )

    for legacy_name in legacy_names:
        assert all(legacy_name not in source for source in sources)
