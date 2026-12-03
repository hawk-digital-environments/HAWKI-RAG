"""The Alembic environment for the backend's Python-owned schema.

The backend owns one PostgreSQL schema, `hawki_backend`. Its version table
lives in that schema too, so the migration history of the backend is
separate from historical records in `public`.

The schema is created before Alembic creates its version table, because the
version table has to live in a schema that already exists.
"""

import os
from uuid import uuid4

from alembic import context
from sqlalchemy import create_engine, pool, text
from sqlalchemy.engine import Connection

from hawki_backend.historical_archive import INSTALLATION_MARKER, EMPTY_DATABASE
from hawki_backend.persistence.schema import SCHEMA_NAME, metadata
from hawki_backend.text_ingestion.schema import (  # noqa: F401
    ingest_text_events,
    ingest_text_operations,
)
from hawki_backend.workflow_control.schema import operations  # noqa: F401
from hawki_backend.managed_documents.schema import TABLES  # noqa: F401
from hawki_backend.url_ingestion.schema import TABLES as URL_TABLES  # noqa: F401
from hawki_backend.settings import load_database_settings
from hawki_backend.ops.schema import snapshots  # noqa: F401

config = context.config
target_metadata = metadata


def _include_owned_object(
    object_: object,
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: object | None,
) -> bool:
    """Keep only the objects that live in the schema the backend owns.

    The comparison runs over every schema. Exclude historical tables and
    objects outside the operational schema.
    """
    schema = getattr(object_, "schema", None)
    if schema is None:
        schema = getattr(getattr(object_, "table", None), "schema", None)
    return schema == SCHEMA_NAME


def _database_url() -> str:
    """Return the connection string the migrations run against."""
    settings = load_database_settings()
    if settings is None:
        raise RuntimeError(
            "RAG_BACKEND_DB_DSN must be set to run the database migrations"
        )
    return settings.dsn


def run_migrations_offline() -> None:
    """Emit the migrations as SQL, without a database."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        version_table_schema=SCHEMA_NAME,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _migrate(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table_schema=SCHEMA_NAME,
        include_schemas=True,
        include_object=_include_owned_object,
        compare_type=True,
    )
    with context.begin_transaction():
        # Create Alembic's version schema and scope unqualified SQL to it.
        volume = INSTALLATION_MARKER.parent
        fresh = (
            volume.is_mount()
            and not any(volume.iterdir())
            and connection.scalar(text(EMPTY_DATABASE))
        )
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA_NAME}"))
        connection.execute(text(f"SET LOCAL search_path TO {SCHEMA_NAME}"))
        context.run_migrations()
        if (
            fresh
            and not any(volume.iterdir())
            and connection.scalar(
                text(f"SELECT to_regclass('{SCHEMA_NAME}.datasets') IS NOT NULL")
            )
        ):
            # Only the first migration can pair an untouched database and volume.
            # A rolled back transaction leaves an unauthoritative file.
            identity = uuid4().hex
            with INSTALLATION_MARKER.open("x", encoding="ascii") as marker:
                marker.write(identity)
                os.fchmod(marker.fileno(), 0o444)
            connection.execute(
                text(f"COMMENT ON SCHEMA {SCHEMA_NAME} IS 'rawki-fresh:{identity}'")
            )


def run_migrations_online() -> None:
    """Use the caller's transaction for local setup, or the explicit migration DSN."""
    connection = config.attributes.get("connection")
    if connection is not None:
        _migrate(connection)
        return
    engine = create_engine(_database_url(), poolclass=pool.NullPool)
    try:
        with engine.begin() as connection:
            _migrate(connection)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
