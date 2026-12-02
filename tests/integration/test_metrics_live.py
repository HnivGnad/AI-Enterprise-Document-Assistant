from hashlib import sha256
from uuid import uuid4

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.db import Document, DocumentStatus


def test_public_metrics_reads_only_live_counts_and_fixed_experiment_aggregates(
    postgres, request_api
):
    path = "/api/v1/metrics"
    openapi = request_api("GET", "/openapi.json").json()
    assert set(openapi["paths"][path]) == {"get"}
    baseline = request_api("GET", path).json()

    marker = f"private-document-{uuid4().hex}"
    ids = [uuid4(), uuid4()]
    try:
        with Session(postgres) as session, session.begin():
            for doc_id, status in zip(
                ids, (DocumentStatus.READY, DocumentStatus.FAILED), strict=True
            ):
                session.add(
                    Document(
                        id=doc_id,
                        filename=f"{marker}.txt",
                        media_type="text/plain",
                        file_hash=sha256(doc_id.bytes).hexdigest(),
                        size_bytes=1,
                        storage_path=f"private-storage/{marker}",
                        status=status,
                        error_message=marker
                        if status == DocumentStatus.FAILED
                        else None,
                    )
                )

        response = request_api("GET", path)
        assert response.status_code == 200
        assert marker not in response.text and "private-storage" not in response.text
        assert all(str(doc_id) not in response.text for doc_id in ids)
        assert response.json() == {
            "operational": {
                "documents_total": baseline["operational"]["documents_total"] + 2,
                "documents_ready": baseline["operational"]["documents_ready"] + 1,
            },
            "experiments": baseline["experiments"],
        }
    finally:
        with Session(postgres) as session, session.begin():
            session.execute(delete(Document).where(Document.id.in_(ids)))
