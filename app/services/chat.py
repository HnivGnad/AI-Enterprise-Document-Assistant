import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import fsum
from time import perf_counter

from app.ai.rag.evidence import (
    MAX_EVIDENCE_SPANS,
    PROMPT_BUDGET_BYTES,
    SYSTEM_PROMPT,
    EvidenceSpan,
    assemble_evidence,
    extract_spans,
)
from app.ai.rag.generation import GenerationProvider
from app.schemas.chat import ChatRequest, ChatResponse, Citation
from app.schemas.search import SearchFilters, SearchRequest
from app.services.document_indexing import EmbeddingProvider
from app.services.search import SearchService

MIN_CHUNK_SCORE = 0.42
MIN_SPAN_SCORE = 0.60
ABSTENTION = "I could not find enough evidence in the available documents to answer."


@dataclass(frozen=True)
class ContextPolicy:
    top_k: int
    max_spans: int
    prompt_bytes: int


BASELINE_CONTEXT = ContextPolicy(5, MAX_EVIDENCE_SPANS, PROMPT_BUDGET_BYTES)
COMPACT_CONTEXT = ContextPolicy(3, 4, 1000)


def _question_parts(question: str) -> list[str]:
    # Explicit sequences of two or three complete questions use separate retrieval.
    parts = re.split(r"(?<=\?)\s+", question)
    if 2 <= len(parts) <= 3 and all(part.endswith("?") for part in parts):
        return parts
    return [question]


class ChatService:
    def __init__(
        self,
        search: SearchService,
        generator: GenerationProvider,
        embedder: Callable[[], EmbeddingProvider],
        context: ContextPolicy = BASELINE_CONTEXT,
    ) -> None:
        self._search = search
        self._generator = generator
        self._embedder = embedder
        self._context = context

    def answer(self, request: ChatRequest) -> ChatResponse:
        start = perf_counter()
        citations = {}
        for question in _question_parts(request.question):
            citation = self._answer_part(question, request.filters)
            if citation is None:
                return ChatResponse(
                    answer=ABSTENTION,
                    citations=[],
                    abstained=True,
                    latency_ms=int((perf_counter() - start) * 1000),
                )
            citations[(citation.chunk_id, citation.excerpt)] = citation

        return ChatResponse(
            answer=" ".join(citation.excerpt for citation in citations.values()),
            citations=list(citations.values()),
            abstained=False,
            latency_ms=int((perf_counter() - start) * 1000),
        )

    def _answer_part(self, question: str, filters: SearchFilters) -> Citation | None:
        search_request = SearchRequest(
            query=question,
            filters=filters,
            method="semantic",
            top_k=self._context.top_k,
        )
        hits = self._search.search(search_request)
        spans = extract_spans([hit for hit in hits if hit.score >= MIN_CHUNK_SCORE])
        prompt, evidence = assemble_evidence(
            question,
            self._relevant_spans(question, spans),
            max_spans=self._context.max_spans,
            prompt_bytes=self._context.prompt_bytes,
        )
        if not evidence:
            return None

        source_id = self._generator.generate(
            prompt, system_prompt=SYSTEM_PROMPT
        ).strip()
        if selected := evidence.get(source_id):
            source = self._search.confirm_source(
                search_request, selected.hit, selected.text
            )
            if source is not None:
                return Citation(
                    document_id=source.document_id,
                    chunk_id=source.chunk_id,
                    filename=source.filename,
                    locator=source.locator,
                    excerpt=selected.text,
                )
        return None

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
