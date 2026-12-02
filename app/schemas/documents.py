from datetime import UTC, datetime
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, field_validator

from app.models.db import DocumentStatus


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    media_type: str
    size_bytes: int
    category: int | None
    classification_confidence: float | None
    classifier_version: str | None
    status: DocumentStatus
    error_message: str | None
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


class DocumentList(BaseModel):
    items: list[DocumentResponse]
    offset: int
    limit: int
    total: int


class DocumentErrorResponse(BaseModel):
    detail: str
