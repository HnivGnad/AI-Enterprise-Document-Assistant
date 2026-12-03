from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse

from app.api.v1.chat import router as chat_router
from app.api.v1.classify import router as classify_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.documents import router as documents_router
from app.api.v1.metrics import router as metrics_router
from app.api.v1.search import router as search_router
from app.api.v1.summarize import router as summarize_router
from app.core.database import DatabaseConfigurationError, database_engine
from app.core.document_upload import DocumentUploadLimit

app = FastAPI(title="AI Enterprise Document Assistant")
app.add_middleware(DocumentUploadLimit)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(chat_router)
app.include_router(summarize_router)
app.include_router(classify_router)
app.include_router(conversations_router)
app.include_router(metrics_router)


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get(
    "/ready", response_model=HealthResponse, responses={503: {"model": HealthResponse}}
)
def readiness() -> HealthResponse | JSONResponse:
    try:
        with database_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except (DatabaseConfigurationError, SQLAlchemyError):
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return HealthResponse(status="ok")


@app.exception_handler(RequestValidationError)
async def invalid_request(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": "Invalid request"})
