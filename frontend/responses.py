"""The response fields consumed from the public HTTP API."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

SearchMethod = Literal["bm25", "semantic"]


class DocumentResponse(BaseModel):
    id: UUID
    filename: str
    media_type: str
    size_bytes: int
    status: str
    error_message: str | None
    created_at: AwareDatetime
    updated_at: AwareDatetime


class DocumentList(BaseModel):
    items: list[DocumentResponse]
    offset: int = Field(ge=0)
    total: int = Field(ge=0)


class SourceLocator(BaseModel):
    page_number: int | None = Field(ge=1)
    reference: str | None


class Citation(BaseModel):
    document_id: UUID
    chunk_id: UUID
    filename: str
    locator: SourceLocator | None
    excerpt: str


class SearchHit(Citation):
    rank: int = Field(ge=1)
    score: float = Field(allow_inf_nan=False)
    method: SearchMethod


class SearchResponse(BaseModel):
    hits: list[SearchHit]


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    abstained: bool
    latency_ms: int = Field(ge=0)
