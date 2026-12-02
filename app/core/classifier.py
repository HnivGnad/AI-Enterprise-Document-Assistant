import os
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from threading import Lock

from app.ai.preprocessing.parsing import ParsedSection
from ml.inference.classifier import (
    ArtifactClassifier,
    Classification,
    ClassifierUnavailable,
)

_classifier_lock = Lock()


@lru_cache(maxsize=1)
def _load_classifier(path: Path) -> ArtifactClassifier:
    return ArtifactClassifier.load(path)


def _predict(directory: str, text: str) -> Classification:
    # Both the model and its tokenizer are reused across requests.
    with _classifier_lock:
        return _load_classifier(Path(directory)).classify(text)


def classify_text(text: str) -> Classification:
    directory = os.environ.get("CLASSIFIER_ARTIFACT_DIR", "").strip()
    if not directory:
        raise ClassifierUnavailable("Classifier is not configured")
    return _predict(directory, text)


def classify_sections(sections: Iterable[ParsedSection]) -> Classification | None:
    directory = os.environ.get("CLASSIFIER_ARTIFACT_DIR", "").strip()
    if not directory:
        return None
    return _predict(directory, "\n\n".join(section.text for section in sections))
