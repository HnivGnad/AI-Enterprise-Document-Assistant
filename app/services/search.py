from collections.abc import Callable, Sequence
from itertools import islice
from uuid import UUID

from app.ai.retrieval.bm25 import bm25
from app.ai.retrieval.dense import dense_scores
from app.models.db import Document, DocumentChunk
from app.repositories.documents import DocumentRepository
from app.repositories.vectors import QdrantVectorStore, VectorUnavailable
from app.schemas.search import SearchHit, SearchMethod, SearchRequest, SourceLocator
from app.services.document_indexing import EmbeddingProvider


class SearchService:
    def __init__(
        self,
        repository: DocumentRepository,
        embedder: Callable[[], EmbeddingProvider],
        vector_store: Callable[[], QdrantVectorStore],
    ) -> None:
        self._repository = repository
        self._embedder = embedder
        self._vector_store = vector_store

    def search(self, request: SearchRequest) -> list[SearchHit]:
        if request.method == "bm25":
            rows = self._ready_chunks(request)
            scores = bm25(request.query, [chunk.content for _, chunk in rows])
            ranked = [(score, *rows[index]) for index, score in scores.items()]
        else:
            ranked = self._semantic(request)

        ranked.sort(key=lambda candidate: (-candidate[0], candidate[2].id))
        return [
            _search_hit(document, chunk, request.method, rank, score)
            for rank, (score, document, chunk) in enumerate(
                ranked[: request.top_k], start=1
            )
        ]

    def confirm_source(
        self, request: SearchRequest, hit: SearchHit, excerpt: str
    ) -> SearchHit | None:
        revision = self._embedder().model_revision
        for document, chunk in self._ready_chunks(
            request, [hit.chunk_id], revision=revision
        ):
            if document.id == hit.document_id and excerpt in chunk.content:
                return _search_hit(document, chunk, hit.method, hit.rank, hit.score)
        return None

    def _ready_chunks(
        self,
        request: SearchRequest,
        chunk_ids: Sequence[UUID] | None = None,
        *,
        revision: str | None = None,
    ) -> list[tuple[Document, DocumentChunk]]:
        return self._repository.ready_chunks(
            chunk_ids,
            document_ids=request.filters.document_ids,
            category=request.filters.category,
            embedding_version=revision,
        )

    def _semantic(
        self, request: SearchRequest
    ) -> list[tuple[float, Document, DocumentChunk]]:
        embedder = self._embedder()
        store = self._vector_store()
        if (
            store.revision != embedder.model_revision
            or store.dimensions != embedder.dimensions
        ):
            raise VectorUnavailable("Search and index embeddings are incompatible")

        revision = embedder.model_revision
        eligible = {
            str(chunk.id): str(document.id)
            for document, chunk in self._ready_chunks(request, revision=revision)
        }
        (vector,) = embedder.encode([request.query])
        scores = dense_scores(store, vector, eligible)
        candidates = iter(scores)
        ranked = []
        # Recheck status, filters and metadata after the Qdrant request.
        while chunk_ids := list(islice(candidates, 1000)):
            ranked.extend(
                (scores[chunk.id], document, chunk)
                for document, chunk in self._ready_chunks(
                    request, chunk_ids, revision=revision
                )
            )
        return ranked


def _search_hit(
    document: Document,
    chunk: DocumentChunk,
    method: SearchMethod,
    rank: int,
    score: float,
) -> SearchHit:
    return SearchHit(
        document_id=document.id,
        chunk_id=chunk.id,
        filename=document.filename,
        excerpt=chunk.content,
        locator=SourceLocator(page_number=chunk.page_number, reference=chunk.locator)
        if chunk.page_number is not None or chunk.locator is not None
        else None,
        rank=rank,
        score=score,
        method=method,
    )
