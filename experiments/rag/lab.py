"""Index synthetic evaluation rows using the local PostgreSQL and Qdrant fixtures."""

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from hashlib import sha256
from io import BytesIO
from time import perf_counter
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from qdrant_client import QdrantClient
from sqlalchemy import create_engine, make_url
from sqlalchemy.orm import Session

from app.ai.embeddings.minilm import MiniLMEmbedder
from app.ai.preprocessing.chunking import build_chunks, normalize_text
from app.ai.preprocessing.parsing import ParsedSection, parse_document
from app.models.db import Document, DocumentChunk, DocumentStatus
from app.repositories.documents import DocumentRepository
from app.repositories.vectors import QdrantVectorStore
from app.schemas.search import SearchFilters
from app.services.document_indexing import vector_points
from app.services.search import SearchService
from experiments.rag.pilot import Pilot

VARIANTS = ("CH-01", "CH-02", "CH-04")


def _paragraph_chunks(
    section: ParsedSection, embedder: MiniLMEmbedder
) -> list[ParsedSection]:
    text = normalize_text(section.text)
    budget = 128 - embedder.special_tokens
    if len(embedder.offsets(text)) <= budget:
        return [replace(section, text=text)]

    chunks = []
    block = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        candidate = f"{block} {sentence}".strip()
        if len(embedder.offsets(candidate)) <= budget:
            block = candidate
            continue
        if block:
            chunks.append(replace(section, text=block))
        if len(embedder.offsets(sentence)) > budget:
            chunks.extend(build_chunks([replace(section, text=sentence)], embedder))
            block = ""
        else:
            block = sentence
    if block:
        chunks.append(replace(section, text=block))
    return chunks


def chunk_document(
    source: bytes, variant: str, embedder: MiniLMEmbedder
) -> list[ParsedSection]:
    sections = parse_document(BytesIO(source), "text/plain")
    if variant == "CH-01":
        return build_chunks(sections, embedder, max_tokens=128, overlap=16)
    if variant == "CH-02":
        return build_chunks(sections, embedder, max_tokens=256, overlap=32)
    if variant == "CH-04":
        return [
            chunk
            for section in sections
            for chunk in _paragraph_chunks(section, embedder)
        ]
    raise ValueError(f"Unsupported chunking variant: {variant}")


@dataclass
class LabIndex:
    search: SearchService
    documents: dict[UUID, str]
    chunks: dict[UUID, DocumentChunk]
    indexed_seconds: float

    @property
    def filters(self) -> SearchFilters:
        return SearchFilters(document_ids=list(self.documents))


@contextmanager
def indexed_lab(
    pilot: Pilot, variant: str, embedder: MiniLMEmbedder
) -> Iterator[LabIndex]:
    db = make_url(
        os.getenv(
            "RAG_EVAL_DATABASE_URL",
            "postgresql+psycopg://eda_rag:eda_rag_local@127.0.0.1:5413/eda_rag",
        )
    )
    vector_url = urlsplit(os.getenv("RAG_EVAL_QDRANT_URL", "http://127.0.0.1:6313"))
    if (
        db.host != "127.0.0.1"
        or db.port not in {5413, 5415}
        or not (db.database or "").startswith("eda_")
        or vector_url.scheme != "http"
        or vector_url.hostname != "127.0.0.1"
        or vector_url.port not in {6313, 6315}
        or vector_url.netloc != f"127.0.0.1:{vector_url.port}"
        or vector_url.path not in {"", "/"}
        or vector_url.query
        or vector_url.fragment
    ):
        raise ValueError("Evaluation requires the RAG or Integration loopback fixtures")

    engine = create_engine(db)
    client = QdrantClient(url=vector_url.geturl(), timeout=5, check_compatibility=False)
    vectors = QdrantVectorStore(client, embedder.model_revision, embedder.dimensions)
    try:
        with Session(engine) as session:
            documents, chunks = {}, {}
            start = perf_counter()
            try:
                for original in pilot.documents:
                    document_id = uuid5(
                        NAMESPACE_URL, f"{pilot.version}/{variant}/{original.id}"
                    )
                    source = "\n\n".join(
                        section.text for section in original.sections
                    ).encode("utf-8")
                    doc = Document(
                        id=document_id,
                        filename=original.filename,
                        media_type="text/plain",
                        size_bytes=len(source),
                        file_hash=sha256(source).hexdigest(),
                        storage_path=document_id.hex,
                        status=DocumentStatus.READY,
                    )
                    session.add(doc)
                    session.flush()
                    documents[document_id] = original.id
                    batch = []
                    for index, section in enumerate(
                        chunk_document(source, variant, embedder)
                    ):
                        chunk_id = uuid5(document_id, f"chunk:{index}")
                        chunk = DocumentChunk(
                            id=chunk_id,
                            document_id=document_id,
                            chunk_index=index,
                            content=section.text,
                            page_number=section.page_number,
                            locator=section.locator,
                            vector_id=chunk_id,
                            embedding_version=embedder.model_revision,
                        )
                        batch.append(chunk)
                        chunks[chunk_id] = chunk
                    session.add_all(batch)
                    session.flush()
                    vectors.replace(document_id, vector_points(doc, batch, embedder))
                yield LabIndex(
                    SearchService(
                        DocumentRepository(session), lambda: embedder, lambda: vectors
                    ),
                    documents,
                    chunks,
                    perf_counter() - start,
                )
            finally:
                # Flushes are private to this session. Qdrant cleanup only touches these fixture IDs.
                for document_id in documents:
                    vectors.delete_document(document_id)
                session.rollback()
    finally:
        client.close()
        engine.dispose()
