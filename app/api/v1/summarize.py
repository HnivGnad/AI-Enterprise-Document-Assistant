from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.ai.rag.generation import GenerationError, GenerationProvider
from app.api.v1.chat import generation_provider
from app.api.v1.search import SearchDependency
from app.schemas.documents import DocumentErrorResponse
from app.schemas.summarize import SummaryRequest, SummaryResponse
from app.services.search import SourceDocumentMissing
from app.services.summarize import SummaryService

router = APIRouter(prefix="/api/v1/summarize", tags=["summarize"])


@router.post(
    "",
    response_model=SummaryResponse,
    responses={code: {"model": DocumentErrorResponse} for code in (404, 422, 503)},
)
def summarize(
    request: SummaryRequest,
    search: SearchDependency,
    provider: Annotated[GenerationProvider, Depends(generation_provider)],
) -> SummaryResponse:
    try:
        return SummaryService(search, provider).summarize(request)
    except SourceDocumentMissing:
        raise HTTPException(404, "Document not found") from None
    except GenerationError:
        raise HTTPException(503, "Generation service unavailable") from None
