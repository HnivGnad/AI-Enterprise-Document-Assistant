import json

import pytest

from ml.datasets.corpus import LABELS
from ml.inference.classifier import (
    ArtifactClassifier,
    ClassifierUnavailable,
    InvalidClassifierInput,
)
from ml.training.train_baseline import fit


def test_classical_artifact_loads_and_classifies(tmp_path):
    output = tmp_path / "lr"
    report = fit("lr", output)
    adapter = ArtifactClassifier.load(output)
    prediction = adapter.classify(
        "Submit the invoice so Accounts Payable can schedule the payment."
    )
    assert prediction.category == LABELS[prediction.category_id]
    assert 0 <= prediction.confidence <= 1
    assert prediction.model_version == report["metadata"]["model_version"]
    assert adapter.confidence_semantics == "uncalibrated_predict_proba"
    assert prediction == adapter.classify(
        "  Submit the invoice so Accounts Payable can schedule the payment.\n"
    )
    with pytest.raises(InvalidClassifierInput):
        adapter.classify(" \t")


def test_bad_artifact_fails_with_stable_error(tmp_path):
    with pytest.raises(ClassifierUnavailable, match="artifact is unavailable"):
        ArtifactClassifier.load(tmp_path)
    (tmp_path / "metadata.json").write_text(
        json.dumps({"schema_version": 99}), encoding="utf-8"
    )
    with pytest.raises(ClassifierUnavailable, match="artifact is unavailable"):
        ArtifactClassifier.load(tmp_path)
