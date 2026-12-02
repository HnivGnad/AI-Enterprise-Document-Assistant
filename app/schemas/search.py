from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

SearchMethod = Literal["bm25", "semantic", "hybrid"]
SearchFallback = Literal["dense_unavailable", "reranker_unavailable"]
QueryText = Annotated[str, Field(min_length=1, max_length=1000)]


class SearchFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_ids: list[UUID] | None = Field(default=None, max_length=100)
    category: int | None = Field(default=None, ge=0, le=5)


class SearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    query: QueryText
    method: SearchMethod = "bm25"
    top_k: int = Field(default=5, ge=1, le=50)
    filters: SearchFilters = Field(default_factory=SearchFilters)
    rerank: bool = False

    @model_validator(mode="after")
    def reranking_requires_hybrid(self) -> "SearchRequest":
        if self.rerank and self.method != "hybrid":
            raise ValueError("Reranking requires hybrid search")
        return self


class SourceLocator(BaseModel):
    page_number: int | None = Field(default=None, ge=1)
    reference: str | None = None


class SearchHit(BaseModel):
    document_id: UUID
    chunk_id: UUID
    filename: str
    excerpt: str
    locator: SourceLocator | None
    rank: int = Field(ge=1)
    score: float = Field(allow_inf_nan=False)
    method: SearchMethod


class SearchResponse(BaseModel):
    hits: list[SearchHit]
    fallback: SearchFallback | None = None
