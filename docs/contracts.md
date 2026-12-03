# Shared interfaces and API contracts

These definitions guide P0–P2 implementation. Each task adds concrete Pydantic schemas, OpenAPI and consumer tests for the routes it implements. AGENTS.md §§6–8 define the required fields, lifecycle and AI behavior.

## In-process boundaries

| Provider → consumer | Interface and invariants |
|---|---|
| Backend → Search & RAG | READY chunk lookup accepts candidate chunk UUIDs and shared filters and returns authoritative document and chunk records with text and source locators. Missing, deleted or non-READY candidates are excluded before ranking or citation. BM25 reads the same READY corpus. Backend owns metadata. Search & RAG owns scoring. |
| Search & RAG → Backend | The embedding adapter encodes an ordered batch of texts into one normalized vector per input and reports model revision and dimensions. Backend stores vectors under stable chunk UUIDs via Qdrant. A mismatch in model revision or dimension requires a compatible reindex or collection. |
| ML → Backend | The classifier takes normalized document text and returns category ID (0–5 in the fixed label order), display label, confidence with documented semantics and artifact version. The adapter owns artifact loading and deterministic text length policy. The API owns validation and persistence. |
| Search & RAG → API and eval | Retrieval takes a query, method, top-k and shared filters. It returns ordered hits with UUIDs, excerpts, locators, score and rank. Generation takes a question and bounded retrieved evidence with source IDs. The service validates citations and returns a grounded answer or abstention. Provider failure is distinguishable from insufficient evidence. |
| API → Frontend | The client consumes typed JSON or multipart HTTP via FastAPI. It displays API-supplied labels, scores, citations, status and errors. It never writes directly to a database or implements retrieval or generation. |

Use UUID strings at serialization boundaries, UTC ISO 8601 timestamps across HTTP, and a nullable locator with a positive, one-based PDF page number or a DOCX/TXT paragraph or section reference. Page numbers are omitted when unavailable. Use dependency injection for external adapters. Ordinary unit tests use deterministic fakes. Public response models and serialized fields remain stable through compatible changes.

`GenerationProvider.generate(prompt, *, system_prompt=None)` returns complete text for an already-bounded prompt. `GenerationUnavailable` means a transport or upstream HTTP failure. `InvalidGenerationResponse` means the provider returned unusable or incomplete output. `OllamaGenerator` accepts a loopback HTTP URL with an explicit port and configurable model, context tokens, output tokens, temperature and socket timeout.

