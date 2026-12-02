from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.summarize import router


def test_real_ollama_answers_two_documents_through_public_chat(
    rag_client, pilot_corpus, ollama_url
):
    documents, _ = pilot_corpus
    travel = documents["travel"]
    invoice = documents["invoice"]
    response = rag_client.post(
        "/api/v1/chat",
        json={
            "question": "When must travel expense reports be submitted? Who approves invoices over $5,000?",
            "filters": {"document_ids": [travel["uuid"], invoice["uuid"]]},
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert not result["abstained"], result
    assert (
        "14 calendar days" in result["answer"]
        and "Finance Director" in result["answer"]
    )
    assert [cite["document_id"] for cite in result["citations"]] == [
        travel["uuid"],
        invoice["uuid"],
    ]
    assert [cite["locator"] for cite in result["citations"]] == [
        travel["locator"],
        invoice["locator"],
    ]


def test_real_ollama_summary_route_uses_only_the_requested_document(
    rag_client, pilot_corpus, ollama_url
):
    documents, _ = pilot_corpus
    source = documents["invoice"]
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/summarize", json={"document_id": source["uuid"]}
        )
        assert response.status_code == 200, response.text
        result = response.json()
        assert not result["abstained"], result
        (citation,) = result["citations"]
        assert citation["document_id"] == source["uuid"]
        assert citation["locator"] == source["locator"]
        assert citation["excerpt"] == result["summary"] == source["text"]
        assert (
            client.post(
                "/api/v1/summarize", json={"document_id": str(uuid4())}
            ).status_code
            == 404
        )
