from unittest.mock import Mock

import pytest

from app.core.classifier import _load_classifier
from ml.inference.classifier import (
    ArtifactClassifier,
    Classification,
    InvalidClassifierInput,
)


@pytest.fixture
def loader(monkeypatch, tmp_path):
    _load_classifier.cache_clear()
    monkeypatch.setenv("CLASSIFIER_ARTIFACT_DIR", str(tmp_path))
    load = Mock()
    monkeypatch.setattr(ArtifactClassifier, "load", load)
    try:
        yield load
    finally:
        _load_classifier.cache_clear()


def test_classify_loads_lazily_and_returns_exact_adapter_fields(loader, request_api):
    classifier = loader.return_value
    classifier.classify.return_value = Classification(
        1, "Finance", 0.8, "distilbert-test"
    )

    assert request_api("GET", "/openapi.json").status_code == 200
    loader.assert_not_called()

    for _ in range(2):
        response = request_api(
            "POST", "/api/v1/classify", json={"text": "  invoices  "}
        )
        assert response.status_code == 200
        assert response.json() == {
            "category_id": 1,
            "category": "Finance",
            "confidence": 0.8,
            "model_version": "distilbert-test",
        }
    loader.assert_called_once()
    assert [call.args for call in classifier.classify.call_args_list] == [
        ("invoices",),
        ("invoices",),
    ]


def test_classify_rejects_invalid_input_without_echoing_it(loader, request_api):
    for payload in ({"text": " "}, {"text": "valid", "artifact_path": "private"}):
        response = request_api("POST", "/api/v1/classify", json=payload)
        assert response.status_code == 422
        assert response.json() == {"detail": "Invalid request"}
    loader.assert_not_called()

    loader.return_value.classify.side_effect = InvalidClassifierInput("private text")
    response = request_api("POST", "/api/v1/classify", json={"text": "example"})
    assert response.status_code == 422
    assert response.json() == {"detail": "Document text is empty"}


@pytest.mark.parametrize("configured", [False, True])
def test_unavailable_classification_is_sanitized(
    monkeypatch, tmp_path, request_api, configured
):
    if configured:
        monkeypatch.setenv(
            "CLASSIFIER_ARTIFACT_DIR", str(tmp_path / "private-missing-artifact")
        )
    else:
        monkeypatch.delenv("CLASSIFIER_ARTIFACT_DIR", raising=False)
    response = request_api("POST", "/api/v1/classify", json={"text": "Invoice remarks"})
    assert response.status_code == 503
    assert response.json() == {"detail": "Classification service unavailable"}
