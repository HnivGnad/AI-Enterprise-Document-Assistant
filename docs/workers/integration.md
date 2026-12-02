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

## P0-09 · 2026-12-02 · DONE

- Reviewed RAG handoff `5fc0eb5bfaa630cd3c021bef435b066c8bc70643`, whose only incoming commit depends on P0-01. Reviewed the provider boundary, config, sanitized errors, response bound and tests. `git show --format= --check` passed. The handoff did not change `pyproject.toml`, `uv.lock` or `.env.example`. Merged that SHA at `0a3724a76980d0a1c78acc5d4fc94d241d2bdc80`.
- With the real PostgreSQL test database on `127.0.0.1:5415`, `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest -q` exited 0. Pytest reported 57 passed.
- Started `eda-integration-ollama` using image digest `sha256:2c9595c555fd70a28363489ac03bd5bf9e7c5bdf2890373c3a830ffd7252ce6d`, with its own `eda-integration-ollama-models` volume and only `127.0.0.1:11445` published. `Invoke-RestMethod` confirmed version 0.13.5. `docker exec eda-integration-ollama ollama pull qwen2.5:0.5b-instruct-q4_K_M` exited 0, and `/api/tags` returned model manifest `a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67` at 397,821,319 bytes.
- `uv run --locked python -` called `OllamaGenerator` twice with the handoff's synthetic question, a 1,024-token context and a 64-token output cap. Both returned `7319`, in 1.350 s and 0.223 s. The same script checked that a missing model raised sanitized `GenerationUnavailable`. The smoke check, `docker exec eda-integration-ollama ollama ps`, and `docker port eda-integration-ollama` all exited 0. Ollama reported 100% CPU. These timings cover two adapter calls. P0-10 requires P0-08 and will cover retrieval-grounded chat.

## P0-05 · 2026-12-02 · DONE

- Reviewed Backend handoff `980f6d86424510e94bd8c17b38c73698603bbfe7`, whose only incoming commit builds on P0-04. Reviewed transaction boundaries and row locking, stable chunk IDs, preservation of source locators and tokenizer limits. `git show --format= --check` passed. Merged that SHA at `b0f317fda10c2ba33c3e1293fc8a72a0ccecf64a`.
- With both PostgreSQL environment variables pointing to `127.0.0.1:5415`, `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked alembic current`, `uv run --locked alembic check`, and `uv run --locked pytest -q` exited 0. Pytest reported 67 passed, including deterministic overlap, special-token budgets, real locator persistence and cascading deletes. The chunk-write failure was simulated against the real database-backed service.
- P0-06 is eligible. The tokenizer is provisional until the real embedding adapter is integrated. P0-07 owns model-aware chunk preparation, Qdrant cleanup, and publication as `READY`.

## P0-02 / P0-03 follow-up · 2026-12-02 · DONE

