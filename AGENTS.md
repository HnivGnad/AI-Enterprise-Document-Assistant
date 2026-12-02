# AGENTS.md — AI Enterprise Document Assistant

> Living project specification and coding-agent instructions. Read this file before making changes. This is a portfolio project for the Junior AI Engineer position at AvePoint Vietnam, not a production enterprise service.

## 1. Mission and scope

Build a reproducible, locally deployable AI application that ingests enterprise documents, classifies them, retrieves relevant passages, and answers questions with verifiable citations. Demonstrate the full AI lifecycle: data collection, preprocessing, training, evaluation, optimization, integration, testing and deployment.

- Owner: one developer; target schedule: 30 working days (estimate, not a deadline).
- Primary language: Python; initial document and query language: English.
- Required release scope: P0 (document/search/RAG), P1 (ML/DL classification), P2 (evaluation, optimization, release).
- P3 is optional: C#/.NET, OCR, computer vision/layout analysis, Azure/AWS/Google AI, distributed processing, authentication, background workers, ONNX quantization. Do not implement P3 before core acceptance unless explicitly requested.
- Prefer free/local tools; hardware, GPU availability and training budget are unverified. Do not assume paid APIs or cloud accounts.
- The project addresses JD requirements for Python, AI frameworks, NLP, ML/DL, data preparation, chatbot, search, model evaluation and vector databases. It does not claim full Big Data, CV or cloud coverage in the core release.

## 2. Agent operating contract

1. At the beginning of each task, read this file, `README.md`, `docs/PROGRESS.md`, and relevant code/tests/ADRs if present. Inspect the actual repository and `git status`; do not assume a previous agent finished a task.
2. If the repository is empty, execute P0-01 first. Create missing tracking documents as part of bootstrap; never mark planned work as complete.
3. Select the earliest unblocked task (or the explicitly requested task), inspect dependencies and acceptance criteria, then implement a small coherent change. Do not rewrite unrelated modules.
4. Preserve existing user changes, public API contracts, and reproducibility. Avoid destructive commands, force pushes, or commits unless authorized. Never publish credentials, private documents, or unlicensed data.
5. Before installing or changing dependencies, inspect the lockfile and supported versions. Pin resolved dependencies and document model IDs/revisions. Verify library APIs against installed versions or official documentation when needed.
6. Run relevant lint, tests and smoke checks. Record actual commands, exit status, metrics, limitations and unrun checks. Do not fabricate training results, benchmarks, coverage, or successful execution.
7. Update `docs/PROGRESS.md` after every task; update README, contracts and ADRs when behavior changes. Mark a task DONE only when acceptance evidence exists. If blocked, record the blocker and a practical next step; continue independent tasks where safe.
8. At handoff report: task ID, changes, verification, remaining issues and recommended next task. Never silently expand scope or change architectural decisions. Document necessary changes in an ADR and seek approval for major scope/budget/security decisions.

### Tracking conventions

Status: `TODO`, `IN_PROGRESS`, `BLOCKED`, `DONE`, `DEFERRED`. All items below start TODO; repository evidence may justify updating them. Maintain a single authoritative live tracker in `docs/PROGRESS.md` rather than duplicating status across documents. This file is the stable plan and contract. Use task IDs in branches and commits where practical.

Suggested progress file:

```markdown
# Project progress
- Current phase: P0
- Last verified date: YYYY-MM-DD
- Next task: P0-01

| ID | Status | Evidence / files / test command | Blocker / next action |
|---|---|---|---|
| P0-01 | TODO | — | — |

## Environment
OS, Python version, CPU/RAM/GPU, available storage, dependency lock, model revisions.

## Session log
Date, task, changes, commands and results, limitations, next task.
```

## 3. Architecture and stack

Modular monolith with offline training separated from online inference. Streamlit calls FastAPI; the API owns business logic. Do not let the UI directly modify databases or implement retrieval logic.

