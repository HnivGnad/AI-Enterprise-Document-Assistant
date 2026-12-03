# AI Enterprise Document Assistant

A local portfolio project for ingesting and classifying enterprise documents, searching their contents, and answering questions with source citations. The planned application is a modular Python monolith with a FastAPI service and a Streamlit client. See [AGENTS.md](AGENTS.md) for the architecture, scope and acceptance criteria. The foundation currently exposes a liveness endpoint.

## Run the foundation

Use Python 3.11 and uv. From your own worktree, run:

```powershell
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, run `Invoke-RestMethod http://127.0.0.1:8000/health`. Expect `{"status":"ok"}`. OpenAPI is available at `/openapi.json`. For parallel workers, use the ports in the [worker runbook](docs/WORKFLOW.md).

## Development

- [Run the local Docker demo and CI checks](docs/deployment.md)
- [Worker launch commands, ownership and integration workflow](docs/WORKFLOW.md)
- [Shared interfaces and API contracts](docs/contracts.md)
- [Integrated project progress](docs/PROGRESS.md)
