import re
from collections.abc import Iterable
from hashlib import sha256
from pathlib import PurePosixPath
from typing import BinaryIO
from uuid import UUID, uuid4, uuid5

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.preprocessing.chunking import (
    ChunkTokenizer,
    LocalTokenizer,
    PreprocessingError,
    build_chunks,
)
from app.ai.preprocessing.parsing import (
    DOCX,
    PDF,
    TXT,
    ParsedSection,
    ParseError,
    parse_document,
)
from app.core.document_storage import LocalDocumentStorage
from app.models.db import Document, DocumentChunk, DocumentStatus
from app.repositories.documents import DocumentRepository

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
        tokenizer: ChunkTokenizer | None = None,
    ) -> None:
        self.session = session
        self.repository = DocumentRepository(session)
        self.storage = storage
        self.max_bytes = max_bytes
        self.tokenizer = tokenizer if tokenizer is not None else LocalTokenizer()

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
        return self.prepare_chunks(document_id, sections)

    def prepare_chunks(
        self, document_id: UUID, sections: Iterable[ParsedSection]
    ) -> Document:
        document = self.get(document_id, for_update=True)
        if document.status == DocumentStatus.PROCESSING:
            return document
        if document.status not in (DocumentStatus.PENDING, DocumentStatus.FAILED):
            raise DocumentError(
                409, "Document cannot be processed in its current state"
            )

        try:
            chunks = build_chunks(sections, self.tokenizer)
        except PreprocessingError:
            document.status = DocumentStatus.FAILED
            document.error_message = "Document text could not be prepared for indexing"
        else:
            self.session.add_all(
                DocumentChunk(
                    id=uuid5(document_id, f"chunk:{index}"),
                    document_id=document_id,
                    chunk_index=index,
                    content=chunk.text,
                    page_number=chunk.page_number,
                    locator=chunk.locator,
                )
                for index, chunk in enumerate(chunks)
            )
            document.status = DocumentStatus.PROCESSING
            document.error_message = None

        self.session.flush()
        self.session.refresh(document)
        self.session.commit()
        return document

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
            self.storage.delete(document_id)
            self.session.delete(document)
            self.session.commit()
