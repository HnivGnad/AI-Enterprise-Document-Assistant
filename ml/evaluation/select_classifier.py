"""Freeze a classifier choice using validation reports only."""

import hashlib
import json
from pathlib import Path

from ml.classification import ARTIFACTS, write_json

CANDIDATES = ("lr", "nb", "svm", "distilbert", "lr-c4", "distilbert-lr5e5")
SELECTION = Path("experiments/classification/selection_v1.json")


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def rank(entry: dict) -> tuple:
    return (
        -entry["macro_f1"],
        -entry["accuracy"],
        entry["artifact_bytes"],
        entry["artifact"],
    )


def select() -> dict:
    results = []
    for name in CANDIDATES:
        artifact = ARTIFACTS / name
        report = json.loads((artifact / "validation.json").read_text(encoding="utf-8"))
        meta = report["metadata"]
        if report["partition"] != "validation" or meta["settings"].get("smoke"):
            raise ValueError(f"Expected a full validation run for {name}")
        keys = (
            "accuracy",
            "macro_f1",
            "latency_ms_p50",
            "latency_ms_p95",
            "artifact_bytes",
            "train_seconds",
        )
        results.append(
            {
                "artifact": name,
                "metadata": meta,
                **{key: report[key] for key in keys},
                "sha256": {
                    path.name: sha256(path)
                    for path in sorted(artifact.iterdir())
                    if path.is_file()
                },
            }
        )
    if len({entry["metadata"]["split_sha256"] for entry in results}) != 1:
        raise ValueError("Candidates evaluated on different split manifests")
    deployment = min(
        (entry for entry in results if entry["metadata"]["confidence"] is not None),
        key=rank,
    )
    return {
        "partition": "validation",
        "deployment_rule": "Highest macro F1, then accuracy, then smallest artifact, then name; requires a confidence output.",
        "selected_artifact": deployment["artifact"],
        "selected_model_version": deployment["metadata"]["model_version"],
        "candidates": results,
    }


if __name__ == "__main__":
    decision = select()
    if SELECTION.exists():
        original = json.loads(SELECTION.read_text(encoding="utf-8"))
        if decision["selected_model_version"] != original["selected_model_version"]:
            raise SystemExit(
                "Reproduced validation winner differs from the frozen selection"
            )
    else:
        SELECTION.parent.mkdir(parents=True, exist_ok=True)
        write_json(SELECTION, decision)
    print(
        json.dumps(
            {
                key: decision[key]
                for key in ("selected_artifact", "selected_model_version")
            }
        )
    )
