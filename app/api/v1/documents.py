import os
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.exc import OperationalError, TimeoutError
from sqlalchemy.orm import Session

from app.core.database import DatabaseConfigurationError, database_engine
from app.core.document_storage import LocalDocumentStorage
from app.models.db import Document, DocumentStatus
from app.schemas.documents import DocumentErrorResponse, DocumentList, DocumentResponse
from app.services.documents import DocumentError, DocumentService

router = APIRouter(
    prefix="/api/v1/documents",
    tags=["documents"],
    responses={
        422: {"model": DocumentErrorResponse, "description": "Invalid document request"}
    },
)


def document_service():
    root = Path(os.environ.get("DOCUMENT_STORAGE_ROOT", ".local/documents"))
    try:
        max_bytes = int(os.environ.get("DOCUMENT_MAX_UPLOAD_BYTES", "20971520"))
        if max_bytes < 1:
            raise ValueError
    except ValueError:
        raise HTTPException(503, "Document service unavailable") from None
    try:
        with Session(database_engine(), expire_on_commit=False) as session:
            yield DocumentService(session, LocalDocumentStorage(root), max_bytes)
    except DocumentError as error:
        raise HTTPException(error.status_code, error.detail) from None
    except (DatabaseConfigurationError, OperationalError, TimeoutError, OSError):
        raise HTTPException(503, "Document service unavailable") from None


Service = Annotated[DocumentService, Depends(document_service, scope="function")]
UNAVAILABLE = {
    503: {"model": DocumentErrorResponse, "description": "Document service unavailable"}
}
NOT_FOUND = {404: {"model": DocumentErrorResponse, "description": "Document not found"}}


@router.post(
    "",
    status_code=201,
    response_model=DocumentResponse,
    responses={
        **UNAVAILABLE,
        409: {"model": DocumentErrorResponse, "description": "Document already exists"},
        413: {
            "model": DocumentErrorResponse,
            "description": "Document exceeds the size limit",
        },
        415: {
            "model": DocumentErrorResponse,
            "description": "Unsupported document format",
        },
    },
)
def upload_document(service: Service, file: Annotated[UploadFile, File()]) -> Document:
    return service.upload(file.filename or "", file.content_type, file.file)


@router.get("", response_model=DocumentList, responses=UNAVAILABLE)
def list_documents(
    service: Service,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    status: DocumentStatus | None = None,
    category: Annotated[int | None, Query(ge=0, le=5)] = None,
) -> DocumentList:
    documents, total = service.repository.list(offset, limit, status, category)
    return DocumentList(
        items=[DocumentResponse.model_validate(document) for document in documents],
        offset=offset,
        limit=limit,
        total=total,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    responses={**UNAVAILABLE, **NOT_FOUND},
)
def get_document(service: Service, document_id: UUID) -> Document:
    return service.get(document_id)


@router.delete(
    "/{document_id}", status_code=204, responses={**UNAVAILABLE, **NOT_FOUND}
)
def delete_document(service: Service, document_id: UUID) -> None:
    service.delete(document_id)
