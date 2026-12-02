import math
import os
from hashlib import sha256
from uuid import UUID, uuid4, uuid5

import pytest
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException
from sqlalchemy.orm import Session

from app.ai.embeddings.minilm import DIMENSIONS, MODEL_REVISION, MiniLMEmbedder
from app.api.v1.documents import embedding_provider, vector_store
from app.core.document_upload import DOCUMENTS_PATH
from app.main import app
from app.models.db import Document, DocumentChunk, DocumentStatus
from app.repositories.documents import DocumentRepository
from app.repositories.vectors import (
    BATCH_SIZE,
    COLLECTION,
    QdrantVectorStore,
    VectorUnavailable,
    document_filter,
)


@pytest.fixture
def qdrant(upload_environment, monkeypatch, fake_embedder):
    url = os.environ.get("BACKEND_TEST_QDRANT_URL")
    if not url:
        pytest.skip(
            "Set BACKEND_TEST_QDRANT_URL to the dedicated Qdrant integration server"
        )
    client = QdrantClient(url=url, timeout=5, check_compatibility=False)
    store = QdrantVectorStore(client, MODEL_REVISION, DIMENSIONS)
    fake_embedder.model_revision = MODEL_REVISION
    monkeypatch.setitem(app.dependency_overrides, vector_store, lambda: store)
    try:
        yield store
    finally:
        try:
            for path in upload_environment.iterdir():
                if path.is_file():
                    store.delete_document(UUID(hex=path.name))
        finally:
            client.close()


def upload(request_api, paragraphs):
    text = "\n\n".join(paragraphs)
    return request_api(
        "POST",
        DOCUMENTS_PATH,
        files={"file": ("policy.txt", text.encode(), "text/plain")},
    )


def count(store, document_id):
    return store.client.count(
        COLLECTION, count_filter=document_filter(document_id), exact=True
    ).count


def test_qdrant_stale_point_removal_and_retryable_delete(
    qdrant, postgres, request_api, monkeypatch
):
    result = upload(request_api, [f"Travel policy {uuid4().hex}"])
    assert result.status_code == 201
    assert result.json()["status"] == "READY"
    document_id = UUID(result.json()["id"])
    resource = f"{DOCUMENTS_PATH}/{document_id}"

    with Session(postgres) as session:
        ((_, chunk),) = DocumentRepository(session).ready_chunks(
            document_ids=[document_id]
        )
        chunk_id = chunk.id
        assert chunk.embedding_version == MODEL_REVISION

    stale_id = uuid4()
    qdrant.client.upsert(
        COLLECTION,
        [
            models.PointStruct(
                id=str(stale_id),
                vector=[1.0] + [0.0] * (DIMENSIONS - 1),
                payload={"document_id": str(document_id), "chunk_id": str(stale_id)},
            )
        ],
        wait=True,
    )
    assert count(qdrant, document_id) == 2
    with Session(postgres) as session:
        hits = DocumentRepository(session).ready_chunks(
            [stale_id, chunk_id], embedding_version=MODEL_REVISION
        )
        assert [hit.id for _, hit in hits] == [chunk_id]

    incompatible = QdrantVectorStore(qdrant.client, "other-revision", DIMENSIONS)
    with pytest.raises(VectorUnavailable, match="incompatible"):
        incompatible.replace(document_id, [])
    assert count(qdrant, document_id) == 2
    assert request_api("POST", f"{resource}/reindex").json()["status"] == "READY"
    assert count(qdrant, document_id) == 1
    (point,) = qdrant.client.retrieve(COLLECTION, [str(chunk_id)])
    assert point.payload.get("locator") == "paragraph:1"
    assert point.payload.get("embedding_version") == MODEL_REVISION

    def unavailable(document_id):
        raise VectorUnavailable("simulated outage")

    with monkeypatch.context() as patches:
        patches.setattr(qdrant, "delete_document", unavailable)
        assert request_api("DELETE", resource).status_code == 503
    assert request_api("GET", resource).json()["status"] == "DELETING"
    with Session(postgres) as session:
        assert not DocumentRepository(session).ready_chunks([chunk_id])
    assert count(qdrant, document_id) == 1
    assert request_api("POST", f"{resource}/reindex").status_code == 409
    assert request_api("DELETE", resource).status_code == 204
    assert count(qdrant, document_id) == 0


