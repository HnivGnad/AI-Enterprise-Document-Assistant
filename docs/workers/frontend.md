# Frontend and DevOps

Initial queue state for this worktree.

- Next work. P0-12 waits for integrated P0-11.
- Branch-local task evidence. No feature task started.

For each task, append a dated entry with status, dependencies, exact verification commands and exit codes, artifacts, blockers, and the next action. The commit containing the entry identifies the handoff.

## P0-12 · 2026-12-02 · DONE (Frontend handoff)

- Confirmed P0-11 DONE in `docs/PROGRESS.md` on integration `506fe44`. `git merge --ff-only integration` exited 0 and fast-forwarded the clean `feature/frontend` worktree to that commit.
- The Streamlit client uses the public FastAPI multipart and JSON routes for document upload, paginated list and detail, BM25 and dense search, grounded chat, and confirmed deletion. Search shows rank, method score and the API locator. Chat shows the answer or abstention, cited excerpts, locators and source IDs. Each upload or delete attempt clears the session's previous search and chat output because the request can change the corpus. Refresh also clears the displayed results.
- Pinned Streamlit `1.68.0` and promoted the already locked HTTPX `0.29.0` to a pinned runtime dependency. The client validates the response fields it uses and keeps its imports independent of the server package. HTTPX timeouts are 3 s to connect, 30 s to write and 75 s while waiting for a response. The upload widget uses the project's default 20 MB limit. The API controls indexing, file validation, scoring, evidence selection and deletion.
- Docker Engine `29.8.1` ran dedicated `eda-frontend-postgres` (PostgreSQL 17 on 5414), `eda-frontend-qdrant` (Qdrant `1.20.3` on 6314), and `eda-frontend-ollama` (Ollama `0.13.5` on 11444) with separate volumes and loopback port bindings. The worktree-local offline MiniLM cache contains revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. `docker exec eda-frontend-ollama ollama pull qwen2.5:0.5b-instruct-q4_K_M` populated the role-local cache. `/api/tags` confirmed manifest digest `a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67`.
- `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, and `uv run --locked ruff format --check .` exited 0. With `DATABASE_URL` set to the role-local database, `uv run --locked alembic upgrade head` exited 0. `uv run --locked --env-file .env.frontend alembic current` and `uv run --locked --env-file .env.frontend alembic check` exited 0. The normal API reported ready, and Streamlit's `/_stcore/health` returned `ok`.
- `uv run --locked --env-file .env.frontend pytest -q` exited 0 (127 passed in 29.10 s with the existing Starlette TestClient deprecation warning). The committed Streamlit test drove the widgets against real HTTP, PostgreSQL, Qdrant, MiniLM and Ollama. It verified all three file types, the duplicate-upload error, DOCX and TXT paragraph locators, BM25 and dense scores, matching PDF document and chunk IDs in the citation, deletion, empty filtered searches, and abstention after deletion. HTTP client unit tests checked bounded timeout and transport errors, malformed responses, and handling of private upstream text.
- `uv run --locked --with 'playwright==1.65.3' --env-file .env.frontend python .local/browser_smoke.py` exited 0 in Chrome `158.0.8127.38` against the running Streamlit server. The browser uploaded and viewed PDF, DOCX and TXT, showed the rank-1 PDF and page 1 in both searches, and obtained the 14-calendar-day answer with its PDF citation from real Ollama (240 ms API-reported latency on this request). After confirmed deletion, both search methods returned zero hits for the deleted document ID, the previous search and chat output disappeared, and a fresh question abstained. This is synthetic single-workstation evidence. The one-off browser script and capture are in the ignored `.local/` directory.
- After the browser smoke and full suite, PostgreSQL held zero documents and chunks, Qdrant reported green with zero points, and the frontend source directory held no files.
- Next action. Integration & QA reviews the commit containing this entry and independently decides the P0 gate. P2-05 still depends on integrated P2-04.

### Run locally

With the role-local services running, set `DATABASE_URL` and `BACKEND_TEST_DATABASE_URL` to the PostgreSQL test database on 5414, `QDRANT_URL` and `BACKEND_TEST_QDRANT_URL` to `http://127.0.0.1:6314`, and `RAG_OLLAMA_URL` and `RAG_TEST_OLLAMA_URL` to `http://127.0.0.1:11444` in the ignored `.env.frontend` file. Point `EMBEDDING_CACHE_DIR` to the pinned local snapshot's hub directory, set `HF_HUB_OFFLINE=1`, and set `BACKEND_TEST_REAL_EMBEDDINGS=1`. Use a worktree-local `DOCUMENT_STORAGE_ROOT` such as `.local/documents`. Set `DOCUMENT_ASSISTANT_API_URL` and `FRONTEND_TEST_API_URL` to `http://127.0.0.1:8014`. The opt-in UI test requires an empty dedicated API corpus.

