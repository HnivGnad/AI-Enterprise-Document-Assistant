import os
from uuid import UUID

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.ai.preprocessing.chunking import LocalTokenizer
from app.api.v1.documents import embedding_provider, vector_store
from app.core.database import database_engine
from app.main import app
from app.models.db import Document


@pytest.fixture
def postgres(monkeypatch):
    url = os.environ.get("BACKEND_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set BACKEND_TEST_DATABASE_URL to a migrated integration database")
    monkeypatch.setenv("DATABASE_URL", url)
    database_engine.cache_clear()
    engine = database_engine()
    try:
        yield engine
    finally:
        engine.dispose()
        database_engine.cache_clear()


class FakeEmbedder(LocalTokenizer):
    model_revision = "test-revision"
    dimensions = 384
    max_tokens = 256
    special_tokens = 2

    def encode(self, texts):
        return [[1.0] + [0.0] * (self.dimensions - 1) for _ in texts]


class FakeVectorStore:
    def replace(self, document_id, points):
        list(points)

    def delete_document(self, document_id):
        pass


@pytest.fixture
def fake_embedder():
    return FakeEmbedder()


@pytest.fixture
def upload_environment(postgres, tmp_path, monkeypatch, fake_embedder):
    monkeypatch.setenv("DOCUMENT_STORAGE_ROOT", str(tmp_path))
    monkeypatch.setitem(
        app.dependency_overrides, embedding_provider, lambda: fake_embedder
    )
    monkeypatch.setitem(app.dependency_overrides, vector_store, FakeVectorStore)
    try:
        yield tmp_path
    finally:
        with Session(postgres) as session, session.begin():
            ids = [UUID(hex=path.name) for path in tmp_path.iterdir() if path.is_file()]
            session.execute(delete(Document).where(Document.id.in_(ids)))
