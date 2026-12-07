"""Database engine and PostgreSQL lock primitives used by the backend."""

from collections.abc import Iterator
from contextlib import contextmanager

import sqlalchemy as sa
from sqlalchemy import create_engine
from sqlalchemy.engine import Connection, Engine

from hawki_backend.settings import DatabaseSettings


def build_engine(settings: DatabaseSettings) -> Engine:
    """Build an engine that reaches the Python-owned schema.

    The pool is small and the timeouts are short. A grant lookup sits on
    the request path, so an unavailable database has to fail fast and be
    reported as unavailable rather than hold a request open.

    Args:
        settings: The validated database configuration.

    Returns:
        The engine. Its caller owns it and disposes it.
    """
    return create_engine(
        settings.dsn,
        # Workflow preparation can contain server-side provider credentials.
        hide_parameters=True,
        pool_size=settings.pool_size,
        max_overflow=0,
        pool_timeout=settings.pool_timeout_seconds,
        pool_recycle=settings.pool_recycle_seconds,
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": settings.connect_timeout_seconds,
            "options": f"-c statement_timeout={settings.statement_timeout_ms}",
        },
    )


def locked_row(
    connection: Connection, table: sa.Table, *conditions: object
) -> dict | None:
    row = (
        connection.execute(sa.select(table).where(*conditions).with_for_update())
        .mappings()
        .first()
    )
    return dict(row) if row else None


def lock_transaction(connection: Connection, key: int) -> None:
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


@contextmanager
def try_session_lock(engine: Engine, key: int) -> Iterator[bool]:
    """Keep the same connection checked out until its advisory lock is released."""
    connection = engine.connect()
    acquired = False
    try:
        postgres = connection.dialect.name == "postgresql"
        if postgres:
            acquired = connection.execute(
                sa.text("SELECT pg_try_advisory_lock(:key)"), {"key": key}
            ).scalar_one()
            connection.commit()
        yield acquired or not postgres
    finally:
        try:
            if acquired:
                connection.execute(
                    sa.text("SELECT pg_advisory_unlock(:key)"), {"key": key}
                )
                connection.commit()
        except BaseException:
            connection.invalidate()
            raise
        finally:
            connection.close()
