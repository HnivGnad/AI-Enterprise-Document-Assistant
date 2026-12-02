from collections.abc import Iterator, Sequence
from typing import Protocol

from app.ai.embeddings.minilm import EmbeddingUnavailable
from app.ai.preprocessing.chunking import ChunkTokenizer
from app.models.db import Document, DocumentChunk
from app.repositories.vectors import BATCH_SIZE, VectorPoint


class EmbeddingProvider(ChunkTokenizer, Protocol):
    model_revision: str
    dimensions: int

    def encode(self, texts: Sequence[str]) -> list[list[float]]: ...


def vector_points(
    document: Document, chunks: list[DocumentChunk], embedder: EmbeddingProvider
) -> Iterator[VectorPoint]:
    for offset in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[offset : offset + BATCH_SIZE]
        vectors = embedder.encode([chunk.content for chunk in batch])
        if len(vectors) != len(batch) or any(
            len(vector) != embedder.dimensions for vector in vectors
        ):
            raise EmbeddingUnavailable("Invalid embedding batch")
        for chunk, vector in zip(batch, vectors, strict=True):
            yield VectorPoint(
                chunk.id,
                vector,
                {
                    "document_id": str(document.id),
                    "chunk_id": str(chunk.id),
                    "category": document.category,
                    "page_number": chunk.page_number,
                    "locator": chunk.locator,
                    "embedding_version": embedder.model_revision,
                },
            )
