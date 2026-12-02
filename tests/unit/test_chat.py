import json
from unittest.mock import Mock
from uuid import uuid4

from app.ai.rag.evidence import PROMPT_BUDGET_BYTES, SYSTEM_PROMPT, assemble_evidence
from app.schemas.chat import ChatRequest
from app.schemas.search import SearchHit, SourceLocator
from app.services.chat import ChatService


def travel_hit(
    excerpt="Travel expenses are due within 14 days. Attach itemized receipts.",
):
    return SearchHit(
        document_id=uuid4(),
        chunk_id=uuid4(),
        filename="travel.pdf",
        locator=SourceLocator(page_number=1),
        score=0.8,
        rank=1,
        method="semantic",
        excerpt=excerpt,
    )


def test_chat_uses_retrieved_evidence_and_server_side_citation():
    hit = travel_hit()
    search = Mock()
    search.search.return_value = [hit]
    provider = Mock()
    provider.generate.return_value = "S1"

    answer = ChatService(search, provider).answer(
        ChatRequest(question="When are expenses due?")
    )

    assert not answer.abstained
    assert answer.answer == "Travel expenses are due within 14 days."
    (citation,) = answer.citations
    assert citation.excerpt == answer.answer
    assert citation.document_id == hit.document_id and citation.chunk_id == hit.chunk_id
    assert citation.locator == hit.locator
    assert search.search.call_args.args[0].method == "semantic"
    prompt = json.loads(provider.generate.call_args.args[0])
    assert prompt["evidence"][0] == {"id": "S1", "text": answer.answer}
    assert provider.generate.call_args.kwargs == {"system_prompt": SYSTEM_PROMPT}


def test_prompt_budget_skips_oversized_span_and_keeps_later_evidence():
    prompt, spans = assemble_evidence(
        "Which policy applies?",
        [travel_hit("é" * PROMPT_BUDGET_BYTES), travel_hit("Use the travel policy.")],
    )
    assert len(prompt.encode("utf-8")) <= PROMPT_BUDGET_BYTES
    assert list(spans) == ["S1"]
    assert spans["S1"].text == "Use the travel policy."
