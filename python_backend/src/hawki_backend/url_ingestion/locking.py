"""PostgreSQL locks shared by generation claims and execution reconciliation."""

from sqlalchemy.engine import Connection

from hawki_backend.persistence.engine import lock_transaction

from .identity import digest


def lock_key(value: str) -> int:
    return int.from_bytes(bytes.fromhex(digest(value))[:8], "big", signed=True)


def lock(connection: Connection, value: str) -> None:
    lock_transaction(connection, lock_key(value))
