from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4, uuid5

import pymupdf
import pytest
from docx import Document as open_docx
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.ai.preprocessing import chunking, parsing
from app.ai.preprocessing.parsing import DOCX, PDF
from app.core.document_storage import LocalDocumentStorage
from app.models.db import Document, DocumentChunk
from ml.inference.classifier import ArtifactClassifier

DOCUMENTS = "/api/v1/documents"


def test_document_crud_and_deduplication(upload_environment, request_api):
    payload = uuid4().hex.encode()
    response = request_api(
        "POST", DOCUMENTS, files={"file": ("Notes.TXT", payload, "text/plain")}
    )
    assert response.status_code == 201
    document = response.json()
    assert document["filename"] == "Notes.TXT"
    assert document["status"] == "READY"
    assert document["size_bytes"] == len(payload)
    assert document["created_at"].endswith("Z")
    assert "storage_path" not in document and "file_hash" not in document

    document_id = UUID(document["id"])
    resource = f"{DOCUMENTS}/{document_id}"
    stored = upload_environment / document_id.hex
    assert stored.read_bytes() == payload

    duplicate = request_api(
        "POST",
        DOCUMENTS,
        files={"file": ("other.txt", payload, "application/octet-stream")},
    )
    assert duplicate.status_code == 409
    assert list(upload_environment.iterdir()) == [stored]
    assert request_api("GET", resource).json() == document

    page = request_api("GET", DOCUMENTS, params={"status": "READY", "limit": 1}).json()
    assert len(page["items"]) <= 1
    ready_index = request_api(
        "GET", DOCUMENTS, params={"status": "READY", "limit": 100}
    ).json()
    assert document in ready_index["items"]
    assert page["total"] >= 1
    filtered = request_api("GET", DOCUMENTS, params={"category": 1}).json()
    assert document["id"] not in {item["id"] for item in filtered["items"]}

    assert request_api("DELETE", resource).status_code == 204
    assert not stored.exists()
    assert request_api("GET", resource).status_code == 404


@pytest.mark.parametrize(
    "name, content, media, status",
    [
        ("../note.txt", b"hello", "text/plain", 422),
        ("CON.txt", b"hello", "text/plain", 422),
        ("note.exe", b"hello", "application/octet-stream", 415),
        ("note.pdf", b"hello", "text/plain", 415),
        ("note.txt", b"", "text/plain", 422),
        ("note.txt", b"too many bytes", "text/plain", 413),
    ],
)
def test_invalid_uploads(
    upload_environment, request_api, monkeypatch, name, content, media, status
):
    monkeypatch.setenv("DOCUMENT_MAX_UPLOAD_BYTES", "6")
    result = request_api("POST", DOCUMENTS, files={"file": (name, content, media)})
    assert result.status_code == status
    assert isinstance(result.json()["detail"], str)
    assert not list(upload_environment.iterdir())


def test_delete_recovers_from_file_error(upload_environment, request_api, monkeypatch):
    response = request_api(
        "POST",
        DOCUMENTS,
        files={"file": ("notes.txt", uuid4().hex.encode(), "text/plain")},
    )
    assert response.status_code == 201
    resource = f"{DOCUMENTS}/{response.json()['id']}"

    def unavailable(self, document_id):
        raise PermissionError("private filesystem path")

    with monkeypatch.context() as patches:
        patches.setattr(LocalDocumentStorage, "delete", unavailable)
        failed = request_api("DELETE", resource)
        assert failed.status_code == 503
        assert failed.json() == {"detail": "Document service unavailable"}
        assert request_api("GET", resource).json()["status"] == "DELETING"

    assert request_api("DELETE", resource).status_code == 204
    assert not list(upload_environment.iterdir())


def test_upload_rolls_back_database_reservation_on_storage_failure(
    upload_environment, request_api, monkeypatch
):
    filename = f"{uuid4().hex}.txt"
    files = {"file": (filename, uuid4().hex.encode(), "text/plain")}

    def unavailable(self, document_id, source):
        raise PermissionError(Path("private"))

    with monkeypatch.context() as patches:
        patches.setattr(LocalDocumentStorage, "save", unavailable)
        assert request_api("POST", DOCUMENTS, files=files).status_code == 503

    retry = request_api("POST", DOCUMENTS, files=files)
    assert retry.status_code == 201


