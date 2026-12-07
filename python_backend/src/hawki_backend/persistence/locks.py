"""PostgreSQL row and advisory locks that serialize backend mutations."""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager

import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine


def lock_key(name: str) -> int:
    """Return the advisory-lock key for one lock name.

    Advisory locks share one signed 64-bit key space per database. Callers
    prefix the name with its owner (``url-source:``, ``managed-document:``, …)
    so unrelated locks keep separate names. Keys are never persisted, so every
    participant in one lock must derive its key through this function.

    Args:
        name: The lock name.

    Returns:
        The signed 64-bit key that names the lock inside PostgreSQL.
    """
    return int.from_bytes(
        hashlib.sha256(name.encode()).digest()[:8], "big", signed=True
    )


def locked_row(
    connection: Connection, table: sa.Table, *conditions: object
) -> dict | None:
    """Return one row locked until the transaction ends.

    Args:
        connection: The connection whose transaction holds the lock.
        table: The table to read.
        *conditions: Column expressions selecting the row.

    Returns:
        The locked row as a dictionary, or None when no row matches.
    """
    row = (
        connection.execute(sa.select(table).where(*conditions).with_for_update())
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def advisory_xact_lock(connection: Connection, key: int) -> None:
    """Hold one advisory key until the connection's transaction ends.

    Other dialects have no advisory locks, so they skip the statement. Only a
    PostgreSQL run proves that two transactions exclude each other.

    Args:
        connection: The connection whose transaction holds the lock.
        key: The key returned by `lock_key`.
    """
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


@contextmanager
def try_advisory_session_lock(engine: Engine, key: int) -> Iterator[bool]:
    """Hold one advisory session lock for the duration of the block.

    A session lock outlives transactions, so the same connection stays checked
    out until the lock is released. If the release fails, the connection is
    discarded: closing it is what returns the lock to PostgreSQL.

    Args:
        engine: The engine that supplies the pinned connection.
        key: The key returned by `lock_key`.

    Yields:
        True when this connection holds the lock, or when the dialect has no
        advisory locks. False when another session already holds the key.
    """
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
