# P2-06 Integration and QA test results

The local gate ran on December 3, 2026 against Integration's combined application at `74573f521e83117fa270361adf02aedd76caf1dd`. The Frontend merge is `725e07fd69e776ef286a99c17b5fe154b5da9d68`. The gate exercises the API and Streamlit entry points on synthetic fixtures.

## Environment

- Windows x64, Python 3.11.16 and the repository's locked dependencies. PostgreSQL listened on 5415 with Alembic revision `0001`. The running API used `eda_p2_eval`, and in-process integration tests used the separate `eda_p108_suite` database. Qdrant was on 6315. Uvicorn was on 8015, Streamlit on 8515 and Ollama 0.13.5 on 11445. All listeners were on loopback.
- Offline MiniLM revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, offline reranker revision `1b5cd67b15209f24824c50370e0397743aa9b787` and `qwen2.5:0.5b-instruct-q4_K_M` with digest `a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67`.
- The running API used the validation-selected classifier `distilbert-739f713f69deadb7` from the ignored Integration artifact directory `artifacts/models/qa-p106-738881a/original/distilbert-lr5e5`. The weights matched SHA-256 `d3d0023c368d07528627f218ff9404a86eda434fb823f7ed47ca3b85c0311470`. The [classification experiment instructions](../experiments/classification/README.md) describe artifact reproduction.

## Regression scope

`uv run --locked --group ml --with coverage==7.18.0 python .local/qa-p206/run_coverage.py` exited 0. Pytest reported **166 passed in 53.64 s**, with zero failures, errors or skips and one existing Starlette TestClient deprecation warning. JUnit recorded 112 unit tests, 50 integration tests and 4 Streamlit AppTests against the running FastAPI server. The browser smoke ran separately. Lock verification, Ruff lint and Ruff format all exited 0.

- Real integrations exercised migrations, upload and parse of PDF/DOCX/TXT, duplicate and invalid inputs, persisted locators, indexing, reindex and deletion, stale-point exclusion, partial-write cleanup and retry.
- RAG cases exercised BM25, dense, hybrid and reranker fallbacks, real Ollama source citations, multi-document QA, summaries, unanswerable questions, a harmless embedded instruction, a missing Ollama model and a refused provider connection.
- History regressions covered stateless use, new and resumed conversations, ordered writes, rollback and provider failure. Live Streamlit AppTests covered classification metadata and category filters, history, dashboard refresh, search and summary controls.
- The initial coverage run passed 163 tests. Qdrant vector store line coverage was 52/69 (75.36%). Integration added three contract tests for first-write collection metadata and upsert, idempotent cleanup of a missing collection and rejecting unconfirmed deletes. These three tests use a simulated Qdrant client. Separate live tests exercise Qdrant persistence and cleanup.
- Both PostgreSQL databases ended with zero documents and chunks. Qdrant reported green with zero points. The dedicated API and integration databases retained two and four synthetic conversations respectively, with four messages per conversation.

## Coverage

Coverage.py 7.18.0 measured the pytest process with branch tracking and sources limited to `app` and `frontend`. Overall statement coverage was **93.38% (1,975/2,115)** and branch coverage was **82.94% (350/422)**. The full JUnit XML, coverage JSON and missing-line report are in the Integration worktree's ignored `.local/qa-p206/`.

| Module | Statements covered | Branches covered |
|---|---:|---:|
| Document lifecycle | 150/156 (96.15%) | 23/28 (82.14%) |
| Document indexing | 16/17 (94.12%) | 5/6 (83.33%) |
| Parsing | 96/104 (92.31%) | 23/28 (82.14%) |
| Isolated PDF worker | 30/44 (68.18%) | 7/12 (58.33%) |
| MiniLM embedding | 61/64 (95.31%) | 17/18 (94.44%) |
| Qdrant vector store | 62/69 (89.86%) | 15/20 (75.00%) |
| Search service | 95/97 (97.94%) | 22/24 (91.67%) |
| Cross-encoder reranker | 22/39 (56.41%) | 1/8 (12.50%) |
| Evidence assembly | 35/36 (97.22%) | 7/8 (87.50%) |
| Chat service | 65/65 (100%) | 18/18 (100%) |
| Summary service | 41/43 (95.35%) | 8/10 (80.00%) |
| Ollama adapter | 58/58 (100%) | 18/18 (100%) |
| Classifier setup | 24/24 (100%) | 4/4 (100%) |
| Conversation repository | 35/35 (100%) | 6/6 (100%) |
| Metrics service | 22/24 (91.67%) | 2/4 (50.00%) |
| Streamlit API client | 85/87 (97.70%) | 18/18 (100%) |
| Streamlit app | 260/308 (84.42%) | 86/110 (78.18%) |
| Streamlit metrics | 28/28 (100%) | 2/2 (100%) |

