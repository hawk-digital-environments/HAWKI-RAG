"""Read-only pre-start check inside the backend with its restricted credentials."""

import hashlib
import json
import os
from pathlib import Path
import sys

from sqlalchemy import text

from hawki_backend.historical_archive import (
    INSTALLATION_MARKER,
    read_installation_marker,
    require_unreserved,
)
from hawki_backend.persistence.engine import build_engine
from hawki_backend.readiness import check_database
from hawki_backend.settings import load_auth_settings, load_database_settings


# Both connections must reach the same running database during legacy verification.
DATABASE_INSTANCE = "SELECT json_build_array(current_database(), extract(epoch FROM pg_postmaster_start_time()))::text"


def verify() -> list[dict]:
    if load_auth_settings() is None:
        raise ValueError("Service authentication is required")
    check_database(os.environ)
    engine = build_engine(load_database_settings())
    try:
        with engine.connect() as connection:
            database_instance = connection.scalar(text(DATABASE_INSTANCE))
            comment = connection.scalar(
                text(
                    "SELECT obj_description('hawki_backend'::regnamespace, 'pg_namespace')"
                )
            )
    finally:
        engine.dispose()
    marker = INSTALLATION_MARKER
    if marker.is_symlink():
        raise ValueError("Invalid shared installation marker")
    if marker.exists() or (comment or "").startswith("rawki-fresh:"):
        identity, digest = read_installation_marker(marker)
        attestation = f"rawki-fresh:{identity}"
        if digest:
            attestation += f":{digest}"
        if comment != attestation:
            raise ValueError(
                "Database and shared storage belong to different installations"
            )
    if not os.environ.get("RAG_BACKEND_HISTORICAL_ARCHIVE_ROOT"):
        raise ValueError("Historical archive location is missing")
    require_unreserved({})
    if marker.is_file():
        return []
    archive = Path(os.environ["RAG_BACKEND_HISTORICAL_ARCHIVE_ROOT"])
    rows = [
        row
        for path in sorted(archive.glob("*.json"))
        for row in json.loads(path.read_bytes())["legacy_rows"]
    ]
    if not rows:
        raise ValueError("Missing historical row evidence")
    print(database_instance)
    return rows


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--compare"]:
            for digest in sys.stdin:
                rows = json.loads(next(sys.stdin))
                if (
                    sum(
                        hashlib.sha256(
                            json.dumps(row, sort_keys=True).encode()
                        ).hexdigest()
                        == digest.strip()
                        for row in rows
                    )
                    != 1
                ):
                    raise ValueError("Historical row differs")
        else:
            if os.getuid() == 0:
                os.setgroups([])
                os.setgid(int(os.environ["PGID"]))
                os.setuid(int(os.environ["PUID"]))
            for row in verify():
                schema, table = row["table"].split(".")
                if schema != "public" or not table.isidentifier() or not row["key"]:
                    raise ValueError("Invalid archive row")
                print(table, row["sha256"], json.dumps(row["key"]), sep="\t")
    except Exception:
        sys.exit(
            "Installation identity, restricted role or historical evidence failed verification"
        )
