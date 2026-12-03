# Architecture

Streamlit is an HTTP client for a modular FastAPI application. The application owns document lifecycle, ranking, classification, cited generation and optional conversation persistence. Training and offline evaluation run separately from the application process.

```mermaid
flowchart LR
    Browser --> Streamlit
    Streamlit --> API[FastAPI]
    API --> Docs[Document lifecycle]
    API --> Search[Search]
    API --> QA[Chat and summaries]
    API --> Classifier[DistilBERT classifier]
    API --> Metrics[Metrics and history]
    Docs --> Source[(Source files)]
    Docs --> PG[(PostgreSQL)]
    Docs --> Model[MiniLM]
    Docs --> Classifier
    Docs --> Qdrant[(Qdrant)]
    Search --> Model
    Search --> PG
    Search --> Qdrant
    Search --> Reranker[Optional cross-encoder]
    QA --> Search
    QA --> Ollama[Local Ollama]
    QA --> PG
    Metrics --> PG
    Metrics --> Reports[Frozen experiment reports]
    Training[Offline PyTorch training] --> Artifact[Versioned local artifact]
    Artifact --> Classifier
```

## Request paths

- **Index.** The API validates size, media type, parseability and file hash. It stores source bytes under a generated ID. Normalized text is chunked on source boundaries with a versioned embedding model. PostgreSQL records document status, chunks, locators and classifier metadata. Qdrant stores normalized MiniLM vectors and filter payloads under stable chunk IDs. Only a fully indexed document becomes `READY`.
- **Search.** BM25 uses the current READY corpus. Semantic candidates come from Qdrant and are checked against READY rows in PostgreSQL, which supplies the final text and locators. Hybrid uses reciprocal rank fusion. The cross-encoder optionally reorders the top candidates using its own logits. The response exposes fallbacks and keeps each method’s score scale visible. [Readiness and deletion decision](adr/0001-authoritative-ready-index.md)
- **Answer.** Chat selects a bounded set of candidate spans and asks Ollama to choose source IDs. The API checks that selected evidence still belongs to a READY chunk and returns verified source text with document and chunk IDs. Insufficient evidence triggers abstention. Provider failure returns a separate 503. Summaries use up to one verified sentence per locator from the first three locators among eight READY chunks. Chat can persist a transcript with cited excerpts. Generation uses the current question and current evidence.
- **Measure.** Metrics joins live PostgreSQL document counts with a small projection of frozen held-out retrieval and QA aggregates. The response exposes no raw questions, passages, paths or document identifiers. [API contracts](contracts.md)

## Runtime and limits

In Compose, Alembic upgrades PostgreSQL before the non-root API starts. The API shares the Ollama service’s network namespace to use its private loopback endpoint. Streamlit reaches the API on the project network. Only Streamlit and FastAPI publish host ports, both on IPv4 loopback. The project uses separate volumes for database, index, model cache and source storage. The classifier and API model cache are mounted read-only. The startup preflight checks model revisions and classifier file digests. `/ready` checks PostgreSQL connectivity. Inference, indexing and citations are exercised by the separate smoke. [Deployment](deployment.md), [test report](test-results.md)

The app assumes one trusted local operator and English text. Documents are treated as data and prompt input is bounded. The instruction-handling checks cover a small set of synthetic cases. There is no authentication, tenant isolation or operational recovery SLA. Saved citations can preserve evidence in a transcript after the original is removed from retrieval. No OCR is available for scanned pages. Large-corpus behavior and cold-start timing have limited measurement. [Experiment report](experiment-report.md)