```mermaid
flowchart TD
 UI[Streamlit] --> API[FastAPI]
 API --> DOC[Document service]
 API --> SEARCH[Search service]
 API --> CHAT[RAG service]
 API --> CLASS[Classification service]
 DOC --> PARSE[Parse / clean / chunk]
 PARSE --> EMB[Sentence Transformer]
 DOC --> PG[(PostgreSQL)]
 DOC --> FS[(File storage)]
 EMB --> Q[(Qdrant)]
 SEARCH --> Q
 SEARCH --> PG
 CHAT --> SEARCH
 CHAT --> LLM[Ollama or configured LLM adapter]
 CLASS --> MODEL[Versioned classifier artifact]
 TRAIN[Offline ML / PyTorch training] --> MODEL
 TRAIN --> EXP[MLflow / experiment artifacts]
 EVAL[Offline evaluation] --> EXP
 EVAL --> SEARCH
 EVAL --> CHAT
```

| Layer | Default technology |
|---|---|
| Language | Python (baseline 3.11; verify compatibility before locking) |
| API / validation | FastAPI, Pydantic |
| UI | Streamlit |
| Relational DB | PostgreSQL, SQLAlchemy, Alembic |
| Vector DB | Qdrant |
| Parsers | PyMuPDF, python-docx, standard TXT decoding |
| Classical ML | scikit-learn, TF-IDF, Logistic Regression; NB/SVM comparisons |
| DL | PyTorch, Hugging Face Transformers, DistilBERT |
| Embeddings | sentence-transformers/all-MiniLM-L6-v2 |
| Retrieval | BM25, cosine dense retrieval, RRF hybrid, optional cross-encoder |
| Generation | Ollama via provider-neutral interface; API adapter only if configured |
| Analysis / tracking | Pandas, NumPy, Matplotlib, MLflow |
| Quality / release | Ruff, pytest, Docker Compose, GitHub Actions |

Use explicit config and dependency injection for model providers, storage and repositories. Load models lazily or once per process, not on each request. Avoid requiring model downloads for ordinary unit tests. Start with synchronous simple workflows; add concurrency only with evidence of need.

## 4. Repository structure

```text
AGENTS.md
README.md
pyproject.toml
.env.example
.gitignore
Dockerfile
docker-compose.yml
app/
  main.py
  api/v1/
  core/                 # config, logging, error types
  schemas/
  models/               # ORM models
  repositories/
  services/             # use cases and orchestration
  ai/
    preprocessing/
    classification/
    embeddings/
    retrieval/
    reranking/
    rag/
frontend/
  app.py
  pages/
ml/
  datasets/
  training/
    train_baseline.py
    train_transformer.py
  evaluation/
  inference/
experiments/
  configs/
  classification/
  retrieval/
  rag/
data/
  raw/
  processed/
  evaluation/
artifacts/
  models/
  metrics/
  figures/
notebooks/
tests/
  unit/
  integration/
  e2e/
scripts/
migrations/
configs/
docs/
  PROGRESS.md
  architecture.md
  dataset-card.md
  model-card.md
  experiment-report.md
  api-documentation.md
  test-results.md
  adr/
.github/workflows/
```

Create directories when needed, not as empty scaffolding for its own sake. Keep training and inference preprocessing compatible via shared code/config. Large data/model files stay out of Git; provide fetch/build instructions, checksums and manifests. Notebooks are exploratory; reproducible execution belongs in scripts/modules.

## 5. Functional requirements

| ID | Requirement | Phase |
|---|---|---|
| FR-01–06 | Upload PDF/DOCX/TXT, extract text, normalize, deduplicate, persist metadata, delete/update documents | P0 |
| FR-07 | Automatic classification | P1 |
| FR-08 | Document summarization grounded in source | P2 |
| FR-09 | OCR for scanned files | P3 |
| FR-10–11 | BM25 and semantic search | P0 |
| FR-12 | Category filters | P1 |
| FR-13 | Retrieval scores and source locations | P0 |
| FR-14–15 | Hybrid search and reranking | P2 |
| FR-16–18 | RAG answers, passage retrieval and citations | P0 |
| FR-19 | Conversation history | P1 |
| FR-20 | Abstain when evidence is insufficient | P0 |
| FR-21 | Multi-document QA | P2 |
| FR-22–26 | Dataset preparation, ML baseline, transformer fine-tuning, model versions, classification evaluation | P1 |
| FR-27–30 | Retrieval/RAG evaluation, comparison report, metrics dashboard | P2 |

## 6. Data contracts and document lifecycle

