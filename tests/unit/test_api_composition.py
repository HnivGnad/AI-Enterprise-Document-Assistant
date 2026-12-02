import pytest


@pytest.mark.parametrize(
    "path", ["/api/v1/search", "/api/v1/chat", "/api/v1/summarize"]
)
def test_api_router_is_exposed_by_public_app(request_api, path):
    response = request_api("GET", "/openapi.json")

    assert response.status_code == 200
    operation = response.json()["paths"][path]["post"]
    assert "application/json" in operation["requestBody"]["content"]
    assert "200" in operation["responses"]
