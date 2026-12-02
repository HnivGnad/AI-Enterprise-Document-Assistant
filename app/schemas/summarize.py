from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.chat import Citation


class SummaryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: UUID


class SummaryResponse(BaseModel):
    summary: str
    citations: list[Citation]
    abstained: bool
    latency_ms: int = Field(ge=0)
