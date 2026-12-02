from collections.abc import Sequence
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DIMENSIONS = 384
MAX_TOKENS = 256
SPECIAL_TOKENS = 2


class EmbeddingInputError(ValueError):
    """The input cannot be embedded within the model's token budget."""


class EmbeddingUnavailable(RuntimeError):
    """The configured embedding model could not produce compatible vectors."""


class MiniLMEmbedder:
    """CPU embedding provider and source tokenizer for the pinned MiniLM revision."""

    model_id = MODEL_ID
    model_revision = MODEL_REVISION
    dimensions = DIMENSIONS
    max_tokens: int | None = MAX_TOKENS
    special_tokens = SPECIAL_TOKENS

    def __init__(
        self,
        cache_dir: Path = Path(".local/huggingface/hub"),
        *,
        local_files_only: bool = False,
        batch_size: int = 32,
    ) -> None:
        if batch_size < 1:
            raise ValueError("Embedding batch size must be positive.")
        self._cache_dir = cache_dir
        self._local_files_only = local_files_only
        self._batch_size = batch_size
        self._model: SentenceTransformer | None = None
        self._model_lock = Lock()

    def _get_model(self) -> "SentenceTransformer":
        if self._model is None:
            try:
                model = self._load_model()
            except (ImportError, OSError, RuntimeError, ValueError):
                raise EmbeddingUnavailable(
                    "The embedding model is unavailable."
                ) from None
            if (
                model.get_sentence_embedding_dimension() != DIMENSIONS
                or model.max_seq_length != MAX_TOKENS
                or not model.tokenizer.is_fast
                or model.tokenizer.num_special_tokens_to_add(pair=False)
                != SPECIAL_TOKENS
            ):
                raise EmbeddingUnavailable(
                    "The embedding model metadata is incompatible."
                )
            self._model = model
        return self._model

    def _load_model(self) -> "SentenceTransformer":
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(
            MODEL_ID,
            revision=MODEL_REVISION,
            device="cpu",
            cache_folder=str(self._cache_dir),
            local_files_only=self._local_files_only,
            trust_remote_code=False,
            token=False,
            model_kwargs={"use_safetensors": True},
        )

    def offsets(self, text: str) -> list[tuple[int, int]]:
        """Return character spans in the original string without truncation."""
        with self._model_lock:
            return self._get_model().tokenizer(
                text,
                add_special_tokens=False,
                truncation=False,
                return_offsets_mapping=True,
                verbose=False,
            )["offset_mapping"]

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        """Return unit-length vectors in input order or reject the entire batch."""
        if isinstance(texts, str):
            raise EmbeddingInputError("Expected a batch of embedding inputs.")
        if not texts:
            return []

        # The fast tokenizer changes padding and truncation settings during calls.
        with self._model_lock:
            return self._encode(texts)

    def _encode(self, texts: Sequence[str]) -> list[list[float]]:
        # Sentence Transformers strips strings before tokenizing. Count the same
        # input, including special tokens, before its truncating encode path.
        inputs = [text.strip() for text in texts]
        model = self._get_model()
        tokens = model.tokenizer(
            inputs,
            add_special_tokens=True,
            truncation=False,
            verbose=False,
        )["input_ids"]
        for index, sequence in enumerate(tokens):
            if len(sequence) <= SPECIAL_TOKENS:
                raise EmbeddingInputError(f"Embedding input {index + 1} has no tokens.")
            if len(sequence) > MAX_TOKENS:
                raise EmbeddingInputError(
                    f"Embedding input {index + 1} exceeds the {MAX_TOKENS}-token limit."
                )

        try:
            vectors = model.encode(
                inputs,
                prompt="",
                batch_size=self._batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        except RuntimeError:
            raise EmbeddingUnavailable(
                "The embedding model could not encode the batch."
            ) from None
        if vectors.shape != (len(inputs), DIMENSIONS):
            raise EmbeddingUnavailable(
                "The embedding model returned an incompatible shape."
            )
        return vectors.tolist()
