# AI Enterprise Document Assistant

A local portfolio application for finding answers across English policy documents and verifying them against the source. It ingests PDF, DOCX and TXT, classifies documents into six categories, exposes lexical and semantic search, and returns cited answers and extractive summaries. Streamlit calls FastAPI, which uses PostgreSQL, Qdrant and local Ollama. The repository includes the synthetic datasets, training code and evaluation reports used to measure the system.

## Run locally

1. Install Docker with Linux containers and Docker Compose v2 or later. For host-side tests and training, use Python 3.11 and uv.
2. Place the checksum-matched classifier under `artifacts/models/distilbert-lr5e5` or set a different trusted local directory in the ignored Compose environment file. The training instructions reproduce it from the frozen corpus and pinned DistilBERT revision. [Classifier reproduction](experiments/classification/README.md)
3. Follow the Compose guide to generate a local database password, build the pinned images, provision MiniLM, the cross-encoder and Ollama, and migrate PostgreSQL. [Deployment and local CI](docs/deployment.md)
4. Open Streamlit at `http://127.0.0.1:8501` and FastAPI’s interactive OpenAPI at `http://127.0.0.1:8000/docs` with the default ports. The API also serves `/health`, `/ready` and `/openapi.json`. [API contracts](docs/contracts.md)

In **Documents**, upload a fictional TXT containing “Travel expense reports must be submitted within 14 calendar days of the return date.” In **Search**, retrieve the passage using BM25, dense, hybrid or hybrid with reranking. In **Chat**, ask when the reports are due and inspect the quoted excerpt and paragraph locator. The **Classify** tab shows the predicted category, confidence and model version. The **Metrics** tab shows current document counts and a separate frozen evaluation on the synthetic pilot. The document detail view offers summarization and deletion.

See the [four-minute demo](docs/demo.md) and [local v1.0.0 checklist](docs/release-checklist.md).

## Code and verification

| Area | Location |
|---|---|
| FastAPI routes, services, persistence and inference adapters | [`app/`](app/) and [API contracts](docs/contracts.md) |
| Streamlit UI and HTTP client | [`frontend/`](frontend/) |
| Schema and Alembic migrations | [`migrations/`](migrations/) |
| Classifier dataset, training and evaluation | [`ml/`](ml/), [dataset card](docs/dataset-card.md), [model card](docs/model-card.md) |
| Retrieval, RAG and context comparisons | [experiment report](docs/experiment-report.md), [RAG reproduction](experiments/rag/README.md) |
| Runtime boundaries and design decisions | [architecture](docs/architecture.md) |
| Verification and status | [test results](docs/test-results.md), [progress](docs/PROGRESS.md), [worktree runbook](docs/WORKFLOW.md) |

```powershell
uv sync --locked
uv lock --check
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked --group ml pytest -q tests/unit
```

The full local gate uses migrated test databases, Qdrant and pinned real models. The [test report](docs/test-results.md) gives the opt-ins, browser command and coverage scope. The [deployment guide](docs/deployment.md) gives the Linux CI-equivalent commands.

## Limits

- This is a loopback-only demo for trusted local use. The app has no authentication or tenant isolation. The evaluated data are synthetic English text and the classifier confidence is uncalibrated. [Model card](docs/model-card.md)
- PDF input must have extractable text. The app enforces upload and extraction bounds. OCR, cloud deployment, background workers and production hardening are deferred. [API contracts](docs/contracts.md)
- Chat and summaries select excerpts from bounded evidence. Summaries use a small source window, and saved history is for transcript display. Literal citation support measures whether the quote exists in the source. A complete answer also needs all relevant facts. [Architecture](docs/architecture.md), [experiment report](docs/experiment-report.md)
- The verified Linux Compose smoke ran on one workstation. Corpus scale, multilingual input and remote CI have no release verification. [Progress](docs/PROGRESS.md)
