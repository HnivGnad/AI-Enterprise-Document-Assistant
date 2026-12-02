from sqlalchemy import inspect, text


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