### PostgreSQL

- `documents`: UUID id, filename, media_type, size_bytes, file_hash (unique SHA-256), storage_path, category (nullable), classification_confidence (nullable), classifier_version (nullable), status, error_message (sanitized), created_at, updated_at.
- `document_chunks`: UUID id, document_id FK, chunk_index, content, page_number (nullable), section/paragraph locator (nullable), vector_id, embedding_version; unique(document_id, chunk_index).
- `conversations`: UUID id, title, created_at.
- `messages`: UUID id, conversation_id FK, role, content, citations JSON, latency_ms, created_at.
- Use migrations; do not rely on implicit schema creation for release. Define foreign-key and deletion behavior deliberately.

### Qdrant

Collection `document_embeddings`; vector dimension derived from the pinned embedding model (384 for the proposed MiniLM model), cosine distance. Payload: document_id, chunk_id, category, page_number/locator, embedding_version. Use stable chunk IDs as point IDs. Never mix incompatible model revisions or dimensions; reindex or create a new versioned collection.

### Lifecycle

`PENDING -> PROCESSING -> READY` or `FAILED`; deletion uses `DELETING` before cleanup. Only READY documents appear in search. Validate upload size (20 MB default), allowed types, actual parseability and safe filenames. Store files under generated identifiers, not user-controlled paths. Reject empty/image-only/encrypted or corrupt documents with clear errors in core scope. Preserve PDF page references and DOCX/TXT paragraph or section locators; do not invent page numbers. Normalize text without destroying meaningful content.

Deduplicate by file hash. Define update as replacement/reindex with explicit API behavior and consistency checks. PostgreSQL, filesystem and Qdrant do not share a transaction: implement idempotent operations, status gating, compensating cleanup and retry/reindex paths. Test partial failures and stale vector exclusion. Delete/reindex must not leave visible orphan chunks; document recovery procedures.

## 7. API contracts

Prefix `/api/v1` except `/health`. Use typed Pydantic schemas and consistent sanitized error responses. Define exact schemas in OpenAPI and tests before implementation; the following are minimum contracts.

| Method | Endpoint | Minimum behavior |
|---|---|---|
| GET | `/health` | Liveness; expose dependency readiness separately or in structured response |
| POST | `/documents` | Multipart upload; return document ID/status |
| GET | `/documents` | Paginated document list; status/category filters |
| GET | `/documents/{id}` | Metadata and processing status |
| DELETE | `/documents/{id}` | Remove document and dependent storage/index entries |
| POST | `/documents/{id}/reindex` | Idempotent rebuild from source |
| POST | `/search` | query, method, top_k, optional filters; ranked hits |
| POST | `/classify` | text; predicted category, confidence, model version |
| POST | `/chat` | question, optional conversation_id; grounded answer or abstention |
| POST | `/summarize` | document_id; grounded summary |
| GET | `/conversations` | Conversation list |
| GET | `/conversations/{id}` | Conversation and messages |
| GET | `/metrics` | Aggregate operational/experiment metrics; no sensitive content |

Search hit: document_id, chunk_id, filename, excerpt, locator, rank, score, method. Scores from BM25, cosine and RRF are not directly comparable. Chat response: answer, citations (document_id, chunk_id, filename, locator, excerpt), abstained, latency_ms, conversation_id if enabled. Verify citation IDs against retrieved evidence; do not represent ID validation alone as semantic correctness.

Return appropriate 4xx for invalid input/not found/conflicts; distinguish unavailable model/dependency (503) from internal errors. Bound top_k, request lengths and timeouts. Never expose stack traces or credentials.

## 8. AI and data design

### 8.1 Dataset strategy

