from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="AI Enterprise Document Assistant")


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")
