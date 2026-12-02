from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.db import Document, DocumentStatus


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