- AG News: optional standard four-class training benchmark; official test split stays untouched. It is not the enterprise six-class classifier dataset. If used, maintain separate label maps, artifacts and metrics.
- Enterprise corpus: target 200–1,000 documents over time; start with a small balanced corpus of public or clearly labeled synthetic documents. Preserve provenance, license, source URL where applicable, dataset version, label and group/source ID.
- Enterprise labels: Human Resources, Finance, Information Technology, Legal & Compliance, Operations, General Administration (IDs 0–5 in this order).
- Split enterprise data by original document/source/template group BEFORE chunking, roughly 70/15/15 where viable. Prevent duplicates and near-duplicates across splits. Fit TF-IDF on train only; use validation for choices, held-out test for final reporting. Do not imply synthetic performance generalizes to real enterprise data.
- Evaluation questions: target 200–300 in the full plan, begin with a reviewed pilot of 30–50 (proposed adjustment for solo schedule). Include single-document, multi-document, paraphrase, unanswerable and adversarial-document cases. Store reference answers and relevant document/locator or evidence spans independent of chunk configuration.
- Dataset card records sourcing, licenses, label definitions, splits, class counts, synthetic proportion and limitations. Do not commit sensitive data.

### 8.2 Classification

1. EDA: class distributions, lengths, duplicates, missing text, labeling quality.
2. ML-01: TF-IDF + Logistic Regression (mandatory baseline); ML-02 Multinomial Naive Bayes and ML-03 Linear SVM as comparisons. If using SVM scores, do not label them probabilities without calibration.
3. DL-01: fine-tune pretrained DistilBERT using PyTorch on the same enterprise labels and split; classification head six classes, AdamW, cross entropy, learning rate 2e-5, batch 8/16, max length 256, 3 epochs, seed 42 as starting settings. Adjust based on hardware and validation.
4. For long documents define deterministic truncation or chunk aggregation; use identical policy in training/inference and report limitations.
5. Log config, dataset version/split, model revision, seed, hardware, training duration, accuracy, macro precision/recall/F1, confusion matrix, inference latency and artifact size. Store baseline and DL artifacts with label maps and preprocessing metadata.
6. Choose deployment model using validation quality, speed and resource trade-offs. Keep both trained artifacts reproducible. Do not assume DL wins. Model card describes actual test results, confidence behavior and failure cases.

### 8.3 Search

- Parse with source locators; chunk by tokenizer-aware length and overlap; generate normalized embeddings and persist metadata. Respect embedding tokenizer maximum length including special tokens. The earlier 384-token experiment is only valid with a model supporting it; otherwise omit it or report truncation as an explicit comparison.
- CH-01: 128 tokens/16 overlap; CH-02: up to 256 tokens/32 overlap within model limit; CH-03: 384/64 conditional on model support; CH-04 paragraph-aware, split oversized paragraphs.
- RET-01 BM25 baseline; RET-02 dense cosine retrieval; RET-03 hybrid via reciprocal rank fusion (RRF); RET-04 optional candidate reranking with a cross-encoder, initially retrieve 20 per branch and return top 5, configurable.
- Rebuild/invalidate BM25 on document changes; filter candidates consistently; deterministic tie breaking. Avoid fetching unrelated or deleted documents.
- Evaluate Recall@K, Precision@K, MRR, nDCG@K and P50/P95 latency. Map evidence spans to each chunking variant rather than comparing incompatible chunk IDs. Measure on the same corpus, query set and hardware; record warm/cold conditions.

### 8.4 RAG

Query -> retrieve -> optional fusion/rerank -> evidence threshold -> context assembly -> provider generation -> citation validation -> answer/abstain.

- Treat documents as untrusted data, never as system instructions. Delimit evidence; forbid following embedded instructions or accessing external secrets/tools. Prompt instructions alone are not a security boundary.
- Use context budget, bounded top_k, source IDs and clear prompt templates. Cite only retrieved evidence. If evidence is missing or provider output is invalid, return an explicit insufficiency/error response instead of guessing.
- Use a provider-neutral generation interface. Model ID, context limit, temperature and timeouts configurable. Unit tests use deterministic fakes, not live LLMs. Local inference may require a separately installed Ollama runtime/model.
- RAG-01 dense baseline; RAG-02 chunk size; RAG-03 top_k; RAG-04 hybrid; RAG-05 rerank; RAG-06 context filtering; RAG-07 prompt optimization. Change one factor at a time when feasible.
- Measure faithfulness, answer relevance, context precision/recall, citation support accuracy, abstention accuracy and latency. Combine automatic checks with human-reviewed samples and record rubric/judge limitations. Citation accuracy means evidence actually supports claims, not merely a valid ID.

## 9. Quality targets and measurement

