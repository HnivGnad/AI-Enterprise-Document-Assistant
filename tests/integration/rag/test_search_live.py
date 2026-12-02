from uuid import UUID, uuid4

from qdrant_client import models
from sqlalchemy.orm import Session

from app.ai.retrieval.rerank import CrossEncoderReranker, RerankerUnavailable
from app.api.v1.documents import embedding_provider, vector_store
from app.models.db import Document, DocumentStatus
from app.repositories.documents import DocumentRepository
from app.repositories.vectors import COLLECTION, VectorUnavailable


def test_retrieval_pilot_over_real_index(rag_client, pilot_corpus):
    documents, cases = pilot_corpus
    scope = {"document_ids": [doc["uuid"] for doc in documents.values()]}
    for case in cases:
        response = rag_client.post(
            "/api/v1/search",
            json={
                "method": case["method"],
                "query": case["query"],
                "top_k": 1,
                "filters": scope,
            },
        )
        assert response.status_code == 200, response.text
        hits = response.json()["hits"]
        if case["document"] is None:
            assert hits == []
        else:
            (hit,) = hits
            expected = documents[case["document"]]
            assert hit["document_id"] == expected["uuid"]
            assert hit["filename"] == expected["filename"] and hit["rank"] == 1
            assert hit["locator"] == expected["locator"]
            assert hit["method"] == case["method"] and hit["score"] > 0


def test_stale_and_incorrect_points_cannot_displace_one_valid_hit(
    rag_client, pilot_corpus, postgres
):
    documents, _ = pilot_corpus
    query = "What is the deadline for submitting travel expenses?"
    store = vector_store()
    (vector,) = embedding_provider().encode([query])
    travel, invoice, laptops = (
        documents[key]["uuid"] for key in ("travel", "invoice", "laptops")
    )

    with Session(postgres) as session, session.begin():
        rows = DocumentRepository(session).ready_chunks(
            document_ids=[UUID(invoice), UUID(laptops)]
        )
        chunks = {str(doc.id): str(chunk.id) for doc, chunk in rows}
        session.get(Document, UUID(laptops)).status = DocumentStatus.DELETING

    def point(point_id, document, *, revision=store.revision, chunk_id=None):
        return models.PointStruct(
            id=point_id,
            vector=vector,
            payload={
                "document_id": document,
                "chunk_id": point_id if chunk_id is None else chunk_id,
                "embedding_version": revision,
                "category": 1,
                "page_number": 999,
            },
        )

    store.client.upsert(
        COLLECTION,
        [
            *[point(str(uuid4()), travel) for _ in range(60)],
            point(chunks[invoice], invoice, chunk_id=str(uuid4())),
            point(chunks[laptops], laptops),
        ],
        wait=True,
    )
    filters = {"document_ids": [travel, invoice, laptops], "category": 1}
    search = {"method": "semantic", "query": query, "top_k": 1, "filters": filters}
    response = rag_client.post("/api/v1/search", json=search)
    assert response.status_code == 200, response.text
    (hit,) = response.json()["hits"]
    assert hit["document_id"] == travel
    assert hit["locator"] == {"page_number": 1, "reference": None}
    assert hit["score"] < 1.0

    store.client.upsert(
        COLLECTION,
        [point(chunks[invoice], invoice, revision="other-version")],
        wait=True,
    )
    assert rag_client.post("/api/v1/search", json=search).json()["hits"] == [hit]
    response = rag_client.post(
        "/api/v1/search",
        json={**search, "filters": {"document_ids": [laptops]}},
    )
    assert response.status_code == 200 and response.json()["hits"] == []


def test_empty_and_unavailable_semantic_are_distinct(
    rag_client, pilot_corpus, monkeypatch
):
    search = {
        "method": "semantic",
        "query": "travel receipts",
        "filters": {"document_ids": [str(uuid4())]},
    }
    response = rag_client.post("/api/v1/search", json=search)
    assert response.status_code == 200 and response.json() == {"hits": []}

    with monkeypatch.context() as scope:
        scope.setenv("QDRANT_URL", "http://127.0.0.1:6413")
        vector_store.cache_clear()
        try:
            response = rag_client.post("/api/v1/search", json=search)
            assert response.status_code == 503
            assert response.json() == {"detail": "Search service unavailable"}
            response = rag_client.post(
                "/api/v1/search", json={**search, "method": "bm25"}
            )
            assert response.status_code == 200 and response.json() == {"hits": []}
        finally:
            vector_store().client.close()
            vector_store.cache_clear()


def test_search_rejects_invalid_query_and_bounds(rag_client):
    for body in (
        {"query": "  "},
        {"query": "receipts", "top_k": 51},
        {"query": "x " * 260, "method": "semantic"},
        {"query": "receipts", "method": "other"},
    ):
        assert rag_client.post("/api/v1/search", json=body).status_code == 422
    requests = rag_client.get("/openapi.json").json()["paths"]
    assert "503" in requests["/api/v1/search"]["post"]["responses"]


def test_hybrid_and_reranker_fallback_use_current_sql_hits(
    rag_client, pilot_corpus, monkeypatch
):
    documents, _ = pilot_corpus
    travel = documents["travel"]["uuid"]
    body = {
        "method": "hybrid",
        "query": "itemized travel receipts",
        "top_k": 1,
        "filters": {"document_ids": [travel]},
    }
    response = rag_client.post("/api/v1/search", json=body)
    assert response.status_code == 200, response.text
    (hit,) = response.json()["hits"]
    assert hit["document_id"] == travel and hit["method"] == "hybrid"

    def unavailable(*args):
        raise RerankerUnavailable("fixture")

    monkeypatch.setattr(CrossEncoderReranker, "score", unavailable)
    response = rag_client.post("/api/v1/search", json={**body, "rerank": True})
    assert response.json() == {"hits": [hit], "fallback": "reranker_unavailable"}

    from app.services.search import SearchService

    def dense_unavailable(*args):
        raise VectorUnavailable("fixture")

    monkeypatch.setattr(SearchService, "_semantic", dense_unavailable)
    response = rag_client.post("/api/v1/search", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["fallback"] == "dense_unavailable"
    assert response.json()["hits"][0]["method"] == "bm25"
    assert (
        rag_client.post(
            "/api/v1/search", json={**body, "query": "photosynthesis"}
        ).status_code
        == 503
    )
