"""Read-only Python deployment checks; never starts services or prints credentials."""

import argparse
import json
import subprocess

from hawki_backend.deployment import configuration_checks, enabled

WORKERS = (
    "workflow_worker",
    "scraper_worker",
    "converter_worker",
    "indexer_worker",
)


def inspect(name):
    result = subprocess.run(
        ["docker", "inspect", name],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    value = json.loads(result.stdout)[0]
    return value, dict(
        item.split("=", 1) for item in value["Config"]["Env"] if "=" in item
    )


def replica_checks(reference_env, backend_env, worker_envs):
    checks = {}
    secret = reference_env.get("RAG_WORKER_CALLBACK_SECRET")
    checks["RAG_WORKER_CALLBACK_SECRET_agreement"] = (
        "PASS"
        if secret
        and backend_env.get("RAG_WORKER_CALLBACK_SECRET") == secret
        and all(env.get("RAG_WORKER_CALLBACK_SECRET") == secret for env in worker_envs)
        else "FAIL"
    )
    callback = reference_env.get("RAG_WORKER_CALLBACK_URL")
    checks["worker_callback_targets"] = (
        "PASS"
        if callback
        and all(env.get("RAG_WORKER_CALLBACK_URL") == callback for env in worker_envs)
        else "FAIL"
    )
    return checks


def project_workers(project, names):
    listed = subprocess.check_output(
        [
            "docker",
            "ps",
            "--filter",
            f"label=com.docker.compose.project={project}",
            "--format",
            '{{.ID}} {{.Label "com.docker.compose.service"}}',
        ],
        text=True,
        timeout=10,
    )
    by_role = {}
    for line in listed.splitlines():
        identifier, service = line.split()
        role = (
            service.removeprefix("hawki-rag-")
            .removeprefix("temporal-")
            .replace("-", "_")
        )
        by_role.setdefault(role, []).append(identifier)
    return [
        (role, inspect(identifier)) for role in names for identifier in by_role[role]
    ]


def deployment_report(live=False, without_scraper=False):
    backend, backend_env = inspect("rag_backend")
    project = backend["Config"]["Labels"]["com.docker.compose.project"]
    names = WORKERS
    if without_scraper:
        if enabled(backend_env, "RAG_BACKEND_URL_INGESTION_ENABLED"):
            raise ValueError("Managed URL admission needs the scraper worker")
        names = tuple(name for name in WORKERS if name != "scraper_worker")
    selected = project_workers(project, names)
    workers = [worker for _, worker in selected]
    checks = {
        "configuration." + key: value
        for key, value in configuration_checks(backend_env).items()
    }
    checks.update(
        {
            "workers." + key: value
            for key, value in replica_checks(
                backend_env,
                backend_env,
                [env for role, (_, env) in selected if role != "workflow_worker"],
            ).items()
        }
    )
    checks["containers_running"] = (
        "PASS"
        if all(
            value["State"]["Running"]
            for value in [backend, *(value for value, _ in workers)]
        )
        else "FAIL"
    )
    from hawki_vector_store.settings import qdrant_settings_from_env

    checks["workers.qdrant.indexer_destination"] = (
        "PASS"
        if qdrant_settings_from_env(workers[-1][1]).base_url
        == qdrant_settings_from_env(backend_env).base_url
        else "FAIL"
    )
    if live:
        result = subprocess.run(
            [
                "docker",
                "exec",
                backend["Id"],
                "python",
                "-m",
                "hawki_backend.readiness",
                "--live",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        runtime = json.loads(result.stdout)
        checks.update(
            {"backend." + key: value for key, value in runtime["checks"].items()}
        )
        checks["backend.result"] = (
            "PASS"
            if result.returncode == 0 and runtime.get("status") == "PASS"
            else "FAIL"
        )
        probe = """from dataclasses import replace
from hawki_vector_store.settings import qdrant_settings_from_env
from hawki_vector_store.client import QdrantHTTP
client = QdrantHTTP(settings=replace(qdrant_settings_from_env(), timeout=3, max_attempts=1, retry_attempts_by_operation={}))
try:
    client.list_collections()
finally:
    client.close()
"""
        result = subprocess.run(
            ["docker", "exec", workers[-1][0]["Id"], "python", "-c", probe],
            capture_output=True,
            timeout=10,
        )
        checks["workers.qdrant.indexer_credential"] = (
            "PASS" if result.returncode == 0 else "FAIL"
        )
    else:
        checks["runtime_dependencies"] = "NOT EXECUTED"
    return {
        "status": "PASS"
        if all(value == "PASS" for value in checks.values())
        else "FAIL",
        "read_only": True,
        "checks": checks,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument(
        "--without-scraper",
        action="store_true",
        help="Check an external-crawler development stack with managed URL admission disabled.",
    )
    args = parser.parse_args()
    try:
        result = deployment_report(live=args.live, without_scraper=args.without_scraper)
    except Exception:
        result = {"status": "FAIL", "read_only": True}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