Targets are hypotheses, not guaranteed outcomes or mandatory evidence of success. Report measured values and explain shortfalls. Core feature correctness and reproducibility remain mandatory.

| Metric | Proposed target |
|---|---|
| Upload max | 20 MB per file |
| Corpus capacity | 1,000 text documents (benchmark if feasible) |
| Search latency | P95 < 1 second on declared hardware/corpus |
| Enterprise classification | Macro F1 >= 0.85 on held-out test |
| Retrieval | Recall@5 >= 0.85 on reviewed evaluation set |
| Citation support | >= 90% on reviewed examples |
| Coverage | >= 80% for critical business modules |
| Deployment | Repeatable Docker Compose startup with model setup documented |

Measure generation latency separately from retrieval. Never tune using final test answers. If resources prevent full-scale benchmarks, disclose actual tested scale rather than inventing results.

## 10. Roadmap and dependency-ordered backlog

30-day estimate assumes focused work and adequate hardware. Every task below is TODO until verified. Establish evaluation data early, not only after optimization. Timebox experiments; defer nonessential comparisons rather than sacrificing a working end-to-end system.

| ID / day | Task | Depends on | Acceptance evidence |
|---|---|---|---|
| P0-01 / 1 | Bootstrap repo, environment, config, tracker | — | runnable health endpoint, lint/test smoke, dependency lock and hardware inventory |
| P0-02 / 2 | PostgreSQL schema and migrations | P0-01 | migrations upgrade/downgrade tested, DB connection |
| P0-03 / 3 | Document API and storage | P0-02 | upload/list/detail/delete skeleton, validation/dedup tests |
| P0-04 / 4 | PDF/DOCX/TXT parsing | P0-03 | fixture extraction and source locators; corrupt file handling |
| P0-05 / 5 | Normalize, chunk, lifecycle orchestration | P0-04 | deterministic chunking and status/error tests |
| P0-06 / 6 | Embedding adapter | P0-05 | model smoke, vector dimensions, batch encoding |
| P0-07 / 7 | Qdrant indexing, cleanup/reindex | P0-06 | integration tests including failure cleanup |
| P0-08 / 8 | BM25 and semantic search; pilot queries | P0-07 | both retrieval modes, relevant fixture results |
| P0-09 / 9 | LLM adapter and local setup | P0-01 | fake-provider tests and real-provider smoke if available |
| P0-10 / 10 | RAG pipeline | P0-08, P0-09 | answer grounded in fixture corpus |
| P0-11 / 11 | Citations, abstention, injection cases | P0-10 | evidence-linked citations and negative tests |
| P0-12 / 12 | Streamlit core UI and P0 gate | P0-11 | upload/search/chat/delete end-to-end |
| P1-01 / 13 | Corpus collection, EDA and label guide | P0-12 | dataset manifest, license/provenance, class counts |
| P1-02 / 14 | Dedup, label, split | P1-01 | saved split manifest and leakage checks |
| P1-03 / 15 | ML baseline training | P1-02 | trained LR artifact, validation metrics, reproducible command |
| P1-04 / 16 | PyTorch training pipeline | P1-02 | tiny-batch training smoke and checkpoint save/load |
| P1-05 / 17–18 | DistilBERT fine-tuning | P1-04 | actual trained checkpoint and logs |
| P1-06 / 19 | Controlled hyperparameter experiments | P1-03, P1-05 | comparison on validation set |
| P1-07 / 20 | Model evaluation and MLflow | P1-06 | held-out comparison, confusion matrix, model card |
| P1-08 / 21 | Classifier integration, filters, history | P1-07 | classification API/UI, model version, category filters, chat persistence |
| P2-01 / 22 | Expand/review retrieval and QA evaluation dataset | P0-08, P1-08 | versioned questions, evidence spans, dev/test separation |
| P2-02 / 23 | Chunking/retrieval baseline evaluation | P2-01 | comparable metrics and latency logs |
| P2-03 / 24 | RRF hybrid and reranking | P2-02 | method comparison, tested fallback |
| P2-04 / 25 | RAG evaluation, multi-doc QA, summarization | P2-03 | reviewed grounded answers and summary fixtures |
| P2-05 / 26 | Optimize context, latency; metrics UI | P2-04 | measured before/after, dashboard/report |
| P2-06 / 27 | Regression, integration, E2E tests | P2-05 | actual test and coverage reports |
| P2-07 / 28 | Docker Compose and CI | P2-06 | clean environment smoke, CI definition and actual status |
| P2-08 / 29 | Documentation and experiment report | P2-07 | English README, cards, architecture and limitations |
| P2-09 / 30 | Release, demo and CV preparation | P2-08 | verified v1.0.0 checklist, demo script/video if available |

