from typing import Annotated, Literal

from pydantic import BaseModel, Field

Fraction = Annotated[float, Field(ge=0, le=1)]
Milliseconds = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Count = Annotated[int, Field(ge=0, strict=True)]


class OperationalMetrics(BaseModel):
    documents_total: Count
    documents_ready: Count


class RetrievalMetrics(BaseModel):
    method: Literal["bm25", "semantic", "rrf", "rerank"]
    recall_at_5: Fraction
    mrr_at_5: Fraction
    p95_ms: Milliseconds


class GenerationMetrics(BaseModel):
    complete: Count
    cases: Count
    citation_support: Fraction
    p95_ms: Milliseconds


class ExperimentMetrics(BaseModel):
    held_out_cases: Count
    retrieval: list[RetrievalMetrics]
    generation: GenerationMetrics


class MetricsResponse(BaseModel):
    operational: OperationalMetrics
    experiments: ExperimentMetrics
