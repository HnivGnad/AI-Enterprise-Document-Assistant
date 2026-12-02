import os

import pytest
from sqlalchemy import inspect, text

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


def test_postgres_schema_and_readiness(postgres, request_api):
    with postgres.connect() as connection:
        assert connection.scalar(text("SELECT 1")) == 1
        schema = inspect(connection)
        assert {"documents", "document_chunks", "conversations", "messages"} <= set(
            schema.get_table_names()
        )
        assert schema.get_unique_constraints("documents")[0]["column_names"] == [
            "file_hash"
        ]
        for child, parent in [
            ("document_chunks", "documents"),
            ("messages", "conversations"),
        ]:
            (foreign_key,) = schema.get_foreign_keys(child)
            assert foreign_key["referred_table"] == parent
            assert foreign_key["options"]["ondelete"] == "CASCADE"

    response = request_api("GET", "/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