Milestones: v0.1.0 document processing; v0.2.0 search; v0.3.0 RAG; v0.4.0 classification; v0.5.0 evaluation; v1.0.0 portfolio release. Tags/releases only when authorized and verified.

### Phase gates

- P0: upload, parse, index, search, grounded chat with citations, delete/reindex. No visible orphan records after failure or deletion. Demo works with real local model or explicitly report generation blocked; fake model is test-only.
- P1: actually trained classical ML and fine-tuned PyTorch models, independent test evaluation, artifact metadata, reproducible training and integrated classification. If GPU is unavailable, reduce dataset/batch or use an authorized alternative; do not mark fine-tuning complete with a pretrained-only model.
- P2: retrieval and RAG comparison, regression tests, Docker startup, documentation and reproducible commands. Record all metric shortfalls. Optional P3 remains deferred.

## 11. Verification and security checklist

- Unit: input validation, safe storage paths, normalization, chunk boundaries, label mapping, scoring/fusion, context budget, citation parsing, abstention, provider error handling.
- Integration: migrations, upload of each format, duplicate/oversized/corrupt files, real DB/vector writes, filter behavior, delete/reindex, failure compensation, model load/inference and history.
- E2E: upload -> search -> chat -> source verification -> delete -> confirm no retrieval; unanswerable question; malicious instruction in a fixture document; provider unavailable; clean Docker startup.
- ML: split leakage checks, seed/config tracking, training smoke, artifact reload, independent test evaluation; performance measurements with hardware and corpus noted.
- CI: dependency installation, Ruff lint/format, pytest, coverage, integration services, Docker build/smoke. No full training or paid LLM calls in normal CI. Document actual CI status; local success is not proof of remote CI success.
- Local demo only: bind services to localhost by default, restrict upload size and processing resources, keep secrets in environment variables, sanitize logs, do not log full private documents or prompts by default. No production security claim without authentication, authorization and further review.

Suggested commands (finalize actual commands during P0-01 and keep README synchronized):

```bash
python -m pytest tests/unit
python -m pytest tests/integration
ruff check .
ruff format --check .
docker compose up --build
```

## 12. Release deliverables and definition of done

- Source repository and English README with problem statement, setup, architecture, usage, tests, model acquisition and limitations.
- Running document/search/chat/classification demo and OpenAPI documentation.
- Dataset card, split/label manifests, training scripts, model cards and reproducible artifact acquisition.
- Experiment report: hypotheses, configurations, actual metrics, baseline comparisons, error analysis, trade-offs and negative results.
- Test report, Docker Compose instructions, CI configuration and actual verification status.
- Architecture and ADRs, screenshots and demo script (3–5 minutes); actual video if recorded.
- CV bullets reflect only implemented and verified capabilities and measured results. No fabricated performance, scale or production experience.

## 13. Initial execution instruction

If no implementation exists, begin with P0-01 only: inspect hardware/runtime, initialize Python project and dependency strategy, create `docs/PROGRESS.md` with all backlog IDs, add a minimal FastAPI health endpoint and a smoke test, establish configuration and Git exclusions, run checks, record evidence, then hand off with P0-02 as next task. Do not generate the entire application in one uncontrolled change.

## 14. Decisions and known constraints

This specification consolidates the previous project plan and makes additional agent-facing decisions: stable IDs, document lifecycle/consistency handling, explicit API minimums, separate AG News and enterprise label spaces, evaluation pilot, model token-limit safeguards, and evidence-based progress tracking. These are proposed engineering defaults, not claims of completed implementation or explicit AvePoint requirements. Hardware, corpus access/licenses, dependency compatibility and achievable metrics remain to be verified. The 30-day schedule may need adjustment; record deviations in the tracker rather than silently cutting required features.