@pytest.mark.parametrize(
    "name, media, content",
    [
        ("fake.pdf", "application/pdf", b"%PDF-1.7\ncorrupt"),
        (
            "fake.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            b"corrupt",
        ),
        ("blank.txt", "text/plain", b"  \n\t"),
    ],
)
def test_rejects_unparseable_upload(
    upload_environment, request_api, name, media, content
):
    result = request_api("POST", DOCUMENTS, files={"file": (name, content, media)})
    assert result.status_code == 422
    assert not list(upload_environment.iterdir())


def test_chunks_persist_with_stable_ids_and_delete_cascades(
    upload_environment, postgres, request_api
):
    marker = uuid4().hex
    response = request_api(
        "POST",
        DOCUMENTS,
        files={
            "file": (
                "notes.txt",
                f"{marker}\t  first\r\n\r\n Second".encode(),
                "text/plain",
            )
        },
    )
    assert response.status_code == 201
    assert response.json()["status"] == "READY"
    document_id = UUID(response.json()["id"])
    query = (
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index)
    )
    with Session(postgres) as session:
        chunks = list(session.scalars(query))
        assert [(chunk.id, chunk.content, chunk.locator) for chunk in chunks] == [
            (uuid5(document_id, "chunk:0"), f"{marker} first", "paragraph:1"),
            (uuid5(document_id, "chunk:1"), "Second", "paragraph:2"),
        ]
        assert all(
            chunk.vector_id == chunk.id and chunk.embedding_version == "test-revision"
            for chunk in chunks
        )
        original_ids = [chunk.id for chunk in chunks]

    resource = f"{DOCUMENTS}/{document_id}"
    assert request_api("POST", f"{resource}/reindex").json()["status"] == "READY"
    with Session(postgres) as session:
        assert [chunk.id for chunk in session.scalars(query)] == original_ids

    assert request_api("DELETE", f"{DOCUMENTS}/{document_id}").status_code == 204
    with Session(postgres) as session:
        assert not list(session.scalars(query))


def test_preprocessing_failure_is_sanitized_and_atomic(
    upload_environment, postgres, request_api, monkeypatch
):

    payload = f"{uuid4().hex}\n\nSecond".encode()
    with monkeypatch.context() as patches:
        patches.setattr(chunking, "MAX_DOCUMENT_CHUNKS", 1)
        response = request_api(
            "POST", DOCUMENTS, files={"file": ("notes.txt", payload, "text/plain")}
        )
    assert response.status_code == 201
    record = response.json()
    assert record["status"] == "FAILED"
    assert record["error_message"] == "Document text could not be prepared for indexing"
    document_id = UUID(record["id"])
    stored = upload_environment / document_id.hex
    assert stored.read_bytes() == payload
    with Session(postgres) as session:
        assert (
            session.scalar(
                select(DocumentChunk).where(DocumentChunk.document_id == document_id)
            )
            is None
        )

    recovered = request_api("POST", f"{DOCUMENTS}/{document_id}/reindex").json()
    assert recovered["status"] == "READY"
    assert recovered["error_message"] is None


def test_chunk_write_unavailability_leaves_recoverable_processing_document(
    upload_environment, request_api, monkeypatch
):
    def unavailable(self, chunks):
        raise OperationalError(None, None, Exception("database connection unavailable"))

    payload = uuid4().hex.encode()
    with monkeypatch.context() as patches:
        patches.setattr(Session, "add_all", unavailable)
        response = request_api(
            "POST", DOCUMENTS, files={"file": ("notes.txt", payload, "text/plain")}
        )
        assert response.status_code == 503

    (stored,) = upload_environment.iterdir()
    document_id = UUID(hex=stored.name)
    assert stored.read_bytes() == payload
    assert (
        request_api("GET", f"{DOCUMENTS}/{document_id}").json()["status"]
        == "PROCESSING"
    )
    assert (
        request_api("POST", f"{DOCUMENTS}/{document_id}/reindex").json()["status"]
        == "READY"
    )


@pytest.mark.parametrize("media_type", [PDF, DOCX])
def test_upload_preserves_pdf_or_docx_locator(
    upload_environment, postgres, request_api, media_type
):
    marker = uuid4().hex
    if media_type == PDF:
        filename = "policy.pdf"
        with pymupdf.open() as document:
            document.new_page()
            document.new_page().insert_text((72, 72), marker)
            payload = document.tobytes()
        location = (2, None)
    else:
        filename = "policy.docx"
        document = open_docx()
        document.add_paragraph("")
        document.add_paragraph(marker)
        buffer = BytesIO()
        document.save(buffer)
        payload = buffer.getvalue()
        location = (None, "paragraph:2")

    response = request_api(
        "POST", DOCUMENTS, files={"file": (filename, payload, media_type)}
    )
    assert response.status_code == 201
    assert response.json()["status"] == "READY"
    document_id = UUID(response.json()["id"])
    with Session(postgres) as session:
        chunk = session.scalars(
            select(DocumentChunk).where(DocumentChunk.document_id == document_id)
        ).one()
        assert (chunk.page_number, chunk.locator) == location
        assert chunk.content == marker


