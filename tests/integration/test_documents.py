from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.document_storage import LocalDocumentStorage
from app.models.db import Document

DOCUMENTS = "/api/v1/documents"


@pytest.fixture
def upload_environment(postgres, tmp_path, monkeypatch):
    monkeypatch.setenv("DOCUMENT_STORAGE_ROOT", str(tmp_path))
    try:
        yield tmp_path
    finally:
        with Session(postgres) as session, session.begin():
            ids = [UUID(hex=path.name) for path in tmp_path.iterdir() if path.is_file()]
            session.execute(delete(Document).where(Document.id.in_(ids)))


def test_document_crud_and_deduplication(upload_environment, request_api):
    payload = uuid4().hex.encode()
    response = request_api(
        "POST", DOCUMENTS, files={"file": ("Notes.TXT", payload, "text/plain")}
    )
    assert response.status_code == 201
    document = response.json()
    assert document["filename"] == "Notes.TXT"
    assert document["status"] == "PENDING"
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

    page = request_api(
        "GET", DOCUMENTS, params={"status": "PENDING", "limit": 1}
    ).json()
    assert page["items"] == [document]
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
