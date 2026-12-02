from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse

from app.core.database import DatabaseConfigurationError, database_engine

app = FastAPI(title="AI Enterprise Document Assistant")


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
