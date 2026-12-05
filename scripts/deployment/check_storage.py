"""Check rendered Compose storage against Docker inventory before startup."""

import json
import subprocess
import sys
from urllib.parse import urlsplit


def storage_state(
    model: dict, mode: str, available: set, mounted: str, previous: str
) -> str:
    volumes = model["volumes"]
    for line in mounted.splitlines():
        service, actual = line.split(" ", 1)
        actual_mounts = json.loads(actual)
        if (
            service == "rag_backend"
            and mode == "disposable"
            and not any(
                mount["Destination"] == "/run/rawki-trust/ca-bundle.pem"
                for mount in actual_mounts
            )
        ):
            raise ValueError("Restore the managed backend's identity configuration")
        expected_mounts = {
            mount["target"]: volumes[mount["source"]]["name"]
            for mount in model["services"].get(service, {}).get("volumes", [])
            if mount["type"] == "volume"
        }
        for mount in actual_mounts:
            expected = expected_mounts.get(mount["Destination"])
            if expected and mount.get("Name") != expected:
                raise ValueError(
                    f"{service} already mounts different storage at {mount['Destination']}"
                )

    # Docker can recreate model caches. The database, indexes and shared
    # artifacts must stay paired for any existing installation.
    required = {
        volumes[key]["name"]
        for key in (
            "hawki_postgres_data",
            "qdrant_data",
            "neo4j_data",
            "shared_storage",
        )
    }
    missing = required - available
    if missing:
        if (
            mode == "disposable"
            and missing == required
            and not mounted
            and not previous
        ):
            return ""
        raise ValueError(
            f"Missing data volumes for Compose project {model['name']!r}: "
            + ", ".join(sorted(missing))
            + ". Check the project name and the existing container mounts."
        )
    postgres = volumes["hawki_postgres_data"]["name"]
    return f"{postgres} {model['services']['postgres']['image']}"


IDENTITY_SETTINGS = (
    "RAG_BACKEND_AUTH_ISSUER",
    "RAG_BACKEND_AUTH_JWKS_URL",
    "RAG_BACKEND_AUTH_CLIENTS",
)


def source_authentication(services: dict) -> str:
    backend = services["rag_backend"]["environment"]
    if "rawki_local_auth" in services or "POSTGRES_PASSWORD" in backend:
        raise ValueError("Use the base runtime files for make up")
    if "scraper_worker" not in services and backend.get(
        "RAG_BACKEND_URL_INGESTION_ENABLED", "false"
    ).lower() in {"1", "true", "yes"}:
        raise ValueError("Managed URL admission requires the scraper worker")
    # Explicitly empty identity settings still signal intent to use managed auth.
    return (
        "managed"
        if any(backend.get(name) is not None for name in IDENTITY_SETTINGS)
        else "disposable"
    )


def managed_settings(services: dict) -> None:
    auth = services["rag_backend"]["environment"]
    for key in (*IDENTITY_SETTINGS, "RAG_BACKEND_DB_DSN", "RAG_WORKER_CALLBACK_SECRET"):
        if not (auth.get(key) or "").strip():
            raise ValueError(f"Managed deployment requires {key}")
    if auth["RAG_WORKER_CALLBACK_SECRET"] == "change_me":
        raise ValueError("Managed deployment requires a worker signing credential")
    for key in IDENTITY_SETTINGS[:2]:
        if (urlsplit(auth.get(key) or "").hostname or "").rstrip(".") in {
            "rawki-local-auth",
            "rawki_local_auth",
        }:
            raise ValueError("Managed deployment requires an external trusted issuer")
    pg = services["postgres"]["environment"]["POSTGRES_PASSWORD"]
    neo = services["neo4j"]["environment"]["NEO4J_AUTH"].partition("/")[2]
    if pg in ("", "change_me") or neo in ("", "change_me"):
        raise ValueError(
            "Managed installations require explicitly managed database passwords"
        )


def check_images(services: dict, reuse: bool) -> None:
    for role in ("rag_backend", "rag_reranker", "indexer_worker"):
        if role not in services:
            continue
        service = services[role]
        args = service["build"].get("args", {})
        variant = args.get("TORCH_VARIANT") or args.get(
            "RAG_BACKEND_RERANKER_EXTRA", ""
        ).removeprefix("local-reranker-")
        if variant == "gpu" and not service.get("deploy", {}).get("resources", {}).get(
            "reservations", {}
        ).get("devices"):
            raise ValueError(f"{role} requires an NVIDIA device")
        if reuse:
            # Older builds could overwrite the CPU tag. Check the installed
            # wheel without a device, provider call or worker startup.
            probe = (
                "import torch; sys.exit(bool(torch.version.cuda) != (sys.argv[1] == 'gpu'))"
                if variant
                else "sys.exit(find_spec('sentence_transformers') is not None)"
            )
            if variant and role == "rag_backend":
                probe = (
                    "assert find_spec('sentence_transformers') is not None; " + probe
                )
            subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--pull",
                    "never",
                    "--network",
                    "none",
                    "--entrypoint",
                    "python",
                    service["image"],
                    "-c",
                    "import sys; from importlib.util import find_spec; " + probe,
                    variant,
                ],
                check=True,
            )


if __name__ == "__main__":
    try:
        model = json.load(sys.stdin)
        mode = sys.argv[1]
        if mode == "project":
            print(model["name"])
        elif mode == "volumes":
            policy, available, mounted, previous = sys.argv[2:]
            print(
                storage_state(
                    model, policy, set(available.splitlines()), mounted, previous
                )
            )
        elif mode == "authentication":
            print(source_authentication(model["services"]))
        elif mode == "managed":
            managed_settings(model["services"])
        elif mode == "callback":
            if not model["services"]["rag_backend"]["environment"].get(
                "RAG_WORKER_CALLBACK_SECRET"
            ):
                raise ValueError("Restore the existing worker signing credential")
        elif mode in ("build", "reuse"):
            check_images(model["services"], mode == "reuse")
        else:
            raise ValueError("Unknown deployment check")
    except (
        KeyError,
        OSError,
        TypeError,
        ValueError,
        subprocess.CalledProcessError,
    ) as error:
        sys.exit(
            str(error) if isinstance(error, ValueError) else "Deployment check failed"
        )