def test_multipart_body_overhead_is_allowed_at_exact_file_limit(
    upload_environment, request_api, monkeypatch
):
    payload = uuid4().hex.encode()
    monkeypatch.setenv("DOCUMENT_MAX_UPLOAD_BYTES", str(len(payload)))

    response = request_api(
        "POST", DOCUMENTS, files={"file": ("notes.txt", payload, "text/plain")}
    )

    assert int(response.request.headers["content-length"]) > len(payload)
    assert response.status_code == 201
    assert response.json()["size_bytes"] == len(payload)


@pytest.mark.parametrize(
    "limit_name, limit, detail",
    [
        ("MAX_PDF_PAGES", 1, "PDF document exceeds the page limit"),
        ("MAX_PDF_TEXT_CHARS", 8, "PDF document exceeds the extracted text limit"),
    ],
)
def test_pdf_limits_return_422_without_persisting_upload(
    upload_environment, postgres, request_api, monkeypatch, limit_name, limit, detail
):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "Policy")
        pdf.new_page().insert_text((72, 72), f"Private entry {uuid4().hex}")
        payload = pdf.tobytes()
    monkeypatch.setattr(parsing, limit_name, limit)

    result = request_api(
        "POST", DOCUMENTS, files={"file": ("policy.pdf", payload, PDF)}
    )

    assert result.status_code == 422
    assert result.json() == {"detail": detail}
    assert not list(upload_environment.iterdir())
    with Session(postgres) as session:
        assert (
            session.scalar(
                select(Document.id).where(
                    Document.file_hash == sha256(payload).hexdigest()
                )
            )
            is None
        )


def test_document_classification_persists_through_unconfigured_reindex(
    upload_environment, request_api, monkeypatch, tmp_path
):
    payload = f"Invoice approval {uuid4().hex}".encode()
    with monkeypatch.context() as configured:
        configured.setenv("CLASSIFIER_ARTIFACT_DIR", str(tmp_path / "test-model"))
        configured.setattr(
            ArtifactClassifier,
            "load",
            lambda path: ArtifactClassifier(
                lambda text: [0, 0.8, 0.2, 0, 0, 0], "fixture", "fixture"
            ),
        )
        response = request_api(
            "POST", DOCUMENTS, files={"file": ("invoice.txt", payload, "text/plain")}
        )
        assert response.status_code == 201
        initial = response.json()

    assert initial["category"] == 1
    assert initial["classification_confidence"] == 0.8
    assert initial["classifier_version"] == "fixture"

    monkeypatch.delenv("CLASSIFIER_ARTIFACT_DIR", raising=False)
    rebuilt = request_api("POST", f"{DOCUMENTS}/{initial['id']}/reindex").json()
    assert rebuilt["status"] == "READY"
    for key in ("category", "classification_confidence", "classifier_version"):
        assert rebuilt[key] == initial[key]


def test_invalid_configured_classifier_keeps_document_recoverable(
    upload_environment, request_api, monkeypatch, tmp_path
):
    monkeypatch.setenv(
        "CLASSIFIER_ARTIFACT_DIR", str(tmp_path / "missing-private-artifact")
    )
    response = request_api(
        "POST",
        DOCUMENTS,
        files={"file": ("invoice.txt", uuid4().hex.encode(), "text/plain")},
    )
    assert response.status_code == 503
    assert response.json() == {"detail": "Classification service unavailable"}

    (source,) = upload_environment.iterdir()
    document_id = UUID(hex=source.name)
    detail = request_api("GET", f"{DOCUMENTS}/{document_id}").json()
    assert detail["status"] == "FAILED" and detail["category"] is None

    monkeypatch.delenv("CLASSIFIER_ARTIFACT_DIR")
    rebuilt = request_api("POST", f"{DOCUMENTS}/{document_id}/reindex").json()
    assert rebuilt["status"] == "READY" and rebuilt["category"] is None
