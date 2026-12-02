from app.core.database import database_engine


def test_readiness_reports_unconfigured_database(monkeypatch, request_api):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    database_engine.cache_clear()
    response = request_api("GET", "/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert request_api("GET", "/health").status_code == 200


def test_readiness_sanitizes_malformed_database_port(monkeypatch, request_api):
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+psycopg://test@localhost:notaport/example"
    )
    database_engine.cache_clear()

    response = request_api("GET", "/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
