"""Score frozen candidates on the held-out split and verify local MLflow persistence."""

import argparse
import json
from pathlib import Path

import joblib
import mlflow
import torch
from mlflow import MlflowClient

from ml.classification import (
    ARTIFACTS,
    artifact_bytes,
    evaluate,
    prepare,
    runtime,
    write_json,
)
from ml.datasets.corpus import LABELS
from ml.datasets.splits import load_partition
from ml.evaluation.select_classifier import SELECTION, sha256
from ml.inference.classifier import ArtifactClassifier

METRIC_KEYS = (
    "accuracy",
    "macro_precision",
    "macro_recall",
    "macro_f1",
    "latency_ms_p50",
    "latency_ms_p95",
    "documents",
    "artifact_bytes",
)


def score(candidate: dict, test: list[dict], verify_original_files: bool) -> dict:
    name = candidate["artifact"]
    path = ARTIFACTS / name
    meta = candidate["metadata"]
    if json.loads((path / "metadata.json").read_text(encoding="utf-8")) != meta:
        raise ValueError(
            f"Artifact metadata differs from the frozen validation run: {name}"
        )
    if verify_original_files:
        for filename, digest in candidate["sha256"].items():
            if sha256(path / filename) != digest:
                raise ValueError(f"Artifact checksum mismatch: {name}/{filename}")
    if meta["kind"] == "distilbert":
        torch.set_num_threads(meta["settings"]["threads"])
    if meta["kind"] == "svm":
        estimator = joblib.load(path / "model.joblib")

        def predict(text: str) -> int:
            return int(estimator.predict([prepare(text)])[0])

    else:
        classifier = ArtifactClassifier.load(path)

        def predict(text: str) -> int:
            return classifier.classify(text).category_id

    return {
        "artifact": name,
        "model_version": meta["model_version"],
        "artifact_bytes": artifact_bytes(path),
        **evaluate(test, predict),
    }


def record(candidate: dict, result: dict, selected: bool) -> str:
    meta = candidate["metadata"]
    with mlflow.start_run(run_name=result["artifact"]) as active:
        mlflow.set_tags(
            {
                "partition": "test",
                "selected_on_validation": str(selected).lower(),
                "model_version": result["model_version"],
            }
        )
        mlflow.log_params(
            {
                "dataset_version": meta["dataset_version"],
                "split_sha256": meta["split_sha256"],
                "seed": meta["seed"],
                "kind": meta["kind"],
                "confidence": meta["confidence"],
                "settings": json.dumps(meta["settings"], sort_keys=True),
            }
        )
        metrics = {f"test_{key}": float(result[key]) for key in METRIC_KEYS}
        metrics.update(
            validation_macro_f1=candidate["macro_f1"],
            validation_accuracy=candidate["accuracy"],
            train_seconds=candidate["train_seconds"],
        )
        mlflow.log_metrics(metrics)
        mlflow.log_dict({"labels": list(LABELS), **result}, "held_out.json")
        mlflow.log_dict(meta, "metadata.json")
        run_id = active.info.run_id
    client = MlflowClient()
    saved = client.get_run(run_id)
    artifacts = {entry.path for entry in client.list_artifacts(run_id)}
    if (
        saved.info.status != "FINISHED"
        or saved.data.metrics != metrics
        or artifacts != {"held_out.json", "metadata.json"}
    ):
        raise RuntimeError(f"MLflow did not persist the expected evidence for {run_id}")
    return run_id


def run(output: Path, verify_original_files: bool) -> None:
    if output.exists():
        raise FileExistsError(output)
    decision = json.loads(SELECTION.read_text(encoding="utf-8"))
    if decision["partition"] != "validation":
        raise ValueError("Expected a frozen validation decision")
    test = load_partition("test")
    tracking = Path("mlruns")
    tracking.mkdir(exist_ok=True)
    mlflow.set_tracking_uri("sqlite:///mlruns/classification.db")
    client = MlflowClient()
    name = "enterprise-classification-v1"
    if client.get_experiment_by_name(name) is None:
        client.create_experiment(
            name, artifact_location=(tracking / "artifacts").resolve().as_uri()
        )
    experiment = mlflow.set_experiment(name)
    results = []
    for candidate in decision["candidates"]:
        result = score(candidate, test, verify_original_files)
        result["mlflow_run_id"] = record(
            candidate, result, candidate["artifact"] == decision["selected_artifact"]
        )
        results.append(result)
    output.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "partition": "test",
        "labels": list(LABELS),
        "selection": str(SELECTION.as_posix()),
        "selected_model_version": decision["selected_model_version"],
        "runtime": runtime(),
        "mlflow_version": mlflow.__version__,
        "mlflow_experiment_id": experiment.experiment_id,
        "mlflow_tracking_uri": mlflow.get_tracking_uri(),
        "results": results,
    }
    write_json(output, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("mlruns/held_out.json"))
    parser.add_argument("--verify-original-files", action="store_true")
    args = parser.parse_args()
    run(args.output, args.verify_original_files)
