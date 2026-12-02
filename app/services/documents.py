import logging
import re
from collections.abc import Iterable
from hashlib import sha256
from pathlib import PurePosixPath
from typing import BinaryIO
from uuid import UUID, uuid4, uuid5

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.embeddings.minilm import EmbeddingInputError, EmbeddingUnavailable
from app.ai.preprocessing.chunking import PreprocessingError, build_chunks
from app.ai.preprocessing.parsing import (
    DOCX,
    PDF,
    TXT,
    ParsedSection,
    ParseError,
    parse_document,
)
from app.core.classifier import classify_sections
from app.core.document_storage import LocalDocumentStorage
from app.models.db import Document, DocumentChunk, DocumentStatus
from app.repositories.documents import DocumentRepository
from app.repositories.vectors import VectorStore, VectorUnavailable
from app.services.document_indexing import EmbeddingProvider, vector_points
from ml.inference.classifier import ClassifierUnavailable, InvalidClassifierInput

logger = logging.getLogger(__name__)

MEDIA_TYPES = {
    ".pdf": PDF,
    ".docx": DOCX,
    ".txt": TXT,
}
INVALID_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
RESERVED_FILENAME = re.compile(
    r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", re.IGNORECASE
)


class DocumentError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def upload_media_type(filename: str, content_type: str | None) -> str:
    if (
        not filename
        or len(filename) > 255
        or filename != filename.strip()
        or INVALID_FILENAME.search(filename)
        or RESERVED_FILENAME.fullmatch(filename.split(".", 1)[0].rstrip(" "))
    ):
        raise DocumentError(422, "Invalid filename")
    media_type = MEDIA_TYPES.get(PurePosixPath(filename).suffix.lower())
    declared_type = (content_type or "").split(";", 1)[0].strip().lower()
    if not media_type or declared_type not in (
        "",
        "application/octet-stream",
        media_type,
    ):
        raise DocumentError(415, "Unsupported document format")
    return media_type


def measure_upload(source: BinaryIO, max_bytes: int) -> tuple[int, str]:
    digest = sha256()
    size = 0
    while data := source.read(64 * 1024):
        size += len(data)
        if size > max_bytes:
            raise DocumentError(413, "Document exceeds the upload size limit")
        digest.update(data)
    if size == 0:
        raise DocumentError(422, "Document is empty")
    source.seek(0)
    return size, digest.hexdigest()


