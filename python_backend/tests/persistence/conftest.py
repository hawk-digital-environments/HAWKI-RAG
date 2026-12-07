"""Shared fixtures for the persistence tests.

The database gate is the root ``database_settings`` fixture, which every
database-backed suite shares. The tests that need a real database are
skipped when no disposable connection string is configured, so the suite
stays green on a machine without PostgreSQL.
"""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from hawki_backend.settings import DatabaseSettings

_BACKEND_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
ALEMBIC_INI = os.path.join(_BACKEND_ROOT, "alembic.ini")


@pytest.fixture(scope="session")
def alembic_config(database_settings: DatabaseSettings) -> Config:
    """Return the configuration the migrations run with."""
    return Config(ALEMBIC_INI)


@pytest.fixture(scope="session")
def migrated(alembic_config: Config) -> Iterator[None]:
    """Bring the owned schema to the latest revision."""
    command.upgrade(alembic_config, "head")
    yield
    command.upgrade(alembic_config, "head")


@pytest.fixture(scope="session")
def engine(database_settings: DatabaseSettings) -> Iterator[Engine]:
    """Return an engine that reaches the test database."""
    created = create_engine(database_settings.dsn, pool_pre_ping=True)
    try:
        yield created
    finally:
        created.dispose()
