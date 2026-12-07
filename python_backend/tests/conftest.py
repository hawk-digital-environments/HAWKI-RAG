"""Keep the backend tests independent of deployment authentication settings."""

import os

import pytest

from hawki_backend.settings import DatabaseSettings, load_database_settings
from persistence.guard import is_disposable_database


# Child conftests can import the default app before pytest_configure runs.
_auth_environment = pytest.MonkeyPatch()
# LiteLLM imports python-dotenv and can reload deployment settings during a test.
_auth_environment.setenv("PYTHON_DOTENV_DISABLED", "1")
for _name in tuple(os.environ):
    if _name == "RAG_BACKEND_SERVICE_ONLY" or _name.startswith("RAG_BACKEND_AUTH_"):
        _auth_environment.delenv(_name)


def pytest_configure(config: pytest.Config) -> None:
    config.add_cleanup(_auth_environment.undo)


@pytest.fixture(scope="session")
def database_settings() -> DatabaseSettings:
    """Return the one disposable database that every database-backed suite shares.

    The database-backed tests are destructive: they migrate the schema and
    delete or truncate the owned tables. They only run against a database
    that the operator has marked as disposable, whose name ends with
    ``_test``. Everything else skips, so a real application database never
    runs them even if its connection string is exported by accident.

    The guard itself lives in ``persistence/guard.py``, in one place. This
    fixture is session-scoped on purpose: pytest resolves it before the
    function-scoped fixtures that clear ``RAG_BACKEND_DB_*`` from the
    environment.
    """
    settings = load_database_settings()
    if settings is None:
        pytest.skip("no database is configured for the database-backed tests")
    if not is_disposable_database(settings.dsn, os.environ):
        pytest.skip(
            "the database-backed tests need a disposable test database: set "
            "RAG_BACKEND_DB_TESTING=1 and use a database whose name ends "
            "with _test"
        )
    return settings
