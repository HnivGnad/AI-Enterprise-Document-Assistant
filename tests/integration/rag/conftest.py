import json
import os
from pathlib import Path
from uuid import UUID

import fitz
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1.chat import DEFAULT_MODEL
from app.api.v1.chat import router as chat_router
from app.api.v1.documents import embedding_provider, vector_store
from app.api.v1.documents import router as documents_router
from app.api.v1.search import router as search_router
from app.models.db import Document

PILOT = Path(__file__).resolve().parents[3] / "data/evaluation/retrieval_pilot_v1.json"


@pytest.fixture
def rag_client(postgres, tmp_path, monkeypatch):
    url = os.environ.get("BACKEND_TEST_QDRANT_URL")
    if not url or os.environ.get("BACKEND_TEST_REAL_EMBEDDINGS") != "1":
        pytest.skip("Set BACKEND_TEST_QDRANT_URL and BACKEND_TEST_REAL_EMBEDDINGS=1")
    monkeypatch.setenv("QDRANT_URL", url)
    monkeypatch.setenv("DOCUMENT_STORAGE_ROOT", str(tmp_path))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    embedding_provider.cache_clear()
    vector_store.cache_clear()
    store = vector_store()
    api = FastAPI()
    api.include_router(documents_router)
    api.include_router(search_router)
    api.include_router(chat_router)
    try:
        with TestClient(api) as client:
            yield client
            for source in tmp_path.iterdir():
                if source.is_file():
                    response = client.delete(
                        f"/api/v1/documents/{UUID(hex=source.name)}"
                    )
                    assert response.status_code == 204, response.text
    finally:
        store.client.close()
        vector_store.cache_clear()
        embedding_provider.cache_clear()


@pytest.fixture
def pilot_corpus(rag_client, postgres):
    pilot = json.loads(PILOT.read_text(encoding="utf-8"))
    documents = {}
    for spec in pilot["documents"]:
        if spec["filename"].endswith(".pdf"):
            with fitz.open() as pdf:
                page = pdf.new_page()
                page.insert_textbox(fitz.Rect(50, 50, 550, 250), spec["text"])
                content = pdf.tobytes()
            media_type = "application/pdf"
        else:
            content, media_type = spec["text"].encode("utf-8"), "text/plain"
        response = rag_client.post(
            "/api/v1/documents", files={"file": (spec["filename"], content, media_type)}
        )
        assert response.status_code == 201, response.text
        result = response.json()
        assert result["status"] == "READY"
        documents[spec["id"]] = {**spec, "uuid": result["id"]}

    # Classification is scheduled for P1. Set representative SQL categories to
    # test that search uses authoritative filters even if Qdrant metadata lags.
    with Session(postgres) as session, session.begin():
        for spec in documents.values():
            session.get(Document, UUID(spec["uuid"])).category = spec["category"]
    return documents, pilot["queries"]


@pytest.fixture
def ollama_url(monkeypatch):
    url = os.environ.get("RAG_TEST_OLLAMA_URL")
    if not url:
        pytest.skip("Set RAG_TEST_OLLAMA_URL to the dedicated Ollama instance")
    monkeypatch.setenv("RAG_OLLAMA_URL", url)
    monkeypatch.setenv("RAG_OLLAMA_MODEL", DEFAULT_MODEL)
    return url
