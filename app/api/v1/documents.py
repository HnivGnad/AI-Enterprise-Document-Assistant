import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from qdrant_client import QdrantClient
from sqlalchemy.exc import OperationalError, TimeoutError
from sqlalchemy.orm import Session

from app.ai.embeddings.minilm import DIMENSIONS, MODEL_REVISION, MiniLMEmbedder
from app.core.database import DatabaseConfigurationError, database_engine
from app.core.document_storage import LocalDocumentStorage
from app.core.document_upload import DOCUMENTS_PATH, document_max_upload_bytes
from app.models.db import Document, DocumentStatus
from app.repositories.vectors import QdrantVectorStore, VectorStore, VectorUnavailable
from app.schemas.documents import DocumentErrorResponse, DocumentList, DocumentResponse
from app.services.document_indexing import EmbeddingProvider
from app.services.documents import DocumentError, DocumentService

router = APIRouter(
    prefix=DOCUMENTS_PATH,
    tags=["documents"],
    responses={
        422: {"model": DocumentErrorResponse, "description": "Invalid document request"}
    },
)


@lru_cache(maxsize=1)
def embedding_provider() -> EmbeddingProvider:
    return MiniLMEmbedder(
        cache_dir=Path(os.environ.get("EMBEDDING_CACHE_DIR", ".local/huggingface/hub")),
        local_files_only=os.environ.get("HF_HUB_OFFLINE") == "1",
    )


@lru_cache(maxsize=1)
def vector_store() -> VectorStore:
    try:
        client = QdrantClient(
            url=os.environ.get("QDRANT_URL", "http://127.0.0.1:6311"),
            timeout=5,
            check_compatibility=False,
        )
    except ValueError:
        raise HTTPException(503, "Document service unavailable") from None
    return QdrantVectorStore(client, MODEL_REVISION, DIMENSIONS)


def document_service(
    embedder: Annotated[EmbeddingProvider, Depends(embedding_provider)],
    vectors: Annotated[VectorStore, Depends(vector_store)],
):
    root = Path(os.environ.get("DOCUMENT_STORAGE_ROOT", ".local/documents"))
    try:
        max_bytes = document_max_upload_bytes()
    except ValueError:
        raise HTTPException(503, "Document service unavailable") from None
    try:
        with Session(database_engine(), expire_on_commit=False) as session:
            yield DocumentService(
                session, LocalDocumentStorage(root), max_bytes, embedder, vectors
            )
    except DocumentError as error:
        raise HTTPException(error.status_code, error.detail) from None
    except (
        DatabaseConfigurationError,
        OperationalError,
        TimeoutError,
        OSError,
        VectorUnavailable,
    ):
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


@router.post(
    "/{document_id}/reindex",
    response_model=DocumentResponse,
    responses={
        **UNAVAILABLE,
        **NOT_FOUND,
        409: {
            "model": DocumentErrorResponse,
            "description": "Document deletion is in progress",
        },
    },
)
def reindex_document(service: Service, document_id: UUID) -> Document:
    return service.reindex(document_id)
