from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.search import QueryText, SearchFilters, SourceLocator


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: QueryText
    filters: SearchFilters = Field(default_factory=SearchFilters)
    conversation_id: UUID | None = None
    create_conversation: bool = False

    @model_validator(mode="after")
    def history_options_are_valid(self) -> "ChatRequest":
        if self.create_conversation and self.conversation_id is not None:
            raise ValueError("Choose one history option")
        if (
            self.create_conversation or self.conversation_id is not None
        ) and "\0" in self.question:
            raise ValueError("Invalid history question")
        return self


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
    conversation_id: UUID | None = None
