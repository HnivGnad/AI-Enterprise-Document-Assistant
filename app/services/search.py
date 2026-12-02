from collections.abc import Callable, Sequence
from itertools import islice
from uuid import UUID

from app.ai.embeddings.minilm import EmbeddingUnavailable
from app.ai.retrieval.bm25 import bm25
from app.ai.retrieval.dense import dense_scores
from app.ai.retrieval.rerank import Reranker, RerankerUnavailable, local_reranker
from app.ai.retrieval.rrf import reciprocal_rank_fusion
from app.models.db import Document, DocumentChunk
from app.repositories.documents import DocumentRepository
from app.repositories.vectors import QdrantVectorStore, VectorUnavailable
from app.schemas.search import (
    SearchFallback,
    SearchHit,
    SearchMethod,
    SearchRequest,
    SearchResponse,
    SourceLocator,
)
from app.services.document_indexing import EmbeddingProvider

RankedChunk = tuple[float, Document, DocumentChunk]
BRANCH_CANDIDATES = 20


class SourceDocumentMissing(LookupError):
    pass


class SearchService:
    def __init__(
        self,
        repository: DocumentRepository,
        embedder: Callable[[], EmbeddingProvider],
        vector_store: Callable[[], QdrantVectorStore],
        reranker: Callable[[], Reranker] = local_reranker,
    ) -> None:
        self._repository = repository
        self._embedder = embedder
        self._vector_store = vector_store
        self._reranker = reranker

    def search(self, request: SearchRequest) -> list[SearchHit]:
        return self.search_result(request).hits

    def search_result(self, request: SearchRequest) -> SearchResponse:
        method = request.method
        fallback: SearchFallback | None = None
        if method == "bm25":
            ranked = self._lexical(request)
        elif method == "semantic":
            ranked = self._semantic(request)
        else:
            ranked, fallback = self._hybrid(request)
            if fallback == "dense_unavailable":
                method = "bm25"

        ranked.sort(key=lambda candidate: (-candidate[0], candidate[2].id))
        hits = [
            _search_hit(document, chunk, method, rank, score)
            for rank, (score, document, chunk) in enumerate(
                ranked[: request.top_k], start=1
            )
        ]
        if fallback is not None:
            return SearchResponse(hits=hits, fallback=fallback)
        return SearchResponse(hits=hits)

    def _lexical(self, request: SearchRequest) -> list[RankedChunk]:
        rows = self._ready_chunks(request)
        scores = bm25(request.query, [chunk.content for _, chunk in rows])
        return [(score, *rows[index]) for index, score in scores.items()]

    def _hybrid(
        self, request: SearchRequest
    ) -> tuple[list[RankedChunk], SearchFallback | None]:
        lexical = self._lexical(request)
        try:
            semantic = self._semantic(request)
        except (EmbeddingUnavailable, VectorUnavailable):
            if not lexical:
                raise
            return lexical, "dense_unavailable"

        window = max(BRANCH_CANDIDATES, request.top_k)
        rankings = []
        for branch in (lexical, semantic):
            branch.sort(key=lambda row: (-row[0], row[2].id))
            rankings.append([chunk.id for _, _, chunk in branch[:window]])
        scores = reciprocal_rank_fusion(rankings)
        ranked = [
            (scores[chunk.id], doc, chunk)
            for doc, chunk in self._ready_chunks(request, list(scores))
        ]
        if not request.rerank or not ranked:
            return ranked, None
        ranked.sort(key=lambda row: (-row[0], row[2].id))
        candidates = ranked[:window]
        try:
            reranked = self._reranker().score(
                request.query, [chunk.content for _, _, chunk in candidates]
            )
        except RerankerUnavailable:
            return ranked, "reranker_unavailable"
        return [
            (score, document, chunk)
            for score, (_, document, chunk) in zip(reranked, candidates, strict=True)
        ], None

    def document_evidence(self, document_id: UUID) -> list[SearchHit]:
        if self._repository.get(document_id) is None:
            raise SourceDocumentMissing("Document not found")
        rows = self._repository.ready_chunks(
            document_ids=[document_id],
            embedding_version=self._embedder().model_revision,
        )
        return [
            _search_hit(document, chunk, "semantic", rank, 0.0)
            for rank, (document, chunk) in enumerate(rows[:8], start=1)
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
