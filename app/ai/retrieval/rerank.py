from collections.abc import Sequence
from functools import lru_cache
from math import isfinite
from pathlib import Path
from threading import Lock
from typing import Protocol

RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L2-v2"
RERANKER_REVISION = "1b5cd67b15209f24824c50370e0397743aa9b787"


class RerankerUnavailable(RuntimeError):
    pass


class Reranker(Protocol):
    def score(self, query: str, passages: Sequence[str]) -> list[float]: ...


class CrossEncoderReranker:
    def __init__(
        self,
        cache_dir: Path = Path(".local/huggingface/hub"),
        *,
        local_files_only: bool = True,
    ) -> None:
        self._cache_dir = cache_dir
        self._local_files_only = local_files_only
        self._model = None
        self._lock = Lock()

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        if not passages:
            return []

        with self._lock:
            try:
                if self._model is None:
                    from sentence_transformers import CrossEncoder
                    from torch.nn import Identity

                    self._model = CrossEncoder(
                        RERANKER_MODEL,
                        revision=RERANKER_REVISION,
                        max_length=512,
                        device="cpu",
                        activation_fn=Identity(),
                        cache_folder=str(self._cache_dir),
                        local_files_only=self._local_files_only,
                        trust_remote_code=False,
                        token=False,
                        model_kwargs={"use_safetensors": True},
                    )
                values = self._model.predict(
                    [(query, text) for text in passages],
                    batch_size=16,
                    show_progress_bar=False,
                )
                scores = [float(value) for value in values]
            except (ImportError, OSError, RuntimeError, TypeError, ValueError):
                raise RerankerUnavailable("Local reranking unavailable") from None

        if len(scores) != len(passages) or not all(isfinite(score) for score in scores):
            raise RerankerUnavailable("Local reranker returned invalid scores")
        return scores


@lru_cache(maxsize=1)
def local_reranker() -> Reranker:
    return CrossEncoderReranker()


if __name__ == "__main__":
    reranker = CrossEncoderReranker(local_files_only=False)
    print(
        RERANKER_MODEL,
        RERANKER_REVISION,
        reranker.score("When is the deadline?", ["Claims are due in fourteen days."]),
    )
