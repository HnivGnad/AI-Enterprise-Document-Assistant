from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import OperationalError, TimeoutError
from sqlalchemy.orm import Session

from app.ai.embeddings.minilm import EmbeddingInputError, EmbeddingUnavailable
from app.api.v1.documents import embedding_provider, vector_store
from app.core.database import DatabaseConfigurationError, database_engine
from app.repositories.documents import DocumentRepository
from app.repositories.vectors import VectorUnavailable
from app.schemas.documents import DocumentErrorResponse
from app.schemas.search import SearchRequest, SearchResponse
from app.services.search import SearchService


def search_service():
    try:
        with Session(database_engine()) as session:
            yield SearchService(
                DocumentRepository(session), embedding_provider, vector_store
            )
    except EmbeddingInputError as error:
        raise HTTPException(422, str(error)) from None
    except (
        DatabaseConfigurationError,
        EmbeddingUnavailable,
        OperationalError,
        TimeoutError,
        VectorUnavailable,
    ):
        raise HTTPException(503, "Search service unavailable") from None


SearchDependency = Annotated[SearchService, Depends(search_service, scope="function")]
router = APIRouter(prefix="/api/v1/search", tags=["search"])


@router.post(
    "",
    response_model=SearchResponse,
    response_model_exclude_unset=True,
    responses={
        422: {"model": DocumentErrorResponse},
        503: {"model": DocumentErrorResponse},
    },
)
def search(request: SearchRequest, service: SearchDependency) -> SearchResponse:
    return service.search_result(request)
