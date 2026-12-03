from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import DatabaseConfigurationError, database_engine
from app.models.db import Document, DocumentStatus
from app.schemas.documents import DocumentErrorResponse
from app.schemas.metrics import MetricsResponse, OperationalMetrics
from app.services.metrics import MetricsUnavailable, experiment_metrics

router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])


@router.get(
    "",
    response_model=MetricsResponse,
    responses={503: {"model": DocumentErrorResponse}},
)
def metrics() -> MetricsResponse:
    try:
        experiments = experiment_metrics()
        with Session(database_engine()) as session:
            total, ready = session.execute(
                select(
                    func.count(),
                    func.count().filter(Document.status == DocumentStatus.READY),
                ).select_from(Document)
            ).one()
    except (DatabaseConfigurationError, MetricsUnavailable, SQLAlchemyError):
        raise HTTPException(503, "Metrics service unavailable") from None
    return MetricsResponse(
        operational=OperationalMetrics(documents_total=total, documents_ready=ready),
        experiments=experiments,
    )
