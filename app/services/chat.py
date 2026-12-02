from collections.abc import Callable, Sequence
from math import fsum
from time import perf_counter

from app.ai.rag.evidence import (
    SYSTEM_PROMPT,
    EvidenceSpan,
    assemble_evidence,
    extract_spans,
)
from app.ai.rag.generation import GenerationProvider
from app.schemas.chat import ChatRequest, ChatResponse, Citation
from app.schemas.search import SearchRequest
from app.services.document_indexing import EmbeddingProvider
from app.services.search import SearchService

MIN_CHUNK_SCORE = 0.42
MIN_SPAN_SCORE = 0.60
ABSTENTION = "I could not find enough evidence in the available documents to answer."


class ChatService:
    def __init__(
        self,
        search: SearchService,
        generator: GenerationProvider,
        embedder: Callable[[], EmbeddingProvider],
    ) -> None:
        self._search = search
        self._generator = generator
        self._embedder = embedder

    def answer(self, request: ChatRequest) -> ChatResponse:
        start = perf_counter()
        search_request = SearchRequest(
            query=request.question,
            filters=request.filters,
            method="semantic",
            top_k=5,
        )
        hits = self._search.search(search_request)
        spans = extract_spans([hit for hit in hits if hit.score >= MIN_CHUNK_SCORE])
        prompt, evidence = assemble_evidence(
            request.question, self._relevant_spans(request.question, spans)
        )

        if evidence:
            source_id = self._generator.generate(prompt, system_prompt=SYSTEM_PROMPT)
            if selected := evidence.get(source_id.strip()):
                source = self._search.confirm_source(
                    search_request, selected.hit, selected.text
                )
                if source is not None:
                    return ChatResponse(
                        answer=selected.text,
                        citations=[
                            Citation(
                                document_id=source.document_id,
                                chunk_id=source.chunk_id,
                                filename=source.filename,
                                locator=source.locator,
                                excerpt=selected.text,
                            )
                        ],
                        abstained=False,
                        latency_ms=int((perf_counter() - start) * 1000),
                    )

        return ChatResponse(
            answer=ABSTENTION,
            citations=[],
            abstained=True,
            latency_ms=int((perf_counter() - start) * 1000),
        )

    def _relevant_spans(
        self, question: str, spans: Sequence[EvidenceSpan]
    ) -> list[EvidenceSpan]:
        if not spans:
            return []

        question_vector, *span_vectors = self._embedder().encode(
            [question, *(span.text for span in spans)]
        )
        ranked = []
        for span, span_vector in zip(spans, span_vectors, strict=True):
            score = fsum(
                left * right
                for left, right in zip(question_vector, span_vector, strict=True)
            )
            if score >= MIN_SPAN_SCORE:
                ranked.append((score, span))
        ranked.sort(key=lambda candidate: candidate[0], reverse=True)
        return [span for _, span in ranked]
