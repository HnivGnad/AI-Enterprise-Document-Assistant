"""Shared preprocessing, metadata and evaluation for offline classification."""

import hashlib
import json
import platform
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)

from app.ai.preprocessing.chunking import normalize_text
from ml.datasets.corpus import LABELS, VERSION
from ml.datasets.splits import MANIFEST, SEED

ARTIFACTS = Path("artifacts/models")
SCHEMA_VERSION = 1
MAX_CHARS = 8192


def prepare(text: str) -> str:
    return normalize_text(text)[:MAX_CHARS]


def write_json(path: Path, data: dict) -> None:
    path.write_bytes((json.dumps(data, indent=2) + "\n").encode())


def metadata(
    kind: str, settings: dict, libraries: tuple[str, ...], confidence: str | None
) -> dict:
    manifest_hash = hashlib.sha256(
        MANIFEST.read_text(encoding="utf-8").encode()
    ).hexdigest()
    identity = {
        "schema_version": SCHEMA_VERSION,
        "kind": kind,
        "labels": list(LABELS),
        "dataset_version": VERSION,
        "split_sha256": manifest_hash,
        "seed": SEED,
        "max_chars": MAX_CHARS,
        "settings": settings,
        "libraries": {name: version(name) for name in libraries},
        "confidence": confidence,
    }
    revision = hashlib.sha256(
        json.dumps(identity, sort_keys=True).encode()
    ).hexdigest()[:16]
    return {**identity, "model_version": f"{kind}-{revision}"}


def runtime() -> dict:
    return {
        "platform": platform.platform(),
        "processor": platform.processor(),
        "python": platform.python_version(),
        "device": "cpu",
    }


def evaluate(rows: list[dict], predict: Callable[[str], int]) -> dict:
    predict(rows[0]["text"])  # Warm the local model, tokenizer and dispatch path.
    predictions, durations = [], []
    for row in rows:
        start = perf_counter()
        predictions.append(predict(row["text"]))
        durations.append(1000 * (perf_counter() - start))
    actual = [row["label_id"] for row in rows]
    label_ids = list(range(len(LABELS)))
    precision, recall, f1, _ = precision_recall_fscore_support(
        actual, predictions, labels=label_ids, average="macro", zero_division=0
    )
    return {
        "documents": len(rows),
        "accuracy": accuracy_score(actual, predictions),
        "macro_precision": precision,
        "macro_recall": recall,
        "macro_f1": f1,
        "confusion_matrix": confusion_matrix(
            actual, predictions, labels=label_ids
        ).tolist(),
        "latency_ms_p50": median(durations),
        "latency_ms_p95": quantiles(durations, n=100, method="inclusive")[94],
        "errors": [
            {"id": row["id"], "actual": row["label_id"], "predicted": prediction}
            for row, prediction in zip(rows, predictions, strict=True)
            if row["label_id"] != prediction
        ],
    }


def artifact_bytes(path: Path, excluding: str = "validation.json") -> int:
    return sum(
        entry.stat().st_size
        for entry in path.rglob("*")
        if entry.is_file() and entry.name != excluding
    )
