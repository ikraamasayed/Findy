"""Shared test setup.

The database URL is pointed at a temporary SQLite file *before* the app is
imported, so the tests never touch a real database and never need Postgres.
Every test starts with empty tables.
"""

import os
import tempfile
from pathlib import Path

_DB_PATH = Path(tempfile.mkdtemp()) / "findy-test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_PATH}"
os.environ["BASE_URL"] = "http://testserver"
os.environ["ADMIN_KEY"] = "test-admin-key"
# The POST limit would fire part-way through the suite; tests/test_rate_limit.py
# turns it on with its own small limit.
os.environ["POST_LIMIT_PER_MINUTE"] = "0"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import SQLModel  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def empty_tables():
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