class DocumentService:
    def __init__(
        self,
        session: Session,
        storage: LocalDocumentStorage,
        max_bytes: int,
        embedder: EmbeddingProvider,
        vectors: VectorStore,
    ) -> None:
        self.session = session
        self.repository = DocumentRepository(session)
        self.storage = storage
        self.max_bytes = max_bytes
        self.embedder = embedder
        self.vectors = vectors

    def upload(
        self, filename: str, content_type: str | None, source: BinaryIO
    ) -> Document:
        media_type = upload_media_type(filename, content_type)
        size, file_hash = measure_upload(source, self.max_bytes)
        try:
            sections = parse_document(source, media_type)
        except ParseError as error:
            raise DocumentError(422, str(error)) from None
        source.seek(0)
        document_id = uuid4()
        document = Document(
            id=document_id,
            filename=filename,
            media_type=media_type,
            size_bytes=size,
            file_hash=file_hash,
            storage_path=document_id.hex,
            status=DocumentStatus.PENDING,
        )
        self.session.add(document)
        try:
            self.session.flush()
        except IntegrityError as error:
            if getattr(getattr(error.orig, "diag", None), "constraint_name", None) == (
                "uq_documents_file_hash"
            ):
                raise DocumentError(409, "Document already exists") from None
            raise
        self.storage.save(document_id, source)
        # A connection loss at commit can leave its outcome unknown. Retain the source.
        self.session.commit()
        return self.reindex(document_id, sections)

    def reindex(
        self, document_id: UUID, sections: Iterable[ParsedSection] | None = None
    ) -> Document:
        document = self.get(document_id, for_update=True)
        if document.status == DocumentStatus.DELETING:
            raise DocumentError(409, "Document deletion is in progress")

        document.status = DocumentStatus.PROCESSING
        document.error_message = None
        # Keep old candidates out of search before replacing any vectors.
        self.session.commit()

        document = self.get(document_id, for_update=True)
        if document.status == DocumentStatus.DELETING:
            raise DocumentError(409, "Document deletion is in progress")
        if document.status != DocumentStatus.PROCESSING:
            # A concurrent rebuild already finished for the same immutable source.
            return document

        try:
            with self.session.begin_nested():
                source_sections = (
                    list(sections)
                    if sections is not None
                    else self._read_source(document)
                )
                if classification := classify_sections(source_sections):
                    document.category = classification.category_id
                    document.classification_confidence = classification.confidence
                    document.classifier_version = classification.model_version
                chunks = self._replace_chunks(document, source_sections)
                self.vectors.replace(
                    document.id, vector_points(document, chunks, self.embedder)
                )
        except (
            ParseError,
            PreprocessingError,
            EmbeddingInputError,
            InvalidClassifierInput,
        ):
            self._index_failed(
                document, "Document text could not be prepared for indexing"
            )
            return document
        except ClassifierUnavailable:
            self._index_failed(
                document, "Document classifier unavailable. Retry reindex."
            )
            raise DocumentError(503, "Classification service unavailable") from None
        except (VectorUnavailable, EmbeddingUnavailable, OSError):
            self._index_failed(document, "Document index unavailable. Retry reindex.")
            raise DocumentError(503, "Document indexing unavailable") from None

        document.status = DocumentStatus.READY
        self._commit_status(document)
        return document

    def _read_source(self, document: Document) -> list[ParsedSection]:
        with self.storage.path(document.id).open("rb") as source:
            try:
                size, file_hash = measure_upload(source, document.size_bytes)
            except DocumentError:
                raise ParseError(
                    "Stored source differs from uploaded document"
                ) from None
            if size != document.size_bytes or file_hash != document.file_hash:
                raise ParseError("Stored source differs from uploaded document")
            return parse_document(source, document.media_type)

    def _replace_chunks(
        self, document: Document, sections: Iterable[ParsedSection]
    ) -> list[DocumentChunk]:
        chunks = []
        for index, chunk in enumerate(build_chunks(sections, self.embedder)):
            chunk_id = uuid5(document.id, f"chunk:{index}")
            chunks.append(
                DocumentChunk(
                    id=chunk_id,
                    document_id=document.id,
                    chunk_index=index,
                    content=chunk.text,
                    page_number=chunk.page_number,
                    locator=chunk.locator,
                    vector_id=chunk_id,
                    embedding_version=self.embedder.model_revision,
                )
            )
        self.session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document.id)
        )
        self.session.add_all(chunks)
        self.session.flush()
        return chunks

    def _index_failed(self, document: Document, message: str) -> None:
        # The outer row lock survives the savepoint rollback.
        try:
            self.vectors.delete_document(document.id)
        except VectorUnavailable:
            logger.warning("Vector cleanup pending for document %s", document.id)
            message = "Index cleanup pending. Retry reindex or delete."
        document.status = DocumentStatus.FAILED
        document.error_message = message
        self._commit_status(document)

    def _commit_status(self, document: Document) -> None:
        self.session.flush()
        self.session.refresh(document)
        self.session.commit()

    def get(self, document_id: UUID, *, for_update: bool = False) -> Document:
        document = self.repository.get(document_id, for_update=for_update)
        if document is None:
            raise DocumentError(404, "Document not found")
        return document

    def delete(self, document_id: UUID) -> None:
        document = self.get(document_id, for_update=True)
        document.status = DocumentStatus.DELETING
        self.session.commit()
        # Persist the retry state before touching the source file.
        document = self.repository.get(document_id, for_update=True)
        if document is not None:
            self.vectors.delete_document(document_id)
            self.storage.delete(document_id)
            self.session.delete(document)
            self.session.commit()
