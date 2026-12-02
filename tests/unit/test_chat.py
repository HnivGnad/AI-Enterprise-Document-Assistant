import json
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.ai.rag.evidence import (
    PROMPT_BUDGET_BYTES,
    SYSTEM_PROMPT,
    assemble_evidence,
    extract_spans,
)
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


@pytest.fixture
def chat():
    hit = travel_hit()
    search = Mock()
    search.search.return_value = [hit]
    search.confirm_source.return_value = hit
    provider = Mock()
    provider.generate.return_value = "S1"
    embedder = Mock()
    embedder.encode.return_value = [[1, 0], [1, 0], [0, 1]]
    return (
        ChatService(search, provider, lambda: embedder),
        search,
        provider,
        hit,
        embedder,
    )


def test_chat_uses_retrieved_evidence_and_server_side_citation(chat):
    service, search, provider, hit, _ = chat
    answer = service.answer(ChatRequest(question="When are expenses due?"))

    assert not answer.abstained
    assert answer.answer == "Travel expenses are due within 14 days."
    (citation,) = answer.citations
    assert citation.excerpt == answer.answer
    assert citation.document_id == hit.document_id and citation.chunk_id == hit.chunk_id
    assert citation.locator == hit.locator
    assert search.search.call_args.args[0].method == "semantic"
    search.confirm_source.assert_called_once_with(
        search.search.call_args.args[0], hit, answer.answer
    )
    prompt = json.loads(provider.generate.call_args.args[0])
    assert prompt["evidence"] == [{"id": "S1", "text": answer.answer}]
    assert provider.generate.call_args.kwargs == {"system_prompt": SYSTEM_PROMPT}


def test_prompt_budget_skips_oversized_span_and_keeps_later_evidence():
    prompt, spans = assemble_evidence(
        "Which policy applies?",
        extract_spans(
            [
                travel_hit("é" * PROMPT_BUDGET_BYTES),
                travel_hit("Use the travel policy."),
            ]
        ),
    )
    assert len(prompt.encode("utf-8")) <= PROMPT_BUDGET_BYTES
    assert list(spans) == ["S1"]
    assert spans["S1"].text == "Use the travel policy."


@pytest.mark.parametrize(
    "selection", ["NONE", "S99", "S1\nThe limit is $50,000.", "S1, S99"]
)
def test_unknown_or_unstructured_citations_abstain(chat, selection):
    service, search, provider, _, _ = chat
    provider.generate.return_value = selection

    answer = service.answer(ChatRequest(question="When are expenses due?"))

    assert answer.abstained and answer.citations == []
    assert selection not in answer.answer
    search.confirm_source.assert_not_called()


def test_inadequate_passage_skips_generation(chat):
    service, _, provider, _, embedder = chat
    embedder.encode.return_value = [[1, 0], [0, 1], [0, 1]]

    answer = service.answer(ChatRequest(question="What is the daily spending limit?"))

    assert answer.abstained and answer.citations == []
    provider.generate.assert_not_called()
