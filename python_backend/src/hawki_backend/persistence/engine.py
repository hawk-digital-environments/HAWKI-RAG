"""Construction of the database engine the backend uses."""

import logging

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from hawki_backend.settings import DatabaseSettings

_logger = logging.getLogger(__name__)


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


def log_unavailable(error: Exception, store: str) -> None:
    """Record that a store could not be reached, without the driver's message.

    The driver's message can name the host, the port, the database and the
    account, so it is never logged. The error type and the SQLSTATE are
    enough to tell a refused connection from a broken statement.

    Args:
        error: The database error that was caught.
        store: The store that could not answer, such as ``grant`` or
            ``dataset``. It names the store in the logged message.
    """
    original = getattr(error, "orig", None)
    _logger.error(
        "the %s store could not be reached",
        store,
        extra={
            "error_type": type(original).__name__ if original else type(error).__name__,
            "sqlstate": getattr(original, "sqlstate", None),
        },
    )


__all__ = ["build_engine", "log_unavailable"]