- Reviewed and merged exact Backend handoff `5fb56ee223492d9e5ed6d45cb62a38db1a0f8dc3` at `d94c10e030c33efe3f3ff898aa921b0e54abd7e3`. The sole incoming commit builds on integrated P0-05. `git show --format= --check` passed. The fixes sanitize malformed database ports and bound multipart request bytes before they reach the parser.
- With the PostgreSQL test database on port 5415, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked alembic current`, `uv run --locked alembic check`, and `uv run --locked pytest -q` exited 0. Pytest reported 71 passed. An HTTP client run with `uv run --locked python -` sent over-limit requests to Uvicorn on port 8015. Both `Content-Length` and chunked framing returned sanitized 413 responses. The smoke exited 0.
- The multipart request limit follow-up recorded at P0-03 is closed. PDF extraction resource bounds remain open for the P0 gate.

## P0-06 · 2026-12-02 · DONE

- Reviewed RAG handoff `e794970a52b72238968d7075bbaa0760e53ec42f`, the sole incoming commit based on accepted P0-05. Reviewed the tokenizer and encoder contract, lazy loading, CPU index and lock diff, fixed model revision and Safetensors loading, and unit and smoke tests. `git show --format= --check` passed. Merged that SHA at `41fa862eeaf56de7d9300f4e44724f2167b4d3a4`.
- `uv sync --locked` installed Torch `2.10.0+cpu`, Sentence Transformers 5.1.2 and Transformers 4.57.6. With PostgreSQL on `127.0.0.1:5415`, sync, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest -q` exited 0. Pytest reported 80 passed.
- With worktree-local `HF_HOME`, `uv run --locked python -m scripts.smoke_embeddings` and, with `HF_HUB_OFFLINE=1`, `uv run --locked python -m scripts.smoke_embeddings --offline` both exited 0. The pinned revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` encoded `6 × 384` vectors in 0.133 s and 0.144 s, respectively. Maximum norm error was `4.41e-08` in both runs. The smoke checked batch order, matching single-input encodings, Unicode offsets, preserved locators, chunk budgets of 128, 128 and 37, and the 256/257-token boundary. The initial download used the HTTP and file-copy fallbacks on Windows. The RAG handoff records the Linux smoke.
- P0-07 is eligible for Backend. It owns the shared dependency edits needed for Qdrant integration and must use the pinned adapter for both tokenization and encoding before publishing `READY` documents.

## P0-07 · 2026-12-02 · DONE

- Reviewed Backend handoff `2706b38efa4e5c74febce6e24d5bfb3f3cca2b81`, the sole incoming commit after accepted P0-06. Reviewed indexing, compensation, lifecycle gating, database lookups, tests and the lock delta for `qdrant-client` 1.20.0. `git show --format= --check` passed. Merged that SHA at `97c3fab3379a9cc38a94ae9c08449218c8805b6a`.
- Started `eda-integration-qdrant` with `docker run --detach --pull never`, a dedicated storage volume, and image digest `sha256:688a2aad51c5d5321b475f797ba54d706c712988b80a20d4a56bc70b321f3649`. The server reported 1.20.3. `docker port` confirmed localhost HTTP 6315 and gRPC 6415. An HTTP collection check and a gRPC TCP probe succeeded.
- Set `DATABASE_URL` and `BACKEND_TEST_DATABASE_URL` to port 5415 and `QDRANT_URL` and `BACKEND_TEST_QDRANT_URL` to `http://127.0.0.1:6315`. With worktree-local `HF_HOME`, `HF_HUB_OFFLINE=1` and `BACKEND_TEST_REAL_EMBEDDINGS=1`, `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked alembic current`, `uv run --locked alembic check`, and `uv run --locked pytest -q` exited 0. Pytest reported 85 passed in 10.40 s. The tests exercised real writes to both stores and cached MiniLM inference. Partial vector writes and compensation failures were injected.
- After the suite, `GET /collections/document_embeddings` reported green with zero points. A PostgreSQL count returned zero documents and zero chunks. P0-08 is eligible and can consume the accepted `DocumentRepository.ready_chunks` interface.

## P0-04 PDF extraction follow-up · 2026-12-02 · DONE

