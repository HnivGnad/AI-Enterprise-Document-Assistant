import os

import pytest

from app.core.database import database_engine


@pytest.fixture
def postgres(monkeypatch):
    url = os.environ.get("BACKEND_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set BACKEND_TEST_DATABASE_URL to a migrated integration database")
    monkeypatch.setenv("DATABASE_URL", url)
    database_engine.cache_clear()
    engine = database_engine()
    try:
        yield engine
    finally:
        engine.dispose()
        database_engine.cache_clear()
