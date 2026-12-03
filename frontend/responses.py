"""The response fields consumed from the public HTTP API."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

SearchMethod = Literal["bm25", "semantic", "hybrid"]
SearchFallback = Literal["dense_unavailable", "reranker_unavailable"]
CategoryID = Annotated[int, Field(ge=0, le=5)]
Confidence = Annotated[float, Field(ge=0, le=1)]


class DocumentResponse(BaseModel):
    id: UUID
    filename: str
    media_type: str
    size_bytes: int
    status: str
    error_message: str | None
    created_at: AwareDatetime
    updated_at: AwareDatetime
    category: CategoryID | None = None
    classification_confidence: Confidence | None = None
    classifier_version: str | None = None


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
    fallback: SearchFallback | None = None


class SummaryResponse(BaseModel):
    summary: str
    citations: list[Citation]
    abstained: bool
    latency_ms: int = Field(ge=0)


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    abstained: bool
    latency_ms: int = Field(ge=0)
    conversation_id: UUID | None = None


class ClassificationResponse(BaseModel):
    category_id: CategoryID
    category: str
    confidence: Confidence
    model_version: str


class ConversationSummary(BaseModel):
    id: UUID
    title: str
    created_at: AwareDatetime


class ConversationList(BaseModel):
    items: list[ConversationSummary]
    offset: int = Field(ge=0)
    limit: int = Field(gt=0)
    total: int = Field(ge=0)


class ConversationMessage(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation]
    latency_ms: int | None = Field(ge=0)
    created_at: AwareDatetime


class ConversationDetail(ConversationSummary):
    messages: list[ConversationMessage]


MetricCount = Annotated[int, Field(ge=0)]
MetricRate = Annotated[float, Field(ge=0, le=1)]
LatencyMs = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class OperationalMetrics(BaseModel):
    documents_total: MetricCount
    documents_ready: MetricCount


class RetrievalMetrics(BaseModel):
    method: str
    recall_at_5: MetricRate
    mrr_at_5: MetricRate
    p95_ms: LatencyMs


class GenerationMetrics(BaseModel):
    complete: MetricCount
    cases: MetricCount
    citation_support: MetricRate
    p95_ms: LatencyMs


class ExperimentMetrics(BaseModel):
    held_out_cases: MetricCount
    retrieval: list[RetrievalMetrics]
    generation: GenerationMetrics


class MetricsResponse(BaseModel):
    operational: OperationalMetrics
    experiments: ExperimentMetrics