- Reviewed exact Backend handoff `a5b597261dc574a06b4be67b1d6e9029dd585db9`, a single commit from accepted P0-07. Reviewed isolated subprocess behavior, the deadline and extraction bounds, and sanitized failure tests. `git show --format= --check` passed. Merged that SHA at `03981f5433955c5bea9410cf7dca84c7eeb19fee`.
- With PostgreSQL on 5415, Qdrant on 6315, and cached MiniLM offline, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked alembic current`, `uv run --locked alembic check`, and `uv run --locked pytest -q` exited 0. Pytest reported 94 passed in 12.68 s. Tests covered page and text boundaries, worker timeout and exit, and HTTP rejection without storing the original or creating a row.
- PDF limits now cover 1,000 pages, 2,000,000 extracted characters, and a 30-second subprocess deadline. Native peak memory has no separate cap. This closes the recorded PDF bounds follow-up for the local P0 gate.

## P0-08 · 2026-12-02 · IN_PROGRESS

- Reviewed exact RAG handoff `cd5ea2723b443121885e1967e72046700c15e562`. Its sole incoming commit is based on accepted P0-07. Reviewed ranking, filters, READY and revision gating, pilot fixtures and tests. `git show --format= --check` passed. Merged the viable search component at `1c26da4f91fd19f52ef40af8a6cd9afec5c44097`.
- With real PostgreSQL on 5415, Qdrant on 6315, and cached MiniLM offline, `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest -q` exited 0. Pytest reported 100 passed in 17.89 s with one Starlette TestClient deprecation warning. The three-document, five-query pilot passed with four expected first-ranked hits and one expected empty response. Real-store tests covered stale and mismatched points, category filtering and an unavailable vector endpoint. The final stores held zero points, zero documents and zero chunks.
- `uv run --locked python -c` inspected `app.main.app.openapi()` and found `/api/v1/search` absent. The tests mount the search router in a separate FastAPI app. P0-08 still needs registration and a live check on port 8015 before integrated acceptance.
- Shared wiring coordination. The existing RAG worker may register its search and chat routers in `app/main.py` for P0-08 and P0-10/P0-11. Limit the shared edit to imports and router registration, preserve Backend's document router and middleware, and commit the exact wiring handoff. Backend's application composition ownership otherwise applies. P0-10 can continue on branch-local P0-08 evidence under the runbook.

## P0-08 public API · 2026-12-02 · DONE

- Reviewed and merged exact Backend wiring `e6bc3dd3503d73d51e54a9e0d0fbd4cbfe843bab` at `415a3a7b4976a30db8f1ab924b3c1279fb20a017`. The sole incoming commit mounts the previously merged search router and verifies OpenAPI against `app.main`. `git show --format= --check` passed.
- Started `app.main:app` on `127.0.0.1:8015`. With PostgreSQL on 5415, Qdrant on 6315, and cached MiniLM offline, `uv run --locked python -` uploaded a synthetic PDF over HTTP. BM25 and semantic search both returned the uploaded chunk at rank 1 with PDF page 1. The scores were 1.726092 and 0.760037 on that one fixture. Reindex and delete succeeded. Both methods returned zero hits with the deleted document filter. The smoke exited 0.
- `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .` and `uv run --locked pytest -q` exited 0. The suite reported 101 passed in 18.19 s with the existing TestClient warning. P0-10 can now be integrated after P0-08 and P0-09.
- Backend supplied the production search registration and owns subsequent changes in `app/main.py`, including chat registration once the RAG router is merged. RAG owns search and chat implementation. This supersedes the temporary shared wiring assignment above.

## P0-10 / P0-11 chat components · 2026-12-02 · IN_PROGRESS

- Reviewed and merged exact P0-10 RAG handoff `1c64624205aa4b30f7f5b1019e28453ba257289c` at `4ef1129928a8f445bc221d349e2f64e83a6f2dd7` after P0-08 and P0-09. Reviewed its bounded evidence, extractive answer, citation mapping and test fixture. `git show --format= --check` passed. `uv lock --check`, Ruff lint and format, and `uv run --locked pytest -q tests/integration/rag/test_chat_live.py tests/unit/test_chat.py` exited 0. Three tests passed with real local PostgreSQL, Qdrant, MiniLM and Ollama enabled.
- Reviewed and merged exact P0-11 RAG handoff `2577a52a1848048ea46307aea7599183ada21c52` at `0830bcc0f450b6c0fa24069cad0cfa3f66f7e6c9` after its P0-10 parent. Reviewed relevance filtering, the final READY source lookup, provider error behavior and defense tests. `git show --format= --check` passed.
- With PostgreSQL on 5415, Qdrant on 6315, cached MiniLM offline, and `RAG_TEST_OLLAMA_URL=http://127.0.0.1:11445`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked alembic current`, `uv run --locked alembic check`, and `uv run --locked pytest -q` exited 0. Pytest reported 116 passed in 31.66 s with one TestClient warning. The stores held zero test points, documents and chunks after the suite.
- Backend can now register `app.api.v1.chat.router` in the normal FastAPI app. P0-10 and P0-11 still require the reviewed wiring commit and public HTTP verification before P0-12 starts.
