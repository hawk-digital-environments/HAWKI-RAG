"""Keep the backend tests independent of deployment authentication settings."""

import os

import pytest


# Child conftests can import the default app before pytest_configure runs.
_auth_environment = pytest.MonkeyPatch()
# LiteLLM imports python-dotenv and can reload deployment settings during a test.
_auth_environment.setenv("PYTHON_DOTENV_DISABLED", "1")
for _name in tuple(os.environ):
    if _name == "RAG_BACKEND_SERVICE_ONLY" or _name.startswith("RAG_BACKEND_AUTH_"):
        _auth_environment.delenv(_name)


def pytest_configure(config: pytest.Config) -> None:
    config.add_cleanup(_auth_environment.undo)
