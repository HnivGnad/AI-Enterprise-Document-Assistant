from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.search import QueryText, SearchFilters, SourceLocator


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: QueryText
    filters: SearchFilters = Field(default_factory=SearchFilters)


class Citation(BaseModel):
    document_id: UUID
    chunk_id: UUID
    filename: str
    locator: SourceLocator | None
    excerpt: str


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    abstained: bool
    latency_ms: int = Field(ge=0)
