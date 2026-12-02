from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, field_validator

from app.schemas.chat import Citation


class HistoryRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: AwareDatetime

    @field_validator("created_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


class ConversationSummary(HistoryRecord):
    title: str


class ConversationMessage(HistoryRecord):
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation]
    latency_ms: int | None


class ConversationDetail(ConversationSummary):
    messages: list[ConversationMessage]


class ConversationList(BaseModel):
    items: list[ConversationSummary]
    offset: int
    limit: int
    total: int
