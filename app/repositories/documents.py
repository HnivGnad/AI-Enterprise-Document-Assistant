from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.db import Document, DocumentChunk, DocumentStatus


class DocumentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, document_id: UUID, *, for_update: bool = False) -> Document | None:
        return self.session.get(
            Document,
            document_id,
            with_for_update=for_update,
            populate_existing=for_update,
        )

    def list(
        self,
        offset: int,
        limit: int,
        status: DocumentStatus | None,
        category: int | None,
    ) -> tuple[list[Document], int]:
        query = select(Document)
        if status is not None:
            query = query.where(Document.status == status)
        if category is not None:
            query = query.where(Document.category == category)
        total = self.session.scalar(select(func.count()).select_from(query.subquery()))
        documents = self.session.scalars(
            query.order_by(Document.created_at.desc(), Document.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return list(documents), total or 0

    def ready_chunks(
        self,
        chunk_ids: Sequence[UUID] | None = None,
        *,
        document_ids: Sequence[UUID] | None = None,
        category: int | None = None,
        embedding_version: str | None = None,
    ) -> list[tuple[Document, DocumentChunk]]:
        query = (
            select(Document, DocumentChunk)
            .join(DocumentChunk, DocumentChunk.document_id == Document.id)
            .where(
                Document.status == DocumentStatus.READY,
                DocumentChunk.vector_id == DocumentChunk.id,
                DocumentChunk.embedding_version.is_not(None),
            )
        )
        if chunk_ids is not None:
            query = query.where(DocumentChunk.id.in_(chunk_ids))
        if document_ids is not None:
            query = query.where(Document.id.in_(document_ids))
        if category is not None:
            query = query.where(Document.category == category)
        if embedding_version is not None:
            query = query.where(DocumentChunk.embedding_version == embedding_version)
        query = query.order_by(Document.id, DocumentChunk.chunk_index)
        return [(document, chunk) for document, chunk in self.session.execute(query)]
