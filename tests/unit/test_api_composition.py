def test_search_is_exposed_by_public_app(request_api):
    response = request_api("GET", "/openapi.json")

    assert response.status_code == 200
    operation = response.json()["paths"]["/api/v1/search"]["post"]
    assert "application/json" in operation["requestBody"]["content"]
    assert "200" in operation["responses"]
