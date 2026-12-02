"""Fit the classical models using the training partition and score validation."""

import argparse
import json
import math
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from ml.classification import (
    ARTIFACTS,
    artifact_bytes,
    evaluate,
    metadata,
    prepare,
    runtime,
    write_json,
)
from ml.datasets.splits import SEED, load_partition


def fit(kind: str, output: Path, *, regularization: float = 1.0) -> dict:
    if not math.isfinite(regularization) or regularization <= 0:
        raise ValueError("Regularization C must be positive and finite")
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    estimators = {
        "lr": LogisticRegression(C=regularization, max_iter=1000, random_state=SEED),
        "nb": MultinomialNB(alpha=1.0),
        "svm": LinearSVC(C=1.0, random_state=SEED),
    }
    estimator = estimators[kind]
    model = Pipeline([("tfidf", vectorizer), ("classifier", estimator)])
    meta = metadata(
        kind,
        {
            "tfidf": {"ngram_range": [1, 2], "sublinear_tf": True},
            "classifier": estimator.get_params(),
        },
        ("scikit-learn", "numpy", "scipy", "joblib"),
        "uncalibrated_predict_proba" if kind != "svm" else None,
    )
    train, validation = load_partition("train"), load_partition("validation")
    texts = [prepare(row["text"]) for row in validation]
    start = perf_counter()
    model.fit(
        [prepare(row["text"]) for row in train], [row["label_id"] for row in train]
    )
    elapsed = perf_counter() - start
    output.mkdir(parents=True, exist_ok=False)
    joblib.dump(model, output / "model.joblib", compress=3)
    write_json(output / "metadata.json", meta)
    reloaded = joblib.load(output / "model.joblib")
    np.testing.assert_array_equal(model.predict(texts), reloaded.predict(texts))
    score = evaluate(validation, lambda text: int(reloaded.predict([prepare(text)])[0]))
    report = {
        "partition": "validation",
        "metadata": meta,
        "runtime": runtime(),
        "train_seconds": elapsed,
        "artifact_bytes": artifact_bytes(output),
        **score,
    }
    write_json(output / "validation.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("lr", "nb", "svm"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--lr-c", type=float, default=1.0)
    args = parser.parse_args()
    print(
        json.dumps(
            fit(
                args.kind,
                args.output or ARTIFACTS / args.kind,
                regularization=args.lr_c,
            ),
            indent=2,
        )
    )
