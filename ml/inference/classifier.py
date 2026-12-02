"""In-process classifier contract for trusted, locally generated artifacts."""

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import joblib

from ml.classification import MAX_CHARS, SCHEMA_VERSION, prepare
from ml.datasets.corpus import LABELS


class ClassifierUnavailable(RuntimeError):
    """The configured local classifier failed to load or score."""


class InvalidClassifierInput(ValueError):
    """The classifier needs a nonempty normalized document."""


@dataclass(frozen=True)
class Classification:
    category_id: int
    category: str
    confidence: float
    model_version: str


class ArtifactClassifier:
    def __init__(
        self,
        probabilities: Callable[[str], Sequence[float]],
        model_version: str,
        confidence_semantics: str,
    ):
        self._probabilities = probabilities
        self.model_version = model_version
        self.confidence_semantics = confidence_semantics

    @classmethod
    def load(cls, path: Path) -> "ArtifactClassifier":
        """Load once from a trusted directory, reusing the instance for predictions."""
        try:
            meta = json.loads((path / "metadata.json").read_text(encoding="utf-8"))
            if (
                meta["schema_version"] != SCHEMA_VERSION
                or meta["labels"] != list(LABELS)
                or meta["max_chars"] != MAX_CHARS
                or not isinstance(meta["model_version"], str)
                or not meta["model_version"]
            ):
                raise ValueError("Incompatible classifier metadata")
            confidence = meta["confidence"]
            if meta["kind"] == "distilbert" and confidence == "uncalibrated_softmax":
                from ml.inference.transformer import TransformerPredictor

                settings = meta["settings"]
                max_tokens = settings["max_tokens"]
                if (
                    settings["smoke"]
                    or type(max_tokens) is not int
                    or not 3 <= max_tokens <= 512
                ):
                    raise ValueError("Incompatible transformer settings")
                predictor = TransformerPredictor(path, max_tokens)
                if predictor.model.config.id2label != dict(enumerate(LABELS)):
                    raise ValueError("Incompatible transformer labels")

                def probabilities(text: str) -> list[float]:
                    return predictor.probabilities(text).tolist()

            elif (
                meta["kind"] in {"lr", "nb"}
                and confidence == "uncalibrated_predict_proba"
            ):
                estimator = joblib.load(path / "model.joblib")
                if list(estimator.classes_) != list(range(len(LABELS))):
                    raise ValueError("Incompatible estimator labels")

                def probabilities(text: str) -> list[float]:
                    return estimator.predict_proba([prepare(text)])[0].tolist()

            else:
                raise ValueError("Unsupported classifier or confidence method")
        except Exception as exc:
            raise ClassifierUnavailable(
                "Local classifier artifact is unavailable"
            ) from exc
        return cls(probabilities, meta["model_version"], confidence)

    def classify(self, text: str) -> Classification:
        if not prepare(text):
            raise InvalidClassifierInput("Document text is empty")
        try:
            scores = self._probabilities(text)
            if len(scores) != len(LABELS) or any(
                not math.isfinite(score) or not 0 <= score <= 1 for score in scores
            ):
                raise ValueError("Invalid classifier probabilities")
            category_id = max(range(len(LABELS)), key=scores.__getitem__)
        except Exception as exc:
            raise ClassifierUnavailable(
                "Local classifier could not score the text"
            ) from exc
        return Classification(
            category_id,
            LABELS[category_id],
            float(scores[category_id]),
            self.model_version,
        )