@pytest.mark.parametrize("cleanup_fails", [False, True])
def test_qdrant_partial_upsert_failure_recovers(
    cleanup_fails, qdrant, postgres, request_api, monkeypatch
):
    result = upload(
        request_api, [uuid4().hex, *[f"Section {index}" for index in range(BATCH_SIZE)]]
    )
    assert result.status_code == 201
    document_id = UUID(result.json()["id"])
    resource = f"{DOCUMENTS_PATH}/{document_id}"
    assert count(qdrant, document_id) == BATCH_SIZE + 1

    real_upsert = qdrant.client.upsert
    attempts = 0

    def flaky_upsert(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        # SQL hides old or partially replaced vectors before the write starts.
        with Session(postgres) as session:
            assert not DocumentRepository(session).ready_chunks(
                document_ids=[document_id]
            )
        if attempts == 2:
            raise ResponseHandlingException(
                OSError("simulated interrupted vector write")
            )
        return real_upsert(*args, **kwargs)

    def cleanup_unavailable(document_id):
        raise VectorUnavailable("simulated cleanup failure")

    with monkeypatch.context() as patches:
        patches.setattr(qdrant.client, "upsert", flaky_upsert)
        if cleanup_fails:
            patches.setattr(qdrant, "delete_document", cleanup_unavailable)
        response = request_api("POST", f"{resource}/reindex")

    assert response.status_code == 503
    assert response.json() == {"detail": "Document indexing unavailable"}
    metadata = request_api("GET", resource).json()
    assert metadata["status"] == "FAILED"
    assert metadata["error_message"].startswith(
        "Index cleanup pending" if cleanup_fails else "Document index unavailable"
    )
    assert count(qdrant, document_id) == (BATCH_SIZE if cleanup_fails else 0)
    with Session(postgres) as session:
        assert not DocumentRepository(session).ready_chunks(document_ids=[document_id])

    assert request_api("POST", f"{resource}/reindex").json()["status"] == "READY"
    assert count(qdrant, document_id) == BATCH_SIZE + 1
    assert request_api("DELETE", resource).status_code == 204
    assert count(qdrant, document_id) == 0


def test_real_minilm_upload_vector_lifecycle(
    qdrant, postgres, request_api, monkeypatch
):
    if os.environ.get("BACKEND_TEST_REAL_EMBEDDINGS") != "1":
        pytest.skip(
            "Set BACKEND_TEST_REAL_EMBEDDINGS=1 with the pinned MiniLM model cached"
        )
    embedder = MiniLMEmbedder(local_files_only=True)
    monkeypatch.setitem(app.dependency_overrides, embedding_provider, lambda: embedder)
    result = upload(request_api, [f"{uuid4().hex} " + "employee travel policy " * 70])
    assert result.status_code == 201
    assert result.json()["status"] == "READY"
    document_id = UUID(result.json()["id"])
    with Session(postgres) as session:
        hits = DocumentRepository(session).ready_chunks(document_ids=[document_id])
        chunks = [chunk for _, chunk in hits]
        assert len(chunks) > 1
        assert all(
            len(embedder.offsets(chunk.content)) + embedder.special_tokens <= 128
            for chunk in chunks
        )
        assert all(chunk.locator == "paragraph:1" for chunk in chunks)
        chunk_ids = [str(chunk.id) for chunk in chunks]
    points = qdrant.client.retrieve(COLLECTION, chunk_ids, with_vectors=True)
    assert len(points) == len(chunk_ids)
    assert all(
        len(point.vector) == DIMENSIONS
        and math.isclose(math.hypot(*point.vector), 1, abs_tol=1e-6)
        for point in points
    )
    resource = f"{DOCUMENTS_PATH}/{document_id}"
    assert request_api("POST", f"{resource}/reindex").json()["status"] == "READY"
    assert count(qdrant, document_id) == len(chunk_ids)
    assert request_api("DELETE", resource).status_code == 204
    assert count(qdrant, document_id) == 0


def test_reindex_replaces_provisional_p005_chunks(
    upload_environment, qdrant, postgres, request_api
):
    document_id = uuid4()
    provisional_id = uuid5(document_id, "chunk:0")
    payload = f"Travel policy {uuid4().hex}".encode()
    (upload_environment / document_id.hex).write_bytes(payload)
    with Session(postgres) as session, session.begin():
        session.add(
            Document(
                id=document_id,
                filename="legacy.txt",
                media_type="text/plain",
                size_bytes=len(payload),
                file_hash=sha256(payload).hexdigest(),
                storage_path=document_id.hex,
                status=DocumentStatus.PROCESSING,
            )
        )
        session.flush()
        session.add(
            DocumentChunk(
                id=provisional_id,
                document_id=document_id,
                chunk_index=0,
                content="provisional",
                locator="paragraph:1",
            )
        )

    with Session(postgres) as session:
        assert not DocumentRepository(session).ready_chunks([provisional_id])
    resource = f"{DOCUMENTS_PATH}/{document_id}"
    assert request_api("POST", f"{resource}/reindex").json()["status"] == "READY"
    with Session(postgres) as session:
        ((_, chunk),) = DocumentRepository(session).ready_chunks([provisional_id])
        assert chunk.content == payload.decode()
        assert chunk.embedding_version == MODEL_REVISION
    assert count(qdrant, document_id) == 1
    assert request_api("DELETE", resource).status_code == 204