The isolated PDF worker and cross-encoder fall below the proposed 80% statement target in these measurements. The PDF parser uses a subprocess for actual extraction. Real reranking also ran in the external Uvicorn process. Coverage excludes those subprocesses and the separate Streamlit server, browser and standalone ML experiments. The instrumentation therefore captures only in-process execution of these modules. P2-07 covers clean Compose startup and CI.

## Browser

`uv run --no-project --python 3.11 --with playwright==1.58.0 python tests/e2e/browser_gate.py` exited 0 on headless Microsoft Edge `158.0.4370.45`. The browser loaded the direct Metrics URL, verified the operational and held-out sections and refreshed counts from 0 to 1 to 0 with invariant experiments. A separate page uploaded and indexed a synthetic TXT, verified its cited summary, found it through hybrid and reranked search and received a real Ollama answer with the filename, document ID and `paragraph:1` source. It confirmed that an unrelated question abstained, deleted its fixture, saw an empty hybrid result and confirmed that the document detail returned HTTP 404.

The first browser attempts reached the dashboard and its populated state, then timed out while reselecting the document after a view switch. The successful harness uses a separate dashboard page to exercise refresh while keeping the active document selection in the workflow page. Browser coverage is limited to this headless Edge scenario.

## Reproduce locally

Use empty, dedicated role fixtures and cached models. Start PostgreSQL, Qdrant and the pinned Ollama instance on the ports above. Migrate both databases to head. Set `DATABASE_URL` for the running API and `BACKEND_TEST_DATABASE_URL` for the separate test database. Set the variables below in the corresponding terminals. Configure `CLASSIFIER_ARTIFACT_DIR` only for the running API. Some in-process tests deliberately exercise an unconfigured classifier.

```powershell
uv lock --check
uv run --locked ruff check .
uv run --locked ruff format --check .

# Normal API terminal. Set DATABASE_URL, HF_HOME, CLASSIFIER_ARTIFACT_DIR
# and DOCUMENT_STORAGE_ROOT to the dedicated local paths and connection.
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:OMP_NUM_THREADS = '2'
$env:MKL_NUM_THREADS = '2'
$env:QDRANT_URL = 'http://127.0.0.1:6315'
$env:RAG_OLLAMA_URL = 'http://127.0.0.1:11445'
$env:RAG_OLLAMA_MODEL = 'qwen2.5:0.5b-instruct-q4_K_M'
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8015

# Streamlit terminal
$env:DOCUMENT_ASSISTANT_API_URL = 'http://127.0.0.1:8015'
uv run --locked python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8515 --server.headless true --browser.gatherUsageStats false

# Verification terminal. Set HF_HOME, offline flags and thread limits as above.
$env:BACKEND_TEST_QDRANT_URL = 'http://127.0.0.1:6315'
$env:BACKEND_TEST_REAL_EMBEDDINGS = '1'
$env:RAG_TEST_OLLAMA_URL = 'http://127.0.0.1:11445'
$env:FRONTEND_TEST_API_URL = 'http://127.0.0.1:8015'
$env:FRONTEND_TEST_P1_API_URL = $env:FRONTEND_TEST_API_URL
$env:FRONTEND_TEST_METRICS_API_URL = $env:FRONTEND_TEST_API_URL
$env:COVERAGE_FILE = '.local/qa-p206/.coverage'
New-Item -ItemType Directory -Force '.local/qa-p206' | Out-Null
uv run --locked --group ml --with coverage==7.18.0 coverage run --branch --source=app,frontend -m pytest -q --junitxml .local/qa-p206/pytest.xml
uv run --locked --group ml --with coverage==7.18.0 coverage report -m
uv run --locked --group ml --with coverage==7.18.0 coverage json -o .local/qa-p206/coverage.json
$env:QA_EDGE_BINARY = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
uv run --no-project --python 3.11 --with playwright==1.58.0 python tests/e2e/browser_gate.py
```

## P2-07 container verification

Integration independently built the reviewed DevOps handoff in Linux/amd64 containers and used distinct fresh demo and CI projects. Both databases migrated to revision `0001`. Actionlint 1.7.12 passed. The Linux CI-equivalent run returned 146 passed, 16 model-gated skips and one existing warning in 9.83 s. The separate Compose deployment used cached real models and passed headless Edge and four live Streamlit AppTests in 8.12 s. GitHub Actions was unrun because the branch stayed local. Coverage is from the separate P2-06 local gate. [Exact P2-07 evidence](workers/integration.md#p2-07--isolated-compose-and-ci-acceptance--2026-12-03--done), [deployment instructions](deployment.md)