```powershell
uv run --locked --env-file .env.frontend uvicorn app.main:app --host 127.0.0.1 --port 8014
uv run --locked --env-file .env.frontend python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8514 --server.headless true
uv run --locked --env-file .env.frontend pytest -q tests/e2e/test_frontend_live.py
```

Start the API and Streamlit in separate terminals. Open `http://127.0.0.1:8514`.

## P1-08 · 2026-12-03 · DONE (Frontend handoff)

- Verified integrated P1-07 DONE at `bbf2af0` and fast-forwarded the clean frontend worktree. On resume, preserved the pending edits and fast-forwarded through the tracker recovery at `d852ecf`. Read Backend's committed contract at `37dbaa69bc2f816bb769e0c6e56c0c8abbfa8abc`, then fast-forwarded to Integration's verified Backend baseline `4a2dd49df4b9faee175b21fbd15bafc2ef051ed2` before the live checks.
- The Classify tab sends text to `POST /api/v1/classify` and displays the returned category, confidence and model version. The document library shows persisted classifier metadata when available. It resets pagination when the user changes category. Documents send the numeric category as a query parameter. Search and chat send it in `filters.category`. The unit test exercises category ID 0.
- History is off by default. Saved mode lists and reads conversations over HTTP and displays messages in server order, including cited excerpts and latency. A new chat sends `create_conversation: true`. A follow-up sends the selected `conversation_id`. Turning history off sends neither. The frontend renders the saved transcript from the detail endpoint after a successful write. A fresh Streamlit session can reopen it.
- Verified the eight local classifier artifact SHA-256 values against the frozen candidate in `experiments/classification/selection_v1.json`. Offline inference and the browser both used `distilbert-739f713f69deadb7`. The synthetic invoice text returned Finance with 89.3% displayed confidence. This is the model's uncalibrated score.
- `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, and `uv run --locked ruff format --check .` exited 0. `uv run --locked --env-file .env.frontend-p108 alembic upgrade head`, `alembic current`, and `alembic check` exited 0 with revision 0001 current. Public OpenAPI on 8014 included classification and both conversation GET routes. API readiness and Streamlit health returned OK.
- `uv run --locked pytest -q tests/unit/test_frontend_api_client.py tests/unit/test_frontend_p1_ui.py` exited 0 with 15 passed. `uv run --locked --env-file .env.frontend-p108 pytest -q` exited 0 with 150 passed in 37.99 s and one existing Starlette TestClient deprecation warning. The full run used the real public API, PostgreSQL, Qdrant, offline MiniLM, the verified classifier and local Ollama. The live Streamlit test checked classification metadata, matching and excluding category filters across documents, both search methods and chat, and saved history creation, citation restoration in a fresh session, and appending a second turn. One-off requests left the conversation count unchanged.
- `uv run --locked --with 'playwright==1.65.3' --env-file .env.frontend-p108 python .local/p108_browser.py` exited 0 in Chrome against Streamlit on 8514. The browser verified the Finance classifier result, category inclusion and exclusion, stateless chat, a real Ollama PDF citation, reopening in a new page and appending to the same conversation ID. The one-off harness and screenshot are in ignored `.local/`.
- After verification, both role-local databases had zero documents and chunks and Qdrant reported green with zero points. The dedicated `eda_frontend_p108` UI database retained three synthetic conversations and 12 messages from the live test and browser attempts. The regression database retained zero conversations and messages.
- Integration & QA owns combined P1-08 acceptance. P2-05 waits for integrated P2-04.

### Reproduce the live checks

Use the P0 role-local ports and caches above. Set `CLASSIFIER_ARTIFACT_DIR=artifacts/models/distilbert-lr5e5` and `FRONTEND_TEST_P1_API_URL=http://127.0.0.1:8014` in an ignored `.env.frontend-p108`. Set `DATABASE_URL` to a dedicated migrated UI database on 5414, and keep `BACKEND_TEST_DATABASE_URL` pointed at the regression database. The UI tests use synthetic fixtures, and the history test persists a separate conversation per run.

```powershell
uv run --locked --env-file .env.frontend-p108 uvicorn app.main:app --host 127.0.0.1 --port 8014
uv run --locked --env-file .env.frontend-p108 python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8514 --server.headless true
uv run --locked --env-file .env.frontend-p108 pytest -q tests/e2e/test_frontend_live.py
```

## P2-05 · 2026-12-03 · DONE (Frontend handoff)