`MiniLMEmbedder.encode(texts)` returns normalized 384-dimensional vectors in input order. The pinned model is `sentence-transformers/all-MiniLM-L6-v2` at `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The adapter exposes untruncated source offsets and a 256-token limit that includes two special tokens. Over-budget or tokenless batch items raise `EmbeddingInputError` before inference. Model availability and compatibility failures raise `EmbeddingUnavailable`.

`DocumentRepository.ready_chunks(chunk_ids=None, *, document_ids=None, category=None, embedding_version=None)` returns authoritative document and chunk pairs ordered by document ID and chunk index. It requires `READY`, matching chunk and vector IDs, and a stored embedding revision. Retrieval applies candidate ranking separately. Dense retrieval uses the same revision to filter the Qdrant `document_embeddings` collection and the PostgreSQL lookup.

`ArtifactClassifier.load(path)` loads a trusted local classifier artifact for reuse. `classify(text)` returns `category_id`, the display `category`, `confidence` and `model_version`. `InvalidClassifierInput` identifies empty normalized text, and `ClassifierUnavailable` identifies artifact or scoring failure. The validation-selected `distilbert-739f713f69deadb7` exposes uncalibrated softmax confidence. The [frozen selection](../experiments/classification/selection_v1.json) records its inference file hashes, and the [experiment instructions](../experiments/classification/README.md) record its artifact acquisition and reproduction.

## HTTP surface

All domain routes are under `/api/v1`. `GET /health` returns `200 {"status":"ok"}` and makes no database, model or vector-service calls. `GET /ready` checks the configured PostgreSQL connection. It returns `200 {"status":"ok"}` when the check succeeds and `503 {"status":"unavailable"}` when configuration or connectivity prevents it.

| Route | Request and successful result | Delivery |
|---|---|---|
| `POST /documents` | Multipart `file`. Returns `201` with `READY` metadata after indexing or `FAILED` metadata after deterministic preprocessing failure. Corrupt, encrypted and textless uploads return `422`. Unavailable indexing returns `503` and persists retry state. | P0 |
| `GET /documents`, `GET /documents/{id}` | Returns `{items, offset, limit, total}` with optional `status` and `category` filters, or a single document with processing status. Responses omit the storage path and hash. Classification populates category in P1. | P0/P1 |
| `DELETE /documents/{id}` | Persists `DELETING` before vector, file and database cleanup. Returns `204` once cleanup succeeds. A failed attempt can be retried. | P0 |
| `POST /documents/{id}/reindex` | Checks the stored source hash and idempotently rebuilds chunks and vectors. Returns `200` with resulting metadata or `409` while deletion is in progress. `503` indicates unavailable indexing. | P0 |
| `POST /search` | Accepts `query`, `method` (`bm25`, `semantic` or `hybrid`), `top_k` (1–50) and optional `filters` by `document_ids` and `category`. Hybrid accepts `rerank: true`. Returns `{hits}` with document and chunk UUIDs, rank, score, method, authoritative excerpt and locator. Locator fields are `page_number` and `reference`. A fallback adds a `fallback` field. | P0/P1/P2 |
| `POST /chat` | Accepts `question` and optional search `filters`. Two or three separately phrased questions ending in question marks are retrieved and answered individually. The response joins verified excerpts and abstains if any part lacks evidence. For history, set `create_conversation: true` or provide `conversation_id`. The response includes `answer`, `citations`, `abstained`, `latency_ms` and nullable `conversation_id`. A citation records document and chunk UUIDs, filename, locator and a verified verbatim excerpt. Insufficient evidence returns `200` with an empty citation list. An unknown conversation returns `404`, conflicting history options return `422`, and unavailable generation returns `503`. | P0/P1/P2 |
| `POST /classify` | Accepts `text` up to 32,768 characters. Returns `category_id`, `category`, `confidence` and `model_version`. An unconfigured or unavailable classifier returns `503`. | P1 |
| `GET /conversations`, `GET /conversations/{id}` | Returns `{items, offset, limit, total}` or a conversation with ordered user and assistant messages. Assistant messages save citations and latency. Conversations retain independent histories for display. Generation uses the current question and retrieved evidence. | P1 |
| `POST /summarize` | Accepts `document_id` and returns `summary`, `citations`, `abstained` and `latency_ms`. It selects up to one verified source sentence per locator from the first three locators among eight READY chunks for the requested document. Missing documents return `404`, invalid input returns `422`, provider failure returns `503`, and unavailable evidence returns `200` with an empty citation list. | P2 |
| `GET /metrics` | Read-only. Returns current PostgreSQL `operational.documents_total` and `operational.documents_ready` plus frozen `experiments.held_out_cases`, `retrieval` and `generation` aggregates. Retrieval reports per-method Recall@5, MRR@5 and P95 milliseconds for CH-02. Generation reports baseline QA completed/total cases, mean literal citation support and P95 milliseconds. Reports are from the synthetic held-out pilot. Missing configuration, reports or database connectivity return a sanitized `503`. | P2 |

Use `404` for missing entities, `409` for conflicts such as duplicate hashes, `413` for oversized uploads, `415` for unsupported media, `422` for invalid requests and `503` for unavailable dependencies or models. Keep error details sanitized and stable for the client. Bound pagination, top-k, lengths and timeouts. Record concrete schema and error examples in OpenAPI when each endpoint is built.

Document upload applies the configured per-file limit and a total request limit of that value plus 64 KiB for multipart framing. The total limit applies to both declared and streamed body sizes.

Set `CLASSIFIER_ARTIFACT_DIR` to the verified, trusted local classifier directory. With classification configured, indexing persists the category, confidence and classifier version before publishing `READY`, and writes the category into the Qdrant payload. An unavailable configured classifier returns a sanitized `503` and leaves a retryable document. With the setting unset, ordinary upload and reindex continue and existing classification is preserved.

Hybrid search uses reciprocal rank fusion. Successful reranking uses cross-encoder logits. BM25, cosine, fusion and reranking scores use different scales. A missing reranker returns fused hits with `fallback: "reranker_unavailable"`. An unavailable dense branch returns available BM25 hits with `fallback: "dense_unavailable"`, or `503` if no lexical hits are available. Standalone semantic search still returns `503` when its required service is unavailable.

PDF extraction uses an isolated process with a 30-second deadline, a 1,000-page limit and a 2,000,000-character extraction limit. These limits return sanitized `422` errors before persistence. Native peak memory has no separate cap.

Consumer tests validate fields rather than coupling to implementation classes. A breaking schema, locator, scoring or artifact change requires a coordinated change owned by Integration and reviewed by the provider and affected consumers before merging.
