# Integration and QA

Initial queue state for this worktree.

- Next work. P0-01 establishes the baseline. Accept P0 worker handoffs as they arrive. P1-08 waits for integrated P1-07.
- Branch-local task evidence. No feature task started.

For each task, append a dated entry with status, dependencies, exact verification commands and exit codes, artifacts, blockers, and the next action. The commit containing the entry identifies the handoff.

## 2026-12-02 · P0-02 and P0-09 verification preparation

- Integrated prerequisite P0-01 is DONE. Backend has first access to `pyproject.toml`, `uv.lock`, and `.env.example`. The two worker branches were at foundation `e457f05966942e4777b217ae442849644f98c357` during preparation.
- `docker version` reported Docker Desktop 4.93.0 and Engine 29.8.1 on `desktop-linux`. Started `eda-integration-postgres` from cached `postgres:17-alpine` with `docker run --detach --pull never --name eda-integration-postgres --label com.openai.eda.role=integration --publish 127.0.0.1:5415:5432` and local test database settings (exit 0). `docker exec eda-integration-postgres pg_isready -U eda -d eda` and `docker exec eda-integration-postgres psql -U eda -d eda -Atc 'SHOW server_version'` both exited 0 and reported readiness and PostgreSQL 17.12. A TCP client connected to `127.0.0.1:5415` successfully.
- `uv sync --locked --offline` exited 1 because the pinned Ruff wheel was absent from the cache. `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest -q` then exited 0. Pytest reported 1 pass. `.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8015` served `/health` and `/openapi.json`. `Invoke-RestMethod` confirmed `{"status":"ok"}` and the health route's OpenAPI 200 response. The smoke check exited 0 and stopped its Uvicorn process.
- `Invoke-RestMethod -TimeoutSec 3 http://127.0.0.1:11434/api/tags` failed with connection refused. No Ollama executable was on PATH or at the default per-user install path. Real provider generation awaits a local runtime and model. Migration acceptance awaits the Backend handoff. Inspect the exact committed worker logs and test the handoffs in dependency order as they arrive.

## P0-02 · 2026-12-02 · DONE

- Reviewed Backend handoff `b9f9813c4f3d8f8ef646d0f4105b4ac6ec3959d7`, the sole incoming commit from P0-01. Checked the worker log, changed paths, ORM and migration agreement, readiness behavior, test opt-in, and dependency diff. `git show --format= --check` passed. Merged that SHA at `d96d10102ded1444d1fbabbe04f9659d1f87a046`.
- Set `DATABASE_URL` and `BACKEND_TEST_DATABASE_URL` to the dedicated PostgreSQL 17.12 database on `127.0.0.1:5415`. `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked alembic upgrade head`, `uv run --locked alembic current`, `uv run --locked alembic check`, and `uv run --locked pytest -q` all exited 0. Alembic reported `0001 (head)` and no new upgrade operations. Pytest reported 3 passed with the real PostgreSQL test enabled.
- Ran revision `0001` in both directions with `uv run --locked python -` using Alembic's `Operations.context` and a transaction-only PostgreSQL schema. Verified all four tables after upgrade, an empty scratch schema after downgrade, and no scratch schema after rollback. Verified the public tables remained present. The check exited 0.
- Started Uvicorn on `127.0.0.1:8015` with the integration database configured. `Invoke-RestMethod` verified HTTP 200 responses with `{"status":"ok"}` for `/health` and `/ready`, and inspected the `/ready` 503 response in `/openapi.json`. The smoke check exited 0. P0-03 is eligible after P0-02.

## P0-03 · 2026-12-02 · DONE

- Reviewed Backend handoff `13e9c020f881ea401bbd8188e601cdba0f5a20df`, whose only incoming commit builds on P0-02. Reviewed the CRUD contract, local storage and cleanup, dependency change to `python-multipart` 0.0.34, and test coverage. `git show --format= --check` passed. Merged that SHA at `893b477647b494b7573be37553b5d6a91f5dbf83`.
- With `DATABASE_URL` and `BACKEND_TEST_DATABASE_URL` pointing to the migrated PostgreSQL database on `127.0.0.1:5415`, `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest -q` exited 0. Pytest reported 12 passed, including document CRUD, deduplication, invalid/oversized uploads, storage failure and delete retry.
- P0-04 owns parse validation; P0-07 owns vector cleanup. Before the P0 gate, verify an inbound request limit for multipart uploads. The current service enforces the per-file size after FastAPI has parsed the multipart body.

## P0-04 · 2026-12-02 · DONE

- Reviewed Backend handoff `d5c78dbad1647889b06e19cd0d93f991b9ad34d4`, the sole incoming commit from P0-03. Reviewed format selection, source locators, parse errors, DOCX expansion bounds and the dependency diff for PyMuPDF 1.28.2, python-docx 1.2.0 and lxml 6.2.1. `git show --format= --check` passed. Merged that SHA at `1164eb3288a61b510acaf8fbdc39ebf7d2bf14af`.
- With PostgreSQL on `127.0.0.1:5415`, `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest -q` exited 0. Pytest reported 26 passed, covering original PDF pages, DOCX body and table-cell locators, TXT paragraphs, and rejection of corrupt, encrypted and textless fixtures.
- With Uvicorn on port 8015 and isolated local storage, `uv run --locked python -` generated PDF, DOCX and TXT fixtures and called each upload, detail, delete and follow-up detail route over HTTP. All three returned 201, 200, 204 and 404 in order. The smoke check exited 0 and stopped its Uvicorn process. P0-05 is next.