- Verified P2-04 DONE at `e31c280` and fast-forwarded the clean `feature/frontend` worktree. Preserved the pending dashboard and tests when resuming. Tested the normal API after Integration merged Backend metrics handoff `e31a5ed116dcb2b6a3d62af43ec8fcdee64a8b9a` at `39d10304e477ad308f5042780d8ef63471d7dac5`. Fast-forwarded again to accepted Backend checkpoint `65db6c608ed84893770deba734f1f4d24c22ea1c`, which also contains the RAG evidence. The application API and tests were identical between the two checkpoints. The two live tests passed again in 2.22 s after that sync.
- The Metrics tab uses one `GET /api/v1/metrics` on entry or refresh. It shows live total and READY document counts separately from the frozen synthetic held-out comparison. Retrieval shows Recall@5, MRR@5 and P95 milliseconds by method. Generation shows complete cases (including correct abstentions), literal citation support and QA end-to-end P95. The dashboard and its client only depend on the published shape. A consumer test exercises an unknown additive experiment field.
- The normal API returned 18 held-out cases. Recall@5 was 100% for all four methods. BM25, dense, RRF and rerank MRR@5 were 1.0000, 0.9667, 1.0000 and 0.9000, with P95 of 2.580, 53.746, 61.778 and 256.066 ms. QA reported 14/18 complete, 100% mean literal citation support on cited cases and 1,116.898 ms end-to-end P95. These numbers are frozen measurements on the synthetic held-out pilot.
- Search also exposes the existing hybrid RRF and rerank options, with labels for scores and API-reported fallbacks. READY document detail exposes the existing summarize endpoint and renders its source locators and citations.
- RAG handoff `7a5463af217813a03f3293a4d4261c083962744b` recorded the rejected development minification comparison. Across 18 QA cases and four summaries, prompt bytes fell by 234 (3.39%). QA P95 moved from 1,087.229 to 1,041.266 ms in the final replay and increased in the earlier replay. Complete summaries fell from 4/4 to 3/4. Production retains the baseline. The dashboard displays the held-out results served by the public metrics API.
- `uv lock --check`, `uv run --locked ruff check .`, and `uv run --locked ruff format --check .` exited 0. `uv run --locked --env-file .env.frontend-p205 alembic upgrade head`, `alembic current`, and `alembic check` exited 0 with revision 0001 current. On the normal services, OpenAPI exposed only GET for `/api/v1/metrics`, and Streamlit's `/_stcore/health` returned `ok`.
- `uv run --locked --env-file .env.frontend-p205 pytest -q tests/e2e/test_frontend_metrics_live.py` exited 0 with 2 passed in 20.72 s. The metrics test verified refresh through the real API and a document count round trip of 0 → 1 → 0 with invariant experiments. The other test exercised hybrid, the real reranker, and a cited summary with local Ollama. The local reranker snapshot matched the Integration cached Safetensors SHA-256 at revision `1b5cd67b15209f24824c50370e0397743aa9b787`. The API used PostgreSQL 5414, Qdrant 6314, cached MiniLM, and Ollama 11444 with the P0 model pin.
- `uv run --locked --with 'playwright==1.65.3' --env-file .env.frontend-p205 python .local/p205_browser.py` exited 0 in Chrome against the running Streamlit server on 8514. It verified the direct Metrics link, both sections, the retrieval table, and refresh behavior while only the operational values changed. The browser smoke and screenshot are in ignored `.local/`.
- `uv run --locked --env-file .env.frontend-p205 pytest -q` exited 0 with 163 passed in 42.60 s and one existing Starlette TestClient deprecation warning. PostgreSQL held zero documents and chunks in both role databases, and Qdrant was green with zero points. The dedicated P2-05 database retained one synthetic conversation and four messages from the P1-08 regression.
- Integration & QA owns combined P2-05 acceptance and P2-06. P2-07 depends on accepted P2-06.

### Reproduce

Use the role-local ports and caches above. In ignored `.env.frontend-p205`, set `DATABASE_URL` to the dedicated migrated UI database on 5414, `DOCUMENT_ASSISTANT_API_URL=http://127.0.0.1:8014`, and `FRONTEND_TEST_METRICS_API_URL=http://127.0.0.1:8014`. Keep the P1-08 real-service test settings and the trusted classifier artifact path for regression tests. Run API and Streamlit in separate terminals.

```powershell
uv run --locked --env-file .env.frontend-p205 uvicorn app.main:app --host 127.0.0.1 --port 8014
uv run --locked --env-file .env.frontend-p205 python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8514 --server.headless true
uv run --locked --env-file .env.frontend-p205 pytest -q tests/e2e/test_frontend_metrics_live.py
```

Open `http://127.0.0.1:8514/?view=Metrics`.
