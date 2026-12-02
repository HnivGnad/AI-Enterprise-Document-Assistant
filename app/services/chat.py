from time import perf_counter

from app.ai.rag.evidence import SYSTEM_PROMPT, assemble_evidence
from app.ai.rag.generation import GenerationProvider
from app.schemas.chat import ChatRequest, ChatResponse, Citation
from app.schemas.search import SearchRequest
from app.services.search import SearchService

MIN_EVIDENCE_SCORE = 0.42
ABSTENTION = "I could not find enough evidence in the available documents to answer."


class ChatService:
    def __init__(self, search: SearchService, generator: GenerationProvider) -> None:
        self._search = search
        self._generator = generator

    def answer(self, request: ChatRequest) -> ChatResponse:
        start = perf_counter()
        hits = self._search.search(
            SearchRequest(
                query=request.question,
                filters=request.filters,
                method="semantic",
                top_k=5,
            )
        )
        prompt, evidence = assemble_evidence(
            request.question, [hit for hit in hits if hit.score >= MIN_EVIDENCE_SCORE]
        )
        selected = None
        if evidence:
            source_id = self._generator.generate(prompt, system_prompt=SYSTEM_PROMPT)
            selected = evidence.get(source_id.strip())

        latency = int((perf_counter() - start) * 1000)
        if selected is None:
            return ChatResponse(
                answer=ABSTENTION, citations=[], abstained=True, latency_ms=latency
            )

        hit = selected.hit
        return ChatResponse(
            answer=selected.text,
            citations=[
                Citation(
                    document_id=hit.document_id,
                    chunk_id=hit.chunk_id,
                    filename=hit.filename,
                    locator=hit.locator,
                    excerpt=selected.text,
                )
            ],
            abstained=False,
            latency_ms=latency,
        )
